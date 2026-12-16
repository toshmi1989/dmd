/* E2E: pilot — xodim izoh qoldiradi va haftalik soʻrovga javob beradi; administrator izohni yopadi va mezonlar hisobotini koʻradi.
   Ishga tushirish: npm run e2e:pilot (baza — faqat dmd_dev). */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8771);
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

    console.log('1. Administrator namunani yuklaydi va rol bilan kirishni yoqadi');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('#workplace-title').filter({ hasText: 'Platforma administratori' }).waitFor();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi: 14 bemor/).waitFor({ timeout: 180_000 });
    ok('namuna yuklandi');

    console.log('2. Hamshira izoh qoldiradi');
    await page.locator('#logout').click();
    await page.locator('#role-list').waitFor();
    await page.locator('#role-list [data-place="1-son oilaviy poliklinika"]').getByRole('button', { name: /Shifokorgacha koʻrik hamshirasi/ }).first().click();
    await page.locator('#remark-open').waitFor();
    assert(await page.locator('#survey').count() === 0, 'haftalik soʻrov yoʻq');
    await page.locator('#remark-open').click();
    await page.locator('#rm-text').fill('Bosim maydoni kichik koʻrinadi');
    await page.locator('#rm-sev').selectOption('critical');
    await page.locator('#rm-send').click();
    await page.locator('#remark-sent').waitFor();
    ok('izoh yuborildi, haftalik soʻrov chiqmaydi');

    console.log('3. Administrator izohni yopadi, hisobotni koʻradi');
    await page.locator('#logout').click();
    await page.locator('#as-admin').click();
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Pilot va izohlar' }).click();
    await page.locator('#pilot-criteria').waitFor();
    assert(await page.locator('#pilot-criteria tr[data-criterion]').count() === 6, 'oltita mezon');
    if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, '74-pilot.png') });
    await page.locator('#pilot-print').click();
    await page.locator('[data-sheet="pilot.report"] .print-sheet').getByText('Pilot hisoboti').waitFor();
    await page.locator('label[for=pilot-tab-1]').click();
    const card = page.locator('[data-remark]').first();
    await card.waitFor();
    await card.locator('input').fill('Maydon kattalashtirildi');
    await card.getByRole('button', { name: 'Yopish', exact: true }).click();
    await page.locator('[data-remark][data-status=closed]').first().waitFor();
    ok('izoh yopildi');
    console.log('4. Hisobotlar: tayyor koʻrsatkich, katakni yozuvlargacha ochish');
    await page.locator('nav.side__nav a', { hasText: 'Hisobotlar' }).click();
    await page.locator('#rep-code').selectOption('rep.workload.day');
    await page.locator('#rep-since').fill('2020-01-01');
    await page.locator('#rep-run').click();
    await page.locator('#rep-table').waitFor();
    assert(await page.locator('#rep-table tbody tr').count() >= 1, 'hisobotda qatorlar bor (namuna tashriflari)');
    await page.locator('#rep-table [data-drill]').first().click();
    await page.locator('[data-drill-list] li').first().waitFor();
    if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, '75-report.png') });
    ok('hisobot hisoblandi, katak yozuvlargacha ochildi');
    assert(errors.length === 0, `brauzer xatolari yoʻq: ${errors.join(' | ')}`);
  } finally {
    await browser.close();
    server.kill('SIGTERM');
  }
}
main().then(() => console.log('E2E pilot: OK')).catch(e => { console.error(e.message); process.exit(1); });
