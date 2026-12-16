/* E2E: dorixona. Provizor retsept boʻyicha dori beradi, omborni koʻradi, muddati oʻtganini hisobdan chiqaradi, dori qabul qiladi; hamshira ariza beradi →
   bosh hamshira tasdiqlaydi → dorixona beradi; shifokor retsept holatini koʻradi. Baza — faqat dmd_dev. */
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
    page.on('console', m => { if (m.type() === 'error' && !/status of 401/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };
    const place = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
    const enter = async role => { await page.locator(place).getByRole('button', { name: role }).first().click(); };

    const back = async () => { await page.goto(BASE + '/#/roles'); await page.locator('#role-list').waitFor(); };
    const nav = async name => { await page.locator('nav.side__nav a', { hasText: name }).click(); };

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

    console.log('2. Provizor: retsept boʻyicha berish, ombor');
    await enter(/Provizor/);
    const rx = page.locator('#ph-rx [data-rx=enal][data-patient^="Abdullayeva Sevara"]');
    await rx.waitFor();
    assert((await rx.innerText()).includes('Bepul') && (await rx.innerText()).includes('Rp.'), 'retsept lotincha, bepul (reimbursatsiya) belgisi bor');
    await rx.getByRole('button', { name: 'Dorini berish' }).click();
    await page.locator('#ph-rx [data-rx=enal]').waitFor({ state: 'detached' }).catch(() => undefined);
    await nav('Qoldiq va muddatlar');
    await page.locator('#ph-stock').waitFor();
    assert((await text('#ph-stock tr[data-drug=empa]')).includes('minimumdan past'), 'minimumdan past dori belgilangan');
    assert(await page.locator('#ph-stock tr[data-expired]').count() >= 1, 'muddati oʻtgan partiya koʻrinadi');
    await page.getByRole('button', { name: 'Muddati oʻtganlarni hisobdan chiqarish' }).click();
    await page.locator('[data-msg]').getByText(/Hisobdan chiqarilgan partiyalar: 1/).waitFor();
    await page.locator('#ph-drug').selectOption('empa');
    await page.locator('#ph-qty').fill('20');
    await page.locator('#ph-exp').fill('2028-06-30');
    await page.locator('#primary').click();
    await page.locator('[data-msg]').getByText(/Qabul qilindi: partiya/).waitFor();
    await nav('Jurnal va reimbursatsiya');
    await page.locator('#ph-moves [data-kind=writeoff]').first().waitFor();
    assert((await text('#ph-reimb')).includes('Reimbursatsiya'), 'reimbursatsiya hisoboti');
    ok('retsept berildi, ombor, hisobdan chiqarish, kirim, jurnal');

    console.log('3. Ariza: hamshira → bosh hamshira → dorixona');
    await back();
    await enter(/Shifokorgacha koʻrik hamshirasi/);
    await nav('Arizalar');
    await page.locator('#req-cabinet').fill('Protsedura kabineti');
    await page.locator('#req-drug-0').selectOption('syr5');
    await page.locator('#req-qty-0').fill('40');
    await page.locator('#primary').click();
    await page.locator('#requisitions [data-state=sent]').waitFor();
    await back();
    await enter(/Bosh \(katta\) hamshira/);
    await page.locator('#requisitions [data-state=sent]').getByRole('button', { name: 'Tasdiqlash' }).click();
    await page.locator('#requisitions [data-state=approved]').waitFor();
    await back();
    await enter(/Provizor/);
    await nav('Kabinet arizalari');
    await page.locator('#requisitions [data-state=approved]').getByRole('button', { name: 'Berish' }).click();
    await page.locator('#requisitions [data-state=issued]').waitFor();
    await back();
    await enter(/Shifokorgacha koʻrik hamshirasi/);
    await nav('Arizalar');
    await page.locator('#requisitions [data-state=issued]').waitFor();
    ok('ariza yuborildi, tasdiqlandi, berildi, hamshira «Berildi»ni koʻrdi');

    console.log('4. Shifokor retsept holatini koʻradi');
    await back();
    await enter(/Oilaviy shifokor/);
    await nav('Natijalar');
    await page.locator('#rx-status [data-rx=enal][data-state=dispensed]').first().waitFor();
    ok('shifokor: retsept «Berilgan»');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: dorixona — 4 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
