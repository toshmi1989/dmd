/* E2E: tarmoq — oilaviy shifokor bemorni boshqa muassasaga maslahatga yoʻllaydi; maslahatchi qabul qiladi, kartani soʻraydi, xulosa beradi;
   shifokor xulosani koʻradi va yopadi. Ishga tushirish: npm run e2e:network (baza — faqat dmd_dev). */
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

async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: serverEnv(), stdio: ['ignore', 'inherit', 'inherit'] });
  const browser = await chromium.launch();
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }
    const page = await (await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 } })).newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of 40[13]/.test(m.text())) errors.push(m.text()); });
    const post = async (url, body) => { const r = await page.request.post(BASE + url, { data: body, headers: { 'x-requested-with': 'dmd' } }); assert(r.ok(), `${url}: ${r.status()} ${await r.text()}`); return r.json(); };
    const roleLogin = async (place, role) => {
      await page.goto(BASE + '/#/roles');
      await page.locator('#role-list').waitFor();
      await page.locator(`#role-list [data-place="${place}"]`).getByRole('button', { name: role }).first().click();
    };

    console.log('1. Administrator namunani yuklaydi; shifokor bemorni maslahatga yoʻllaydi');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi/).waitFor({ timeout: 180_000 });
    await page.locator('#logout').click();
    await page.locator('#role-list').waitFor();
    await page.locator('#role-list [data-place="1-son oilaviy poliklinika"]').getByRole('button', { name: /Oilaviy shifokor/ }).first().click();
    await page.locator('#workplace-title').filter({ hasText: 'Oilaviy shifokor' }).waitFor();
    const queue = await (await page.request.get(BASE + '/api/visits/today')).json();
    const karimova = (queue.items ?? queue).find(v => (v.patient?.full_name ?? v.full_name ?? '').startsWith('Karimova'));
    const pid = karimova.patient?.id ?? karimova.patient_id;
    const targets = await (await page.request.get(BASE + '/api/network/targets')).json();
    const hosp = targets.find(x => x.name === 'Markaziy shifoxona');
    const ref = await post('/api/network/referrals', { kind: 'consult', patient_id: pid, to_node_id: hosp.id, reason: 'Kardiolog maslahati: bosim pasaymayapti', urgent: false });
    await page.locator('.side__nav').getByRole('link', { name: 'Yoʻllanmalar', exact: true }).click();
    await page.locator(`[data-ref="${ref.id}"]`).waitFor();
    ok('yoʻllanma yuborildi va chiquvchilar roʻyxatida');

    console.log('2. Maslahatchi (boshqa muassasa) qabul qiladi, kartani soʻraydi, xulosa beradi');
    await page.locator('#logout').click();
    await roleLogin('Markaziy shifoxona', /Markaziy maslahatchi|Mutaxassis|maslahatchi/i);
    await page.locator('.side__nav').getByRole('link', { name: 'Kiruvchi yoʻllanmalar' }).click();
    await page.locator(`[data-ref="${ref.id}"]`).getByRole('button', { name: 'Ochish' }).click();
    await page.locator('#net-to-accepted').click();
    await page.locator('[data-state=accepted]').waitFor();
    await page.locator('#net-card').click();
    await page.locator('#net-card-view').waitFor();
    if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, '73-net-consult.png') });
    assert(Number(await page.locator('#net-card-view').getAttribute('data-docs')) >= 1, 'karta soʻrovi: imzolangan yozuvlar qaytdi');
    await page.locator('#nf-conclusion\\.text').fill('Gipertoniya, terapiya tuzatildi');
    await page.locator('#net-to-concluded').click();
    await page.locator('[data-state=concluded]').waitFor();
    ok('qabul, karta soʻrovi (jurnal), xulosa');

    console.log('3. Shifokor xulosani koʻradi va yoʻllanmani yopadi');
    await page.locator('#logout').click();
    await roleLogin('1-son oilaviy poliklinika', /Oilaviy shifokor/);
    await page.locator('.side__nav').getByRole('link', { name: 'Yoʻllanmalar', exact: true }).click();
    await page.locator(`[data-ref="${ref.id}"]`).getByRole('button', { name: 'Ochish' }).click();
    await page.getByText('Gipertoniya, terapiya tuzatildi').waitFor();
    if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, '72-net-doctor.png') });
    await page.locator('#net-print').click();
    await page.locator('[data-sheet="doc.net_conclusion"] .print-sheet').getByText(/Gipertoniya, terapiya tuzatildi/).waitFor();
    await page.locator('#net-to-closed').click();
    await page.locator('[data-state=closed]').waitFor();
    ok('xulosa shifokorda, yoʻllanma yopildi');
    console.log('4. Muassasa administratori ruxsat etilgan qismni oʻzgartiradi; boshqa muassasa oʻzgarmaydi');
    await page.locator('#logout').click();
    await roleLogin('1-son oilaviy poliklinika', /Muassasa administratori/);
    await page.locator('.side__nav').getByRole('link', { name: 'Muassasaning oʻz sozlamalari' }).click();
    await page.locator('#ov-code').selectOption('wp.family_doctor');
    await page.locator('#ov-json').waitFor();
    await page.waitForFunction(() => document.querySelector('#ov-json')?.value.includes('"uz"'));
    const secs = JSON.parse(await page.locator('#ov-json').inputValue());
    secs[0].title.uz = 'Mening qabulim';
    await page.locator('#ov-json').fill(JSON.stringify(secs));
    await page.locator('#ov-save').click();
    await page.locator('[data-override="wp.family_doctor"]').waitFor();
    await page.locator('#logout').click();
    await roleLogin('1-son oilaviy poliklinika', /Oilaviy shifokor/);
    await page.locator('.side__nav').getByRole('link', { name: 'Mening qabulim', exact: true }).waitFor();
    await page.locator('#logout').click();
    await roleLogin('3-son oilaviy poliklinika', /Oilaviy shifokor/);
    assert(await page.locator('.side__nav').getByRole('link', { name: 'Mening qabulim', exact: true }).count() === 0, 'boshqa muassasada nom oʻzgarmagan');
    ok('muassasa sozlamasi faqat oʻz muassasasiga taʼsir qildi');
    console.log('5. Integratsiyalar: tashqi tizim javob bermasa navbat saqlanadi, yoqilgach yetkaziladi');
    await page.locator('#logout').click();
    await page.locator('#as-admin').click();
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Tashqi tizimlar bilan aloqa' }).click();
    await page.locator('[data-adapter=dmed]').getByRole('button', { name: 'Javob bermasligini sinash' }).click();
    await page.locator('[data-adapter=dmed][data-online=false]').waitFor();
    await page.locator('#int-drain').click();
    await page.locator('[data-adapter=dmed]').getByRole('button', { name: 'Qayta yoqish' }).click();
    await page.locator('[data-adapter=dmed][data-online=true]').waitFor();
    await page.locator('#int-drain').click();
    await page.locator('#int-queue [data-state=sent]').first().waitFor();
    ok('navbat: kutdi, keyin yetkazildi');
    assert(errors.length === 0, `brauzer xatolari yoʻq: ${errors.join(' | ')}`);
  } finally {
    await browser.close();
    server.kill('SIGTERM');
  }
}
main().then(() => console.log('E2E network: OK')).catch(e => { console.error(e.message); process.exit(1); });
