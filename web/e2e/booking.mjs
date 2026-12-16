/* E2E: onlayn yozilish va bemor arizasi. Administrator namuna maʼlumotlarni yuklaydi; registratura bugungi yozilganlarni koʻradi (onlayn yozuv uning orqali oʻtmaydi),
   yangi onlayn yozuv qoʻshadi (xavfli belgi — «103»); hamshira navbatda onlayn yozuvni koʻradi, qabulni boshlaydi — ariza kartada «Bemor oʻzi yozgan» belgisi bilan.
   Poliklinika vaqti serverda shunday qoʻyiladiki, hozir mahalliy soat 10:00 boʻlsin: sinov kunning qaysi soatida ishlamasin, boʻsh vaqtlar boʻladi. Baza — faqat dmd_dev. */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8768);
const BASE = `http://127.0.0.1:${PORT}`;
const ADMIN = { login: 'admin', password: 'Admin-parol-2026' };
const DIST = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'index.html');
const assert = (c, m) => { if (!c) throw new Error(`KUTILGAN: ${m}`); };
const ok = m => console.log(`  ✓ ${m}`);

/** Etc/GMT±N: mahalliy soat hozir 10:00 boʻladigan vaqt mintaqasi (Etc/GMT belgisi teskari). */
function zoneAtTen() {
  const off = (10 - new Date().getUTCHours() + 24) % 24;
  const east = off <= 14 ? off : off - 24;
  return east === 0 ? 'UTC' : east > 0 ? `Etc/GMT-${east}` : `Etc/GMT+${-east}`;
}

async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: { ...serverEnv(), DMD_TIMEZONE: zoneAtTen() }, stdio: ['ignore', 'inherit', 'inherit'] });
  const browser = await chromium.launch();
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }
    const page = await (await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 } })).newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of 401/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };
    const place = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
    const enter = async role => { await page.locator(place).getByRole('button', { name: role }).first().click(); };

    console.log('1. Namuna maʼlumotlar');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi: 14 bemor/).waitFor({ timeout: 180_000 });
    await page.locator('#logout').click();
    await page.locator('#role-list').waitFor();
    ok('yuklandi');

    console.log('2. Registratura: bugungi yozilganlar');
    await enter(/Registratura/);
    await page.locator('#bookings').waitFor();
    const mir = page.locator('#bookings [data-booking]', { hasText: 'Mirzayev' });
    await mir.waitFor();
    assert((await mir.innerText()).includes('Onlayn') && (await mir.innerText()).includes('registratura orqali oʻtmaydi'), 'onlayn yozuv belgilangan: registratura orqali oʻtmaydi');
    assert(await mir.getByRole('button', { name: 'Hamshiraga yuborish' }).count() === 0, 'onlayn yozuvni hamshiraga yuborib boʻlmaydi');
    assert((await page.locator('#bookings [data-booking]', { hasText: 'Normatov' }).innerText()).includes('Shoshilinch'), 'xavfli belgili yozuv shoshilinch');
    ok('onlayn yozuvlar koʻrinadi, registratura orqali oʻtmaydi');
    await page.locator('#today [data-visit]').first().waitFor();
    const todayText = await text('#today');
    assert(todayText.includes('Yusupov') && todayText.includes('Hamshirada') && todayText.includes('Shifokorda'), 'registratura roʻyxatida bemorlar qayerdaligi: hamshirada, shifokorda');

    console.log('3. Yangi onlayn yozuv: bemor arizasi');
    await page.locator('#patient-search').fill('Hamidova');
    await page.locator('#patients [data-patient^="Hamidova Zilola"]').getByRole('button', { name: 'Qabulga yozish' }).click();
    await page.getByText('Vaqtga yozish', { exact: true }).click();
    await page.locator('[data-booking-time]').waitFor();
    await page.locator('[data-booking-time] label', { hasText: /^13:00$/ }).click();
    await page.locator('#book-online').check();
    await page.locator('[data-application]').waitFor();
    await page.locator('#f-form-patient-application-problem').fill('Bosim koʻtarilib, boshim aylanyapti');
    await page.locator('[data-application] [data-field="rf_chest"] label', { hasText: 'Ha' }).click();
    await page.locator('[data-application] [role=alert]').filter({ hasText: '103' }).waitFor();
    await shot('41-application');
    await page.locator('#primary').click();
    await page.locator('#bookings [data-booking]', { hasText: 'Hamidova' }).waitFor();
    assert((await page.locator('#bookings [data-booking]', { hasText: 'Hamidova' }).innerText()).includes('13:00'), 'yozuv 13:00 da');
    ok('ariza toʻldirildi, xavfli belgi — «103», yozuv roʻyxatda');

    console.log('4. Hamshira: onlayn yozuv navbatda, qabulni boshlash');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Shifokorgacha koʻrik hamshirasi/);
    await page.locator('#waiting').waitFor();
    const row = page.locator('#waiting [data-patient^="Mirzayev Otabek"]');
    await row.waitFor();
    assert((await row.innerText()).includes('Onlayn yozilgan'), 'navbatda «Onlayn yozilgan»');
    await row.getByRole('button', { name: 'Qabulni boshlash' }).click();
    await page.locator('[data-form-box="form.nurse.purpose"]').waitFor();
    const purpose = page.locator('[data-form-box="form.nurse.purpose"]');
    const t = await purpose.innerText();
    assert(t.includes('Bemor oʻzi yozgan') && t.includes('128/82') && t.includes('paratsetamol'), 'ariza kartada: «Bemor oʻzi yozgan», uydagi bosim, dorilar');
    await shot('42-nurse-application');
    ok('hamshira kartasida bemorning arizasi tasdiqlash uchun turibdi');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: onlayn yozilish — 4 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}

main().catch(e => { console.error(e.message ?? e); process.exit(1); });
