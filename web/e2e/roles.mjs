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
  const browser = await chromium.launch({ args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] });
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }
    const ctx = await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 }, permissions: ['microphone'] });
    // Boshsiz brauzerda nutq yoʻq: robot ovozi va tanish oʻchiriladi — qoʻngʻiroq matn bilan sinanadi (javob maydoni orqali).
    await ctx.addInitScript(() => { for (const k of ['speechSynthesis', 'SpeechRecognition', 'webkitSpeechRecognition']) Object.defineProperty(window, k, { value: undefined, configurable: true }); });
    const page = await ctx.newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of (401|409)/.test(m.text())) errors.push(m.text()); });
    const text = sel => page.locator(sel).innerText();
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };

    console.log('1. Rejim oʻchiq: oddiy login va parol, rollar roʻyxati yoʻq');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').waitFor();
    assert(await page.locator('#role-list').count() === 0, 'rejim oʻchiq: rollar roʻyxati yoʻq');
    ok('standart holat: faqat login va parol');

    console.log('2. Administrator: Kirish sozlamalari → namuna maʼlumotlarni yuklash');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('#workplace-title').filter({ hasText: 'Platforma administratori' }).waitFor();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('[data-switch=test_login]').getByText('Oʻchiq', { exact: true }).waitFor();
    const admin = page.locator('#access-roles tr[data-role="role.platform_admin"] input').first();
    assert(await admin.isChecked() && await admin.isDisabled(), 'administrator uchun parol majburiy va uni olib boʻlmaydi');
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi: 14 bemor/).waitFor({ timeout: 180_000 });
    await page.locator('[data-switch=test_login]').getByText('Yoqilgan', { exact: true }).waitFor();
    await shot('31-access');
    ok('namuna maʼlumotlar yuklandi, rolni tanlab kirish yoqildi');

    console.log('2b. Ovozli yordamchi sozlamalari — administratorda (muhitda emas)');
    await page.locator('nav.side__nav a', { hasText: 'Ovozli yordamchi va Telegram boti' }).click();
    await page.locator('#voice-settings').waitFor();
    await page.locator('#v-pause').fill('1');
    await page.locator('#v-token').fill('123456:TEST-TOKEN-ABCD');
    await page.locator('#voice-save').click();
    await page.locator('.toast').filter({ hasText: 'Sozlamalar saqlandi' }).waitFor();
    assert(/ABCD/.test(await text('[data-secret="telegram.token"]')) && await page.locator('#v-token').inputValue() === '', 'token saqlandi va faqat oxirgi belgilari koʻrinadi');
    await page.locator('[data-secret="telegram.token"]').getByRole('button', { name: 'Oʻchirish' }).click();
    await page.locator('#voice-save').click();
    await page.locator('[data-secret="telegram.token"]').getByText('kiritilmagan').waitFor();
    await shot('31b-voice-settings');
    // ElevenLabs: kalitsiz saqlab boʻlmaydi; ogohlantirish — ovoz chet elga ketadi.
    await page.locator('[name=v-tts] + label, label:has(input[name=v-tts][value=elevenlabs])').filter({ hasText: 'ElevenLabs' }).first().click();
    await page.locator('[data-elevenlabs]').getByText('Oʻzbekistondan tashqaridagi serverga').waitFor();
    await page.locator('#v-el-voice').fill('dQR1p9Ft6NUixxE7xn1l');
    if (process.env.E2E_SHOTS) await page.locator('[data-elevenlabs]').screenshot({ path: join(process.env.E2E_SHOTS, '31c-elevenlabs.png') });
    const errsBefore = errors.length;
    await page.locator('#voice-save').click();
    await page.locator('#voice-settings').getByText('ElevenLabs uchun API kaliti kerak.').waitFor();
    errors.splice(errsBefore).forEach(e => assert(/status of 400/.test(e), `kutilgan 400 dan boshqa xato: ${e}`));     // rad etish — kutilgan javob
    await page.reload();
    await page.locator('#voice-settings').waitFor();
    ok('bot va nutq sozlamalari administrator ekranida; kalit qayta koʻrsatilmaydi');

    console.log('2c. Ovozlarni yozib olish: ibora jonli ovozda (soxta mikrofon), saqlash, sanoq');
    const recs = page.locator('#voice-recordings');
    const before = await recs.locator('[data-rec-progress]').innerText();
    const first = recs.locator('li[data-phrase=todo]').first();
    const phrase = await first.getAttribute('data-text');
    await first.getByRole('button', { name: 'Yozish' }).click();
    await first.getByRole('button', { name: 'Toʻxtatish' }).waitFor();
    await page.waitForTimeout(1500);
    await first.getByRole('button', { name: 'Toʻxtatish' }).click();
    await recs.getByRole('button', { name: 'Saqlash' }).click();
    await page.locator('.toast').filter({ hasText: 'Yozuv saqlandi' }).waitFor();
    await recs.locator('label[for=rec-only-1]').click();
    await recs.locator(`li[data-phrase=done][data-text="${phrase.replace(/"/g, '\\"')}"]`).waitFor();
    assert(await recs.locator('[data-rec-progress]').innerText() !== before, 'sanoq oshdi');
    await shot('31c-voice-recordings');
    ok('ibora yozildi va saqlandi: «' + phrase.slice(0, 40) + '»');

    console.log('3. Rol boʻyicha kirish: shifokor, tarix, rolni almashtirish');
    await page.locator('#logout').click();
    await page.locator('#role-list').waitFor();
    const place = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
    const listed = await text(place);
    for (const role of ['Oilaviy shifokor', 'Shifokorgacha koʻrik hamshirasi', 'Registratura', 'Laborant', 'Poliklinika mudiri']) assert(listed.includes(role), `1-poliklinikada «${role}» roli bor`);
    assert((await page.locator('#role-list [data-place]').count()) >= 6, 'bir nechta joy: tumanlar va muassasalar');
    assert(!(await text('#role-list')).includes('Platforma administratori'), 'administrator roʻyxatda yoʻq');
    await shot('32-roles');
    await page.locator(place).getByRole('button', { name: /Oilaviy shifokor/ }).first().click();
    await page.locator('#workplace-title').filter({ hasText: 'Oilaviy shifokor' }).waitFor();
    await page.locator('#waiting').waitFor();
    const doctorQueue = await text('#waiting');
    assert(doctorQueue.includes('Karimova') && doctorQueue.includes('Rahimov'), 'shifokor navbatida Karimova va Rahimov');
    assert((await text('#waiting [data-patient^="Yusupov"]')).includes('Hamshirada'), 'shifokor navbatida hamshirani kutayotgan bemor ham bor: «Hamshirada»');
    assert(await page.locator('#waiting [data-patient^="Yusupov"]').getByRole('button', { name: 'Oʻzim qabul qilaman' }).count() === 1, 'uni shifokor oʻzi qabul qilishi mumkin');
    await page.locator('#waiting [data-patient^="Karimova"]').getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('#hist-full [data-history]').first().waitFor();
    assert(await page.locator('#hist-full [data-history]').count() === 3 && await page.locator('[data-act=hist-group], [data-group]').count() >= 1, 'tarix: oxirgi 3 ta toʻliq, qolganlari guruhlangan');
    await shot('33-doctor-history');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await page.locator(place).getByRole('button', { name: /Shifokorgacha koʻrik hamshirasi/ }).first().click();
    await page.locator('#workplace-title').filter({ hasText: 'Shifokorgacha koʻrik' }).waitFor();
    await page.locator('#waiting').waitFor();
    const nurseQueue = await text('#waiting');
    assert(nurseQueue.includes('Yusupov') && nurseQueue.includes('Nazarova') && nurseQueue.includes('Tosheva') && !nurseQueue.includes('Karimova'), 'hamshira navbati: uchta bemor');
    ok('shifokor (tarix bilan) va hamshira (navbat) — rolni almashtirib, parolsiz');

    console.log('3a. Demo-navbat: registratura yuboradi → hamshira kartasi miltillaydi → tiklash');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    const regBtn = page.locator(place).getByRole('button', { name: /Registratura/ }).first();
    const nurseBtn = page.locator(place).locator('.rp-role[data-cat=nurse]', { hasText: 'Shifokorgacha koʻrik hamshirasi' }).first();
    await regBtn.and(page.locator('[data-waiting="5"]')).waitFor();
    const nurseBefore = Number(await nurseBtn.getAttribute('data-waiting'));
    await shot('33a-waiting');
    const tip = page.locator(place).locator('[data-basis="role.registry"]').first();
    await tip.scrollIntoViewIfNeeded();
    await tip.locator('button').hover();
    const tipText = await tip.locator('[role=tooltip]').innerText();
    assert(/186/.test(tipText) && /№ \d+/.test(tipText), `registratura asosi: norma va aktlar reyestri talablari — ${tipText}`);
    await page.waitForTimeout(400);
    await shot('33c-basis');
    await page.mouse.move(0, 0);
    if (process.env.E2E_SHOTS) await page.locator(place).screenshot({ path: join(process.env.E2E_SHOTS, '33b-card.png'), animations: 'disabled' });
    await regBtn.click();
    await page.locator('#bookings [data-booking]').first().waitFor();
    await page.locator('#bookings [data-booking][data-state=waiting]').first().getByRole('button', { name: 'Hamshiraga yuborish' }).click();
    await page.locator('#bookings [data-booking][data-state=taken]').first().waitFor();
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await regBtn.and(page.locator('[data-waiting="4"]')).waitFor();
    await nurseBtn.and(page.locator(`[data-waiting="${nurseBefore + 1}"]`)).waitFor();
    await page.locator('[data-rp-cat=waiting]').click();
    assert(await page.locator('#role-list .rp-role:not([data-waiting])').count() === 0, 'filtr «Bemor kutmoqda»: faqat kutilayotgan rollar');
    await page.locator('[data-rp-cat=all]').click();
    await page.locator('#demo-reset-btn').click();
    await page.locator('#demo-reset-btn-yes').click();
    await page.locator('#demo-reset').getByText(/Tiklandi/).waitFor({ timeout: 30_000 });
    await regBtn.and(page.locator('[data-waiting="5"]')).waitFor();
    await nurseBtn.and(page.locator(`[data-waiting="${nurseBefore}"]`)).waitFor();
    ok('karta rollar boʻyicha yuradi, kutilgan rol miltillaydi, tiklash hammasini qaytaradi');

    console.log('3b. Rentgenolog: namuna tekshiruv yaratadi va bayonnoma vositasida ochadi');
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await page.locator(place).getByRole('button', { name: /Rentgenolog shifokor/ }).first().click();
    await page.locator('#workplace-title').filter({ hasText: 'Rentgen' }).waitFor();
    await page.locator('#fd-demo').waitFor();
    const studies = await page.locator('#fd-demo-code option').allInnerTexts();
    assert(studies.length >= 4 && !studies.some(s => /EKG|UTT/i.test(s)), `faqat rentgen kabineti tekshiruvlari: ${studies.join(', ')}`);
    await page.locator('#fd-demo-code').selectOption('fluoro');
    await page.locator('#fd-demo').getByRole('button', { name: 'Namuna tekshiruv yaratish' }).click();
    await page.locator('iframe.fd-tool[data-ready=yes]').waitFor({ timeout: 20_000 });
    await shot('34-fd-demo');
    ok('namuna bemor va yoʻllanma yaratildi, bayonnoma vositasi ochildi');

    console.log('3c. Mening uchastkam: shifokor va oilaviy hamshira — biriktirilgan aholi, koʻrsatkichlar, roʻyxat → karta');
    for (const [role, shotName] of [[/Oilaviy shifokor/, '35-district-doctor'], [/patronaj\) hamshira/, '36-district-nurse']]) {
      await page.goto(BASE + '/#/roles');
      await page.locator('#role-list').waitFor();
      await page.locator(place).getByRole('button', { name: role }).first().click();
      await page.locator('nav.side__nav a', { hasText: 'Mening uchastkam' }).click();
      await page.locator('#district-kpis [data-kpi]').first().waitFor({ timeout: 20_000 });
      const lead = await text('#district-lead');
      const n = Number(lead.match(/(\d+) kishi/)?.[1] ?? 0);
      assert(n >= 20, `uchastkada kamida 20 kishi: ${lead}`);
      assert(await page.locator('[data-kpi=vaccination][data-state=draft]').count() === 1, 'emlash qamrovi hisoblanmaydi: taqvim — qoralama');
      assert(await page.locator('[data-kpi=pregnancy12][data-state=bad]').count() === 1, 'homiladorlar 12 haftagacha: kechikkan bor — jarima chegarasida');
      if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${shotName}.png`), fullPage: true });
      const tabs = { overview: ['inf'], vac: ['vac_over', 'vac_refused'], disp: ['d_over', 'd_gap'], plan: ['inf_nov', 'ev_week'], remote: ['rm_app', 'rm_call', 'rm_excluded'], preg: ['pg_late'] };
      for (const [tab, segs] of Object.entries(tabs)) {
        await page.locator(`#dtab-${tab}`).click();
        for (const seg of segs) {
          const c = Number(await page.locator(`[data-seg=${seg}]`).first().getAttribute('data-count'));
          assert(c >= 1, `segment ${seg} boʻsh emas (${tab})`);
        }
      }
      await page.locator('#dtab-remote').click();
      assert(/yuzma-yuz/.test(await text('#remote-note')), 'masofaviy skrining: masofaviy javob bajarilgan skrining emasligi aytilgan');
      await page.locator('[data-seg=rm_call]').click();
      await page.locator('#district-members [data-member]').first().waitFor();
      assert(/savol/.test(await text('#district-members')), 'qoʻngʻiroq roʻyxati: qaysi skrining va nechta savol');
      const first = page.locator('#district-members [data-member]').first();
      await first.getByRole('button', { name: 'Telegram havolasi' }).click();
      await first.locator('[data-tg-link]').waitFor();
      assert(/\/start [0-9A-F]{8}/.test(await first.locator('[data-tg-link]').innerText()), 'Telegram ulash havolasi (bot nomi sozlanmagan — /start buyrugʻi)');
      await first.getByRole('button', { name: 'Telegramda soʻrov' }).click();
      await first.getByText('Telegrami ulanmagan').waitFor();
      assert(await page.locator('#surveys').count() === 1, 'soʻrovlar roʻyxati masofaviy skrining yorligʻida');
      // Ommaviy qoʻngʻiroq imitatsiyasi: guruh boʻyicha; robot gapiradi, «bemor» yozib javob beradi.
      const grp = page.locator('#call-plan [data-call-group]').first();
      await grp.waitFor();
      assert(/kishi/.test(await grp.innerText()), 'qoʻngʻiroq guruhi: nechta kishi va savol');
      await grp.getByRole('button', { name: /Ommaviy qoʻngʻiroq/ }).click();
      const dlg = page.locator('dialog[data-call-dialog]');
      await dlg.locator('[data-call-status]').getByText('Qoʻngʻiroq qilinmoqda').waitFor();
      await dlg.and(page.locator('[data-phase=listening]')).waitFor({ timeout: 20_000 });
      assert(/Assalomu alaykum/.test(await dlg.locator('[data-call-log] [data-who=bot]').first().innerText()) && /qoʻngʻiroq/.test((await dlg.locator('[data-call-log] [data-who=bot]').allInnerTexts()).join(' ')), 'robot salomlashadi, keyin poliklinikani aytadi');
      const answer = async v => { await dlg.locator('[data-call-input]').fill(v); await dlg.getByRole('button', { name: 'Yuborish' }).click(); await dlg.and(page.locator('[data-phase=listening]')).waitFor({ timeout: 20_000 }); };
      await answer('ha, mayli');
      await answer('ertaga yomgʻir');
      assert(await dlg.locator('[data-call-log] [data-who=me] [data-note]').last().innerText() === 'tushunilmadi', 'tushunilmagan javob belgilanadi va savol qayta soʻraladi');
      await answer('bilmayman');
      if (process.env.E2E_SHOTS) await dlg.screenshot({ path: join(process.env.E2E_SHOTS, `${shotName}-call.png`) });
      await dlg.locator('[data-hangup]').click();
      await dlg.locator('[data-call-summary]').waitFor({ timeout: 20_000 });
      await dlg.getByRole('button', { name: 'Qoʻngʻiroqlarni toʻxtatish' }).click();
      await dlg.and(page.locator('[data-phase=idle]')).waitFor({ timeout: 20_000 });
      await dlg.getByRole('button', { name: 'Yopish' }).click();
      await page.locator('#surveys [data-survey]').first().waitFor();
      assert(/Qoʻngʻiroq/.test(await text('#surveys')), 'qoʻngʻiroq soʻrovi roʻyxatda');
      if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${shotName}-remote.png`), fullPage: true });
      await page.locator('#dtab-preg').click();
      await page.locator('[data-seg=pg_late]').click();
      await page.locator('#district-members [data-member]').first().waitFor();
      assert(/haftada hisobga olingan/.test(await text('#district-members')), 'nega roʻyxatda: qaysi haftada hisobga olingani');
      if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${shotName}-preg.png`), fullPage: true });
      await page.locator('#district-members [data-member]').first().getByRole('button', { name: 'Karta' }).click();
      await page.locator('[data-care-card]').waitFor();
      assert(/Homiladorlik|homilador/i.test(await text('[data-care-card]')), 'bemor kuzatuv kartasi ochildi: homiladorlik bor');
    }
    ok('shifokor va hamshira oʻz uchastkasini koʻradi: koʻrsatkichlar, segmentlar, roʻyxatdan kartaga');

    console.log('4. Administrator rejimni oʻchiradi');
    await page.locator('#switch-role').click();
    await page.locator('#as-admin, #roles-back').first().waitFor();
    await page.goto(BASE + '/#/login');
    await page.locator('#logout').click().catch(() => undefined);
    await page.locator('#as-admin').click();
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#tl-off').click();
    await page.locator('[data-switch=test_login]').getByText('Oʻchiq', { exact: true }).waitFor();
    await page.locator('#logout').click();
    await page.locator('#login').waitFor();
    assert(await page.locator('#role-list').count() === 0, 'oʻchirilgach rollar roʻyxati yoʻq');
    ok('rejim oʻchirildi: yana faqat login va parol');
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: rol bilan kirish — 4 qadam, konsolda xato yoʻq');
  } finally { await browser.close(); server.kill('SIGTERM'); }
}
main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
