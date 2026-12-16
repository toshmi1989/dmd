/* E2E: hamrohlik — shifokor bemorni dispanser hisobiga oladi, hamshira homiladorlikni va emlashni qayd etadi. Ishga tushirish: npm run e2e:care (baza — faqat dmd_dev). */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8773);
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

    console.log('1. Namuna yuklanadi; shifokor bemorni dispanser hisobiga oladi');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi/).waitFor({ timeout: 180_000 });
    await page.locator('#logout').click();
    await roleLogin('1-son oilaviy poliklinika', /Oilaviy shifokor/);
    await page.locator('.side__nav').getByRole('link', { name: 'Bemorni kuzatish kartasi' }).click();
    await page.locator('#cp-q').fill('Abdullayeva Sevara');
    await page.locator('#cp-found').getByRole('button', { name: 'Ochish' }).first().click();
    await page.locator('[data-care-card]').waitFor();
    await page.locator('#ds-nos').selectOption('fd1');
    await page.locator('#ds-basis').fill('AG 2 daraja, shifokor qarori');
    await page.locator('#ds-save').click();
    await page.locator('[data-disp=fd1][data-state=active]').waitFor();
    ok('dispanser hisobiga olindi, reja tuzildi');

    console.log('2. Hamshira homiladorlikni qayd etadi va emlashni yozadi');
    await page.locator('#logout').click();
    await roleLogin('1-son oilaviy poliklinika', /Shifokorgacha koʻrik hamshirasi/);
    await page.locator('.side__nav').getByRole('link', { name: 'Bemorni kuzatish kartasi' }).click();
    await page.locator('#cp-q').fill('Hamidova Zilola');
    await page.locator('#cp-found').getByRole('button', { name: 'Ochish' }).first().click();
    await page.locator('#pg-weeks').fill('9');
    await page.locator('#pg-save').click();
    await page.locator('[data-pregnancy=active]').waitFor();
    await page.locator('#vc-v').selectOption('flu');
    await page.locator('#vc-ser').fill('F-2026-01');
    const exp = new Date(Date.now() + 200 * 864e5).toISOString().slice(0, 10);
    await page.locator('#vc-exp').fill(exp);
    await page.locator('#vc-consent').check();
    await page.locator('#vc-save').click();
    await page.locator('[data-vacc=flu]').waitFor();
    ok('homiladorlik hisobga olindi, emlash yozildi');

    console.log('3. Bola kartasida emlash rejasi: qoralama taqvim, muddati oʻtgan doza — yozish');
    await page.getByRole('button', { name: 'Boshqa bemor' }).click();
    await page.locator('#cp-q').fill('Tosheva Malika');
    await page.locator('#cp-found').getByRole('button', { name: 'Ochish' }).first().click();
    await page.locator('#vac-plan tr[data-dose]').first().waitFor();
    assert(await page.locator('#vac-plan [data-dose="KPK-2"]').count() === 1, 'reja: 6 yoshda KPK-2');
    assert(/qoralama/.test(await page.locator('#vac-plan').innerText()), 'taqvim qoralama ekani yozilgan');
    assert(await page.locator('#vac-plan tr[data-state=done]').count() >= 5, 'oʻtgan dozalar qayd etilgan');
    ok('emlash rejasi koʻrinadi');
    await page.locator('#vac-plan').scrollIntoViewIfNeeded(); if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, '71-vac-plan.png') });
    assert(errors.length === 0, `brauzer xatolari yoʻq: ${errors.join(' | ')}`);
  } finally {
    await browser.close();
    server.kill('SIGTERM');
  }
}
main().then(() => console.log('E2E care: OK')).catch(e => { console.error(e.message); process.exit(1); });
