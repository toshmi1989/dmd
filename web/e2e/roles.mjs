/* E2E: sinov rejimida kirish — rol tanlash (parolsiz), rolni tezda almashtirish; administrator faqat login va parol bilan.
   Server DMD_TEST_LOGIN=1 bilan ishga tushadi. Ishga tushirish: npm run e2e:roles   (baza — faqat dmd_dev). */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8767);
const BASE = `http://127.0.0.1:${PORT}`;
const ADMIN = { login: 'admin', password: 'Admin-parol-2026' };
const DIST = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'index.html');
const assert = (c, m) => { if (!c) throw new Error(`KUTILGAN: ${m}`); };
const ok = m => console.log(`  ✓ ${m}`);

/* Maʼlumotni API orqali tayyorlaymiz (administrator login va parol bilan): viloyat → tuman → rahbar, kadrlar xizmati. */
async function seed() {
  let cookie = '';
  const call = async (method, url, body) => {
    const r = await fetch(BASE + url, { method, headers: { 'content-type': 'application/json', 'x-requested-with': 'dmd', cookie }, body: body ? JSON.stringify(body) : undefined });
    const set = r.headers.get('set-cookie'); if (set) cookie = set.split(';')[0];
    if (!r.ok) throw new Error(`${method} ${url}: ${r.status} ${await r.text()}`);
    return r.json();
  };
  await call('POST', '/api/auth/login', { login: ADMIN.login, password: ADMIN.password });
  const region = await call('POST', '/api/org/nodes', { type: 'region', name: 'Namuna viloyati' });
  const d = await call('POST', '/api/org/nodes', { parent_id: region.id, type: 'district', name: 'Namuna tumani' });
  for (const [kind, name, ident] of [['head', 'Ismoilov Rustam', '30101900000001'], ['hr', 'Qodirova Malika', '40101900000002']]) {
    await call('POST', '/api/staff/officials', { node_id: d.id, kind, person: { full_name: name, ident }, start_date: '2026-11-30' });
  }
}

async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: { ...serverEnv(), DMD_TEST_LOGIN: '1' }, stdio: ['ignore', 'inherit', 'inherit'] });
  const browser = await chromium.launch();
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }
    await seed();
    const page = await (await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 } })).newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of 401/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };

    console.log('1. Kirish sahifasi: rollar viloyat → tuman boʻyicha, administrator roʻyxatda yoʻq');
    await page.goto(BASE + '/#/login');
    await page.locator('#role-list').waitFor();
    assert((await page.locator('#role-list [data-place]').count()) === 1, 'bitta joy: Namuna viloyati › Namuna tumani');
    assert((await page.locator('#role-list [data-place]').getAttribute('data-place')) === 'Namuna viloyati › Namuna tumani', 'joy yoʻli koʻrsatilgan');
    const list = await text('#role-list');
    assert(list.includes('Ismoilov Rustam') && list.includes('Qodirova Malika'), 'rahbar va kadrlar xizmati roʻyxatda');
    assert(!list.includes('Platforma administratori'), 'administrator roʻyxatda yoʻq');
    assert(await page.locator('#login').count() === 0 && await page.locator('#password').count() === 0, 'parol maydonlari koʻrinmaydi');
    await shot('30-roles');
    ok('rollar guruhlangan, administrator yoʻq, parol soʻralmaydi');

    console.log('2. Parolsiz kirish va rolni almashtirish');
    await page.getByRole('button', { name: /Kadrlar xizmati.*Qodirova Malika/ }).click();
    await page.locator('#workplace-title').filter({ hasText: 'Kadrlar xizmati' }).waitFor();
    assert((await text('#user-name')).trim() === 'Qodirova Malika', 'kadrlar xizmati xodimi sifatida kirdi — parolsiz');
    await page.locator('#switch-role').click();
    await page.locator('#role-list').waitFor();
    await page.getByRole('button', { name: /Ismoilov Rustam/ }).click();
    await page.locator('#workplace-title').filter({ hasText: 'Boʻlim boshligʻi' }).waitFor();
    assert((await text('#user-name')).trim() === 'Ismoilov Rustam', 'rahbarga almashdi');
    ok('rol tanlash va tez almashtirish ishlaydi; foydalanuvchi almashganda oldingi maʼlumot koʻrinmaydi');

    console.log('3. Administrator — faqat login va parol');
    await page.locator('#logout').click();
    await page.locator('#as-admin').click();
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('#workplace-title').filter({ hasText: 'Platforma administratori' }).waitFor();
    await page.locator('#switch-role').click();
    await page.locator('#role-list').waitFor();
    assert(!(await text('#role-list')).includes('Platforma administratori'), 'almashtirish roʻyxatida administrator yoʻq');
    ok('administrator login va parol bilan kirdi; roʻyxatda koʻrinmaydi');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: rol bilan kirish — 3 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
