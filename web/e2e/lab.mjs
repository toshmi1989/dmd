/* E2E: laboratoriya. Namuna maʼlumotlarda Abdullayeva imzolangan qabulida 3 ta tahlil buyurtma qilingan: laborant namuna oladi, natijalarni kiritadi
   (bayroqlar serverdan), tasdiqlaydi; shifokor «Natijalar»da koʻrib chiqadi. Baza — faqat dmd_dev. */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8769);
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

    console.log('2. Laborant: navbat, namuna, natijalar');
    await enter(/Laborant/);
    await page.locator('#lab-worklist').waitFor();
    const rows = page.locator('#lab-worklist [data-patient^="Abdullayeva Sevara"]');
    assert(await rows.count() === 3, 'Abdullayevaning uchta tahlili laboratoriya navbatida');
    await page.locator('#lab-worklist [data-patient^="Abdullayeva Sevara"][data-order=oak]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-lab-order]').waitFor();
    assert((await text('[data-lab-order]')).includes('Bemorni tayyorlash') || (await page.locator('[data-prep]').count()) >= 1, 'tayyorgarlik koʻrsatilgan');
    assert((await text('[data-ref-context]')).includes('I10'), 'yoʻllanma konteksti: tashxis I10 koʻrinadi');
    await page.getByRole('button', { name: 'Namuna olindi' }).click();
    await page.locator('[data-lab-order] [data-test=cbc]').waitFor();
    await page.locator('[data-param="cbc.hb"] input').fill('98');
    await page.locator('[data-param="cbc.hb"] [data-flag="L"]').waitFor();                 // server bayrogʻi: ↓ past
    await page.locator('[data-param="cbc.wbc"] input').fill('6,1');
    await page.locator('[data-param="cbc.wbc"] [data-flag="N"]').waitFor();
    await shot('51-lab-entry');
    await page.locator('#primary').click();
    await page.locator('[data-lab-order]').getByText('Tasdiqlangan', { exact: true }).waitFor();
    ok('natija kiritildi, bayroqlar serverdan, tasdiqlandi');

    console.log('3. Shifokor: kelgan natija, koʻrib chiqish');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Oilaviy shifokor/);
    await page.locator('nav.side__nav a', { hasText: 'Natijalar' }).click();
    const card = page.locator('#results [data-result=oak][data-patient^="Abdullayeva Sevara"]');
    await card.waitFor();
    assert((await card.innerText()).includes('Koʻrib chiqishni kutmoqda') && (await card.innerText()).includes('Gemoglobin'), 'natija jadvali va «koʻrib chiqishni kutmoqda»');
    await card.getByRole('button', { name: 'Koʻrib chiqdim' }).click();
    await card.getByText('Koʻrib chiqilgan — bemor koʻradi').waitFor();
    await shot('52-doctor-results');
    ok('shifokor koʻrib chiqdi — endi bemor koʻradi');
    console.log('4. Funksional diagnostika: EKG bayonnomasi, imzo, shifokor koʻrib chiqadi');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Funksional diagnostika shifokori/);
    await page.locator('#fd-worklist [data-order=ecg][data-patient^="Abdullayeva Sevara"]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-fd-order]').waitFor();
    assert((await text('[data-ref-context]')).includes('I10'), 'EKG yoʻllanmasi ham kontekstni olib keladi');
    // EKG — buyurtmachining tuzilmali bayonnoma vositasi (web/fd-tool) Platforma ichida.
    await page.locator('[data-fd-tool="ecg:ecg"] iframe.fd-tool[data-ready=yes]').waitFor();
    const tool = page.frameLocator('iframe.fd-tool');
    assert(await tool.locator('#p_name').inputValue() === (await text('[data-fd-order] h2')), 'bemor ismi Platformadan, vositada');
    assert(await tool.locator('#p_name').evaluate(el => el.readOnly), 'bemor ismini vositada oʻzgartirib boʻlmaydi');
    assert(await tool.locator('#btnSign').isDisabled(), 'toʻliq boʻlmagan bayonnoma imzolanmaydi');
    assert((await tool.locator('#patient').innerText()).includes('Bemor va tekshiruv'), 'oʻzbekcha matn');
    assert(!/[ўқғҳ]/.test(await tool.locator('body').innerText()), 'oʻzbekcha matn lotin yozuvida');
    // Qiymatlar — vositaning oʻz misolidagi EKG (tez toʻldirish uchun), qolgani — vositaning tugmalari bilan.
    await tool.locator('body').evaluate(() => {
      S.vals.ecg = { purpose: 'dx', spd: '25', amp: '10', vis: 'ok', rhy: 'sin', reg: 'r', hr: 78, ext: 'no', pr: 168, qrs: 96, qt: 392, axis: -15, avb: 'n', bbb: 'n', wpw: 'no', st: 'n', tw: 'n', q: 'no', sv1: 13, rv5: 19, hyp: 'no', urgent: 'no' };
      S.patient.dev_ecg = '12 kanalli elektrokardiograf';
      renderPatient(); renderForm(); refresh();
    });
    await tool.locator('#btnSign:not([disabled])').waitFor();
    // Qoralama serverga yozildi: sahifani qayta ochganda qiymatlar joyida.
    await page.waitForTimeout(1500);
    await page.reload();
    await page.locator('#fd-worklist [data-order=ecg][data-patient^="Abdullayeva Sevara"]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-fd-tool="ecg:ecg"] iframe.fd-tool[data-ready=yes]').waitFor();
    await page.frameLocator('iframe.fd-tool').locator('#btnSign:not([disabled])').waitFor();
    await shot('53-fd-protocol');
    await page.frameLocator('iframe.fd-tool').locator('#btnSign').click();
    await page.getByText('Sinov imzosi — yuridik kuchga ega emas').waitFor();
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Oilaviy shifokor/);
    await page.locator('nav.side__nav a', { hasText: 'Natijalar' }).click();
    const ecg = page.locator('#results [data-result=ecg][data-patient^="Abdullayeva Sevara"]');
    await ecg.waitFor();
    assert(/[Ss]inus/.test(await ecg.innerText()), `shifokor EKG xulosasini koʻradi: ${await ecg.innerText()}`);
    await ecg.getByRole('button', { name: 'Koʻrib chiqdim' }).click();
    await ecg.getByText('Koʻrib chiqilgan — bemor koʻradi').waitFor();
    ok('protokol imzolandi, shifokor koʻrib chiqdi');
    console.log('5. Mutaxassis: yoʻllanma boʻyicha xulosa');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Tor mutaxassis/);
    await page.locator('#fd-worklist [data-order=endo][data-patient^="Abdullayeva Sevara"]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-fd-order]').waitFor();
    await page.locator('#f-form-specialist-visit-findings').fill('Qand diabeti belgilari yoʻq');
    await page.locator('#f-form-specialist-visit-dx_text').fill('Endokrin kasallik aniqlanmadi');
    await page.locator('#f-form-specialist-visit-conclusion').fill('Kuzatuv davom etadi');
    await page.locator('[data-field="urgent"] label', { hasText: 'Yoʻq' }).click();
    await page.locator('#primary:not([aria-disabled])').waitFor();
    await page.locator('#primary').click();
    await page.getByText('Sinov imzosi — yuridik kuchga ega emas').waitFor();
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await enter(/Oilaviy shifokor/);
    await page.locator('nav.side__nav a', { hasText: 'Natijalar' }).click();
    const sp = page.locator('#results [data-result=endo][data-patient^="Abdullayeva Sevara"]');
    await sp.waitFor();
    assert((await sp.innerText()).includes('Kuzatuv davom etadi'), 'shifokor mutaxassis xulosasini koʻradi');
    await sp.getByRole('button', { name: 'Koʻrib chiqdim' }).click();
    await sp.getByText('Koʻrib chiqilgan — bemor koʻradi').waitFor();
    ok('mutaxassis xulosasi qaytdi, shifokor koʻrib chiqdi');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: laboratoriya, diagnostika, mutaxassis — 5 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
