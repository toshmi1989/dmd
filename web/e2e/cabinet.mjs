/* E2E: bemor kabineti (mobil, /#/m). Administrator kabinetni yoqadi; bemor oʻylab topilgan maʼlumot bilan roʻyxatdan oʻtadi, qabulga yoziladi (xavfli belgi — «103»);
   registratura onlayn yozuvni koʻradi, hamshira qabulni boshlaydi — bemor kabinetida xabar paydo boʻladi. Poliklinika vaqti: hozir mahalliy soat 10:00. Baza — faqat dmd_dev. */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8772);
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
    const page = await (await browser.newContext({ locale: 'uz-UZ', viewport: { width: 390, height: 844 } })).newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of 40[01]/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };
    const place = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
    const enter = async role => { await page.locator(place).getByRole('button', { name: role }).first().click(); };

    const back = async () => { await page.goto(BASE + '/#/roles'); await page.locator('#role-list').waitFor(); };
    const PINFL = '90000000000077', BIRTH = '1988-04-12';

    console.log('1. Administrator: namuna maʼlumotlar, bemor kabinetini yoqish');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi: 14 bemor/).waitFor({ timeout: 180_000 });
    await page.locator('#pc-on').click();
    await page.locator('[data-switch=patient_cabinet]').getByText('Yoqilgan', { exact: true }).waitFor();
    // Chiqish soʻrovi tugaguncha kutiladi: aks holda keyingi sahifa eski sessiya bilan ochiladi.
    await Promise.all([page.waitForResponse(r => r.url().endsWith('/api/auth/logout')), page.locator('#logout').click()]);
    ok('kabinet yoqildi');

    console.log('2. Bemor: roʻyxatdan oʻtish, qabulga yozilish');
    await page.goto(BASE + '/#/m');
    await page.locator('[data-m-auth]').waitFor();
    await page.getByText('Roʻyxatdan oʻtish', { exact: true }).first().click();
    await page.locator('#m-pinfl').fill('12345678901234');
    await page.locator('#m-birth').fill(BIRTH);
    await page.locator('#m-fam').fill('Testov');
    await page.locator('#m-ism').fill('Bemor');
    await page.locator('[name=m-sex] + label', { hasText: 'Erkak' }).click();
    await page.locator('#m-node').selectOption({ label: /1-son oilaviy/.test('') ? '' : undefined }).catch(() => undefined);
    await page.locator('#m-go').click();
    await page.getByText(/JShShIR 14 raqam, 9 dan boshlanishi/).waitFor();
    await page.locator('#m-pinfl').fill(PINFL);
    const opts = await page.locator('#m-node option').allInnerTexts();
    await page.locator('#m-node').selectOption({ index: opts.findIndex(o => o.includes('1-son oilaviy')) });
    await page.locator('#m-go').click();
    await page.locator('[data-m-app]').waitFor();
    await page.locator('[data-tab=book]').click();
    await page.locator('[data-m-book] [name=m-slot] + label').first().waitFor();
    await page.locator('[data-m-book] [name=m-slot] + label', { hasText: /^13:00$/ }).click();
    await page.locator('#f-form-patient-application-problem').fill('Boshim ogʻriyapti, harorat');
    await page.locator('[data-application] [data-field="rf_dysp"] label', { hasText: 'Ha' }).click();
    await page.getByText('Xavfli belgi bor: tez yordamga qoʻngʻiroq qiling — 103').first().waitFor();
    await shot('61-cabinet-book');
    await page.locator('#m-book').click();
    await page.locator('[data-booking][data-state=waiting]').waitFor();
    await page.locator('[data-tab=notices]').click();
    await page.locator('[data-m-notices]').getByText(/yozildingiz/).waitFor();
    await shot('62-cabinet-notices');
    ok('roʻyxatdan oʻtdi (haqiqiy JShShIR rad etildi), yozildi, xabar keldi');
    await page.locator('[data-tab=screening]').click();
    await page.locator('[data-m-screening]').waitFor();
    if (await page.locator('[data-m-screening=open] [data-form]').count()) {
      await page.locator('[data-m-screening=open] input[inputmode=decimal]').first().fill('3');
      await page.getByRole('button', { name: 'Saqlash' }).click();
      await page.getByRole('button', { name: /Yuborish/ }).and(page.locator(':enabled')).waitFor();
      assert(!(await page.locator('[data-m-screening] .card--danger').count()), 'javob saqlandi, xato yoʻq');
      await page.evaluate(() => window.scrollTo(0, 0));
    }
    await shot('63-cabinet-screening');
    ok('skrining soʻrovnomasi kabinetda ochiladi');
    await page.locator('#m-logout').click();
    await page.locator('[data-m-auth]').waitFor();

    console.log('3. Xodimlar: registratura koʻradi, hamshira qabulni boshlaydi');
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto(BASE + '/#/login');
    await page.locator('#role-list').waitFor();
    await enter(/Registratura/);
    await page.locator('#bookings [data-booking]', { hasText: 'Testov' }).waitFor();
    assert((await text('#bookings [data-booking]:has-text("Testov")')).includes('Onlayn'), 'registratura onlayn yozuvni koʻradi');
    await back();
    await enter(/Shifokorgacha koʻrik hamshirasi/);
    await page.locator('#waiting [data-patient^="Testov"]').getByRole('button', { name: 'Qabulni boshlash' }).click();
    await page.locator('[data-form-box="form.nurse.purpose"]').waitFor();
    ok('hamshira bemorni qabul qildi');
    // Chiqish soʻrovi tugaguncha kutiladi: aks holda keyingi sahifa eski sessiya bilan ochiladi.
    await Promise.all([page.waitForResponse(r => r.url().endsWith('/api/auth/logout')), page.locator('#logout').click()]);

    console.log('4. Bemor yana kiradi: qabul bosqichi haqida xabar');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(BASE + '/#/m');
    await page.locator('[data-m-auth]').waitFor();
    await page.locator('#m-pinfl').fill(PINFL);
    await page.locator('#m-birth').fill(BIRTH);
    await page.locator('#m-go').click();
    await page.locator('[data-m-app]').waitFor();
    await page.locator('[data-tab=notices]').click();
    await page.locator('[data-m-notices]').getByText(/Sizni hamshira qabul qilyapti/).waitFor();
    ok('bemor kabinetida «Sizni hamshira qabul qilyapti» xabari bor');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: bemor kabineti — 4 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
