/* E2E: administrator panelda «Kirish sozlamalari» orqali namuna maʼlumotlarni yuklaydi va rol tanlab kirishni yoqadi; shundan keyin
   rol boʻyicha kirish, rolni tez almashtirish va yana oʻchirish. Muhit oʻzgaruvchisi kerak emas. Ishga tushirish: npm run e2e:roles (baza — faqat dmd_dev). */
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

    console.log('1. Administrator konstruktorni ochadi, paket yaratadi, qoralama qoʻshadi');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('#workplace-title').filter({ hasText: 'Platforma administratori' }).waitFor();
    await page.locator('nav.side__nav a', { hasText: 'Konstruktor' }).click();
    await page.locator('#cn-title').fill('Epid savol matni');
    await page.locator('#cn-create').click();
    await page.locator('[data-package][data-state=draft]').waitFor();
    await page.locator('#cn-add').selectOption('form.doctor.epid');
    await page.locator('#cn-add-do').click();
    await page.locator('[data-draft="form.doctor.epid"]').waitFor();
    ok('paket va qoralama yaratildi');

    console.log('2. Savol yozuvi oʻzgaradi, eʼlon izohsiz ham, tekshiruvsiz ham yopiq');
    await page.locator('[data-field-pick=contact]').click();
    await page.locator('#fe-label-uz').fill('Kasal bilan aloqa boʻlganmi? (yangi)');
    await page.getByRole('button', { name: 'Qoralamani saqlash' }).click();
    await page.locator('#cn-publish[aria-disabled=true], #cn-publish:disabled').waitFor();
    ok('eʼlon tugmasi izohsiz yopiq');

    console.log('3. Tekshiruv, izoh, eʼlon');
    await page.locator('#cn-check').click();
    await page.locator('[data-report=ok]').waitFor();
    await page.locator('#cn-comment').fill('Savol matni aniqlashtirildi');
    await page.locator('#cn-publish').click();
    await page.locator('[data-package][data-state=published]').waitFor();
    const live = await (await fetch(`${BASE}/api/descriptions/form.doctor.epid`, { headers: { cookie: (await page.context().cookies()).map(c => `${c.name}=${c.value}`).join('; ') } })).text();
    assert(live.includes('(yangi)'), 'eʼlondan keyin yangi matn jonli versiyada');
    ok('eʼlon qilindi: jonli versiyada yangi matn');

    console.log('4. Qaytarish');
    await page.locator('#cn-rb-comment').fill('Kerak emas ekan');
    await page.locator('#cn-rollback').click();
    await page.locator('[data-package-row][data-state=rolled_back]').first().waitFor({ timeout: 10_000 }).catch(async () => { await page.getByRole('button', { name: 'Paketlar roʻyxati' }).click(); await page.locator('[data-package-row][data-state=rolled_back]').first().waitFor(); });
    const back = await (await fetch(`${BASE}/api/descriptions/form.doctor.epid`, { headers: { cookie: (await page.context().cookies()).map(c => `${c.name}=${c.value}`).join('; ') } })).text();
    assert(!back.includes('(yangi)'), 'qaytarilgandan keyin eski matn');
    ok('qaytarildi: eski matn tiklandi');

    console.log('5. Savollar banki va bogʻlanishlar paneli ochiladi');
    await page.locator('nav.side__nav a', { hasText: 'Savollar banki' }).click();
    await page.locator('#bank-table tbody tr').first().waitFor();
    await page.locator('nav.side__nav a', { hasText: 'Bogʻlanishlar paneli' }).click();
    await page.locator('#links-summary').waitFor();
    ok('bank va panel ishlaydi');
    console.log('6. Hujjatlar va qamrov; asos muharriri; belgilangan eʼlon ogohlantirishi');
    await page.locator('nav.side__nav a', { hasText: 'Hujjatlar va qamrov' }).click();
    await page.locator('#acts-table tbody tr').first().waitFor();
    assert(await page.locator('#acts-summary').innerText().then(x => /Bajarilmagan: \d+/.test(x)), 'qamrov hisoboti: bajarilmagan talablar soni');
    await page.locator('nav.side__nav a', { hasText: 'Konstruktor' }).click();
    await page.locator('#cn-title').fill('Rejalashtirilgan');
    await page.locator('#cn-create').click();
    await page.locator('[data-package][data-state=draft]').waitFor();
    await page.locator('#cn-add').selectOption('form.doctor.epid');
    await page.locator('#cn-add-do').click();
    await page.locator('[data-draft="form.doctor.epid"] [data-basis-editor]').waitFor();
    await page.locator('[data-field-pick=contact]').click();
    await page.locator('#fe-retired').waitFor();
    await page.locator('#fe-label-uz').fill('Aloqa (rejalashtirilgan)');
    await page.getByRole('button', { name: 'Qoralamani saqlash' }).click();
    await page.locator('#cn-check').click();
    await page.locator('[data-report=ok]').waitFor();
    await page.locator('#cn-comment').fill('Tungi eʼlon');
    const soon = new Date(Date.now() + 20 * 60_000); const pad = n => String(n).padStart(2, '0');
    await page.locator('#cn-at').fill(`${soon.getFullYear()}-${pad(soon.getMonth() + 1)}-${pad(soon.getDate())}T${pad(soon.getHours())}:${pad(soon.getMinutes())}`);
    await page.locator('#cn-notice').fill('30');
    await page.locator('#cn-schedule').click();
    await page.locator('[data-scheduled]').waitFor();
    await page.reload();
    await page.getByText(/Tez orada oʻzgarish/).first().waitFor({ timeout: 40_000 });
    ok('asos muharriri, qamrov hisoboti, belgilangan eʼlon va ogohlantirish');
    console.log('7. Marshrut muharriri: grafik, zanjir rejimi, muddatni oʻzgartirib eʼlon qilish');
    await page.locator('nav.side__nav a', { hasText: 'Konstruktor' }).click();
    await page.getByRole('button', { name: 'Paketlar roʻyxati' }).click().catch(() => undefined);
    await page.locator('#cn-title').fill('Marshrut muddati');
    await page.locator('#cn-create').click();
    await page.locator('[data-package][data-state=draft]').waitFor();
    await page.locator('#cn-add').selectOption('route.clinic.visit');
    await page.locator('#cn-add-do').click();
    await page.locator('[data-route-editor]').waitFor();
    assert(await page.locator('[data-stage-node]').count() === 5, 'grafda 5 bosqich');
    await page.locator('[data-stage-node=nurse]').click();
    await page.locator('#rt-chain').check();
    assert(await page.locator('.route-graph__node--dim').count() === 0, 'zanjir: hamma bosqich hamshiraga bogʻliq');
    await page.locator('[data-transition="nurse>doctor"] input[id^=rt-sla]').fill('25');
    await page.getByRole('button', { name: 'Qoralamani saqlash' }).click();
    await page.locator('#cn-check').click();
    await page.locator('[data-report=ok]').waitFor();
    await page.locator('#cn-comment').fill('Shifokorni kutish — 25 daqiqa');
    await page.locator('#cn-publish').click();
    await page.locator('[data-package][data-state=published]').waitFor();
    ok('marshrut muddati oʻzgartirildi va eʼlon qilindi');
    console.log('8. Qoida muharriri: etalon senariy notoʻgʻri oʻzgarishni toʻxtatadi, toʻgʻrisi eʼlon qilinadi');
    await page.getByRole('button', { name: 'Paketlar roʻyxati' }).click().catch(() => undefined);
    await page.locator('#cn-title').fill('Qoida chegarasi');
    await page.locator('#cn-create').click();
    await page.locator('[data-package][data-state=draft]').waitFor();
    await page.locator('#cn-add').selectOption('rule.progn.dm2');
    await page.locator('#cn-add-do').click();
    await page.locator('[data-rule-editor]').waitFor();
    await page.locator('#lf-val-bmi').fill('40');
    await page.getByRole('button', { name: 'Qoralamani saqlash' }).click();
    await page.locator('#cn-check').click();
    await page.locator('[data-report=fail]').waitFor();
    await page.locator('[data-scenario="scn.dm2_risk"]').waitFor();
    assert(await page.locator('#cn-publish[aria-disabled=true], #cn-publish:disabled').count() === 1, 'etalon senariy buzilganda eʼlon yopiq');
    await page.locator('#lf-val-bmi').fill('27');
    await page.getByRole('button', { name: 'Qoralamani saqlash' }).click();
    await page.locator('#sb-facts').fill('bmi=31.2\nform.nurse.risk.fdm=yes');
    await page.locator('#sb-run').click();
    await page.locator('[data-fired] [data-rule="rule.progn.dm2"]').waitFor();
    await page.locator('#cn-check').click();
    await page.locator('[data-report=ok]').waitFor();
    await page.locator('[data-scenarios-run]').waitFor();
    await page.locator('#cn-comment').fill('ITM chegarasi 27');
    await page.locator('#cn-publish').click();
    await page.locator('[data-package][data-state=published]').waitFor();
    ok('qoida chegarasi: buzuvchi oʻzgarish bloklandi, toʻgʻrisi eʼlon qilindi');
    assert(errors.length === 0, `brauzer xatolari yoʻq: ${errors.join(' | ')}`);
  } finally {
    await browser.close();
    server.kill();
  }
}
main().then(() => console.log('E2E constructor: OK')).catch(e => { console.error(e.message); process.exit(1); });
