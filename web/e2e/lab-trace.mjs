/* E2E: namuna yoʻli (buyruq № 197): punkt (poliklinika) namuna oladi → kuryer yoʻl varaqasi bilan olib boradi → markaziy laboratoriya qabul qiladi,
   natijani kiritadi → kundalik sifat nazorati yozuvidan keyin mudir tasdiqlaydi → shifokor koʻrib chiqadi. Baza — faqat dmd_dev. */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8770);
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
    page.on('console', m => { if (m.type() === 'error' && !/status of 401/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };
    const place = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
    const enter = async role => { await page.locator(place).getByRole('button', { name: role }).first().click(); };

    const hospital = '#role-list [data-district="Shimoliy tuman"] [data-place="Markaziy shifoxona"]';
    const district = '#role-list [data-district="Shimoliy tuman"]';
    const back = async () => { await page.goto(BASE + '/#/roles'); await page.locator('#role-list').waitFor(); };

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

    console.log('2. Namuna olish punkti: shtrix-kod');
    await enter(/Laborant/);
    await page.locator('#lab-worklist [data-patient^="Rahimov Sardor"][data-order=lc_psa]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-lab-order]').waitFor();
    await page.getByRole('button', { name: 'Namuna olindi' }).click();
    await page.locator('[data-trace] [data-step=collected]').waitFor();
    assert(/\d{11}/.test(await text('[data-trace]')), 'namunaga shtrix-kod berildi');
    assert((await text('[data-lab-order]')).includes('kuryer olib ketishini kuting'), 'natija bu yerda kiritilmaydi: namuna markaziy laboratoriyaga ketadi');
    ok('namuna olindi, shtrix-kod, kuryer kutilmoqda');

    console.log('3. Kuryer: yoʻl varaqasi');
    await back();
    await page.locator(district).getByRole('button', { name: /Kuryer/ }).first().click();
    await page.locator('nav.side__nav a', { hasText: 'Namunalarni tashish' }).click();
    await page.locator('#courier-pending li').first().waitFor();
    await page.locator('#courier-pending input[type=checkbox]').first().check();
    await page.locator('#courier-temp').fill('5');
    await page.locator('#primary').click();
    await page.locator('[data-sheet]').first().waitFor();
    ok('yoʻl varaqasi tuzildi (harorat 5 °C)');

    console.log('4. Markaziy laboratoriya: qabul, natija, nazorat, tasdiq');
    await back();
    await page.locator(hospital).getByRole('button', { name: /^Laborant/ }).first().click();
    await page.locator('nav.side__nav a', { hasText: 'Kelgan namunalar' }).click();
    await page.locator('#incoming [data-sheet]').first().waitFor();
    await page.locator('#incoming input[id^=recv-temp]').first().fill('6');
    await page.getByRole('button', { name: 'Qabul qilish' }).click();
    await page.locator('nav.side__nav a', { hasText: 'Tahlillar' }).click();
    await page.locator('#lab-worklist [data-patient^="Rahimov Sardor"][data-order=lc_psa"]'.replace('lc_psa"]','lc_psa]')).getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-param="psa.psa"] input').fill('2,1');
    await page.locator('[data-param="psa.psa"] [data-flag="N"]').waitFor();
    await page.locator('nav.side__nav a', { hasText: 'Sifat nazorati' }).click();
    await page.locator('#primary').click();
    await page.locator('#qc-records [data-qc=daily]').first().waitFor();
    ok('qabul qilindi, natija kiritildi, kundalik nazorat yozildi');
    await back();
    await page.locator(hospital).getByRole('button', { name: /Laboratoriya mudiri/ }).first().click();
    await page.locator('nav.side__nav a', { hasText: 'Tahlillar' }).click();
    await page.locator('#lab-worklist [data-patient^="Rahimov Sardor"][data-order=lc_psa]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('#primary').click();
    await page.locator('[data-lab-order]').getByText('Tasdiqlangan', { exact: true }).waitFor();
    assert((await text('[data-trace]')).includes('Tasdiqlandi') && (await text('[data-trace]')).includes('Kuryerga topshirildi'), 'namuna yoʻli toʻliq: olindi, topshirildi, qabul, natija, tasdiq');
    await shot('54-trace');
    ok('mudir tasdiqladi');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: namuna yoʻli — 4 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
