/* Namoyish videosi: ambulatoriya kartasini toʻldirish — registratura → hamshira → shifokor → imzo.
   Ekranda ruscha izohlar (taqdimot uchun), sichqoncha koʻrsatkichi chiziladi. Baza — faqat dmd_dev (namuna yuklanadi).
   Ishga tushirish: npm run build && VIDEO_DIR=/papka node e2e/demo-video.mjs  → /papka/*.webm (ffmpeg bilan mp4 ga). Barcha ismlar toʻqima. */
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8774);
const BASE = `http://127.0.0.1:${PORT}`;
const ADMIN = { login: 'admin', password: 'Admin-parol-2026' };
const DIST = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'index.html');
const OUT = process.env.VIDEO_DIR ?? join(process.cwd(), 'video');
const PATIENT = 'Saidova Gulnora';
const PLACE = '#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]';
const SIZE = { width: 1280, height: 800 };
const PACE = Number(process.env.VIDEO_PACE ?? 1);       // 0.3 — tez tekshirish uchun

/* Har bir sahifada: izoh paneli, sarlavha kartasi, sichqoncha koʻrsatkichi va bosish izi. */
const OVERLAY = () => {
  const css = `
    #__cap{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);max-width:1100px;z-index:2147483646;pointer-events:none;
      background:rgba(15,23,42,.92);color:#fff;font:500 21px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding:12px 22px;border-radius:12px;
      box-shadow:0 8px 30px rgba(0,0,0,.35);opacity:0;transition:opacity .25s}
    #__cap b{color:#7dd3fc;font-weight:650}
    #__card{position:fixed;inset:0;z-index:2147483647;display:none;align-items:center;justify-content:center;pointer-events:none;
      background:linear-gradient(135deg,#0f172a,#1e3a5f);color:#fff;font:400 24px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
    #__card .in{max-width:980px;padding:0 40px}
    #__card h1{font-size:44px;line-height:1.2;margin:0 0 18px;font-weight:700;color:#fff}
    #__card .k{color:#7dd3fc;font-size:20px;letter-spacing:.08em;text-transform:uppercase;margin-bottom:10px}
    #__card ul{margin:10px 0 0;padding-left:28px}#__card li{margin:6px 0}
    #__ptr{position:fixed;left:0;top:0;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;z-index:2147483645;pointer-events:none;
      background:rgba(239,68,68,.35);border:2px solid rgba(239,68,68,.9);transition:transform .12s}
    #__ptr.down{transform:scale(.6);background:rgba(239,68,68,.7)}
    .__hl{outline:3px solid #f59e0b !important;outline-offset:3px !important;border-radius:6px;transition:outline-color .3s}`;
  const mount = () => {
    if (document.getElementById('__cap')) return;
    const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
    for (const id of ['__cap', '__card', '__ptr']) { const d = document.createElement('div'); d.id = id; document.body.appendChild(d); }
    const p = document.getElementById('__ptr');
    addEventListener('mousemove', e => { p.style.left = e.clientX + 'px'; p.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', () => p.classList.add('down'), true);
    addEventListener('mouseup', () => p.classList.remove('down'), true);
  };
  if (document.body) mount(); else addEventListener('DOMContentLoaded', mount);
};

async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  mkdirSync(OUT, { recursive: true });
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: serverEnv(), stdio: ['ignore', 'inherit', 'inherit'] });
  const browser = await chromium.launch();
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }

    /* Tayyorlov (yozilmaydi): administrator namunani yuklaydi — rollar boʻyicha kirish ochiladi. */
    console.log('0. Namuna yuklanmoqda');
    const prep = await (await browser.newContext({ locale: 'uz-UZ', viewport: SIZE })).newPage();
    await prep.goto(BASE + '/#/login');
    await prep.locator('#login').fill(ADMIN.login);
    await prep.locator('#password').fill(ADMIN.password);
    await prep.locator('#auth-primary').click();
    await prep.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await prep.locator('#demo-load').click();
    await prep.locator('[data-switch=demo]').getByText(/Yuklandi/).waitFor({ timeout: 240_000 });
    await prep.context().close();

    const context = await browser.newContext({ locale: 'uz-UZ', viewport: SIZE, recordVideo: { dir: OUT, size: SIZE } });
    await context.addInitScript(OVERLAY);
    const page = await context.newPage();
    page.setDefaultTimeout(20_000);
    page.on('pageerror', e => console.log('  pageerror:', e.message));

    const wait = ms => page.waitForTimeout(Math.round(ms * PACE));
    const caption = async (html, ms = 3500) => {
      await page.evaluate(h => { const c = document.getElementById('__cap'); if (!c) return; c.innerHTML = h; c.style.opacity = h ? '1' : '0'; }, html);
      if (ms) await wait(ms);
    };
    const card = async (html, ms = 6000) => {
      await page.evaluate(h => { const c = document.getElementById('__card'); c.innerHTML = `<div class="in">${h}</div>`; c.style.display = 'flex'; }, html);
      await wait(ms);
      await page.evaluate(() => { document.getElementById('__card').style.display = 'none'; });
    };
    const hl = async (loc, ms = 2500) => {
      await loc.first().scrollIntoViewIfNeeded().catch(() => {});
      await loc.first().evaluate(e => e.classList.add('__hl')).catch(() => {});
      await wait(ms);
      await loc.first().evaluate(e => e.classList.remove('__hl')).catch(() => {});
    };
    const type = async (loc, value, delay = 70) => { await loc.click(); await loc.fill(''); await loc.pressSequentially(value, { delay: Math.round(delay * PACE) }); };
    const click = async (loc, ms = 600) => { await loc.first().scrollIntoViewIfNeeded().catch(() => {}); await loc.first().hover(); await wait(350); await loc.first().click(); await wait(ms); };
    const roleLogin = async role => {
      await page.goto(BASE + '/#/roles');
      await page.locator('#role-list').waitFor();
      await click(page.locator(PLACE).getByRole('button', { name: role }));
    };
    const openStep = () => page.locator('#steps .step[data-state=open]:visible');
    async function answerMissing(scope) {
      for (let guard = 0; guard < 120; guard++) {
        const m = scope.locator('[data-missing]').first();
        if (!(await m.count())) return;
        const field = await m.getAttribute('data-field');
        const option = m.locator('.seg label').first();
        if (await option.count()) await option.click();
        else {
          const input = m.locator('input').first();
          await input.fill((await input.getAttribute('type')) === 'date' ? '2026-11-01' : (await input.getAttribute('inputmode')) === 'decimal' ? '5' : 'Sinov matni');
        }
        await scope.locator(`[data-field="${field}"]:not([data-missing])`).first().waitFor();
      }
      throw new Error('majburiy maydonlar tugamadi');
    }
    async function passSteps(special = {}) {
      for (let guard = 0; guard < 30; guard++) {
        const step = openStep();
        if (!(await step.count())) return;
        const key = await step.getAttribute('data-key');
        const block = await step.getAttribute('data-step-block');
        const mine = page.locator(`#steps .step[data-key="${key}"]:visible`);
        await wait(500);
        if (special[key] && (await special[key](mine)) === true) return;
        if (!block) { await answerMissing(mine); await click(mine.locator('#primary'), 300); }
        else if (!special[key]) await click(mine.locator('[data-block] #primary'), 300);
        await page.locator(`#steps .step[data-key="${key}"][data-state=done]:visible`).waitFor();
      }
      throw new Error('qadamlar tugamadi');
    }

    /* ───── Kirish ───── */
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list').waitFor();
    await card(`<div class="k">Демонстрация</div><h1>Электронная амбулаторная карта</h1>
      <p>Один приём от регистратуры до подписи врача. Показываем:</p>
      <ul><li>как быстро заполняется карта — система подставляет, считает и предлагает;</li>
      <li>проверки правильности вводимых значений;</li><li>обоснование назначений со ссылкой на протокол;</li>
      <li>опасные сочетания лекарств;</li><li>проверку карты перед подписью.</li></ul>
      <p style="margin-top:18px;font-size:18px;opacity:.75">Пациентка вымышлена. Интерфейс — на узбекском, пояснения — на русском.</p>`, 9000);
    await caption('Вход по ролям (тестовый режим): регистратура, медсестра, врач — <b>без паролей</b>.', 3500);

    /* ───── 1. Registratura ───── */
    console.log('1. Registratura');
    await roleLogin(/Registratura/);
    await page.locator('.page h1').filter({ hasText: 'Registratura' }).waitFor();
    await caption('<b>Регистратура.</b> Новая пациентка: ФИО, пол, дата рождения — и запись на приём.', 1500);
    await type(page.locator('#patient-name'), PATIENT);
    await click(page.locator('.seg label').filter({ hasText: 'Ayol' }));
    await page.locator('#patient-birth').fill('1968-05-10');
    await wait(800);
    await click(page.locator('#primary'), 1200);
    await type(page.locator('#book-purpose'), 'Harorat, yoʻtal');
    await caption('Одна главная кнопка на экране — пользователь не ищет, что нажать дальше.', 2500);
    await click(page.locator('#primary'));
    await page.locator('.toast').filter({ hasText: 'qabulga yozildi' }).waitFor();
    await wait(1500);

    /* ───── 2. Hamshira ───── */
    console.log('2. Hamshira');
    await roleLogin(/Shifokorgacha koʻrik hamshirasi/);
    await page.locator(`#waiting [data-patient="${PATIENT}"]`).waitFor();
    await caption('<b>Доврачебный осмотр.</b> Пациентка уже в очереди медсестры.', 2500);
    await click(page.locator(`#waiting [data-patient="${PATIENT}"] button`).last(), 1500);
    await page.locator('[data-visit-card="card.nurse"]').waitFor();
    await caption('Карта разбита на шаги. Открыт только текущий; заполненные сворачиваются в одну строку.', 3500);
    await passSteps({
      purpose: async step => {
        await caption('Цель визита и жалоба → система <b>предлагает тип обращения</b> (острое — без анамнеза жизни, короче путь).', 1000);
        await click(step.locator('[data-field=purpose] label').filter({ hasText: 'Oʻtkir kasallik' }));
        await click(step.locator('[data-field=complaints] label').filter({ hasText: 'Harorat' }));
        await wait(1500);
      },
      vitals: async step => {
        await page.locator('[data-track-choice]').getByText(/Taklif: Oʻtkir/).waitFor();
        await hl(page.locator('[data-track-choice]'), 2000);
        await click(page.locator('[data-track-choice] label').filter({ hasText: 'Oʻtkir' }));
        await caption('<b>Проверки ввода.</b> Число вне допустимого диапазона поле просто не принимает (АД 999).', 500);
        await type(step.locator('[data-field=sys] input'), '999');
        await wait(2500);
        await type(step.locator('[data-field=sys] input'), '162');
        await caption('Невозможное значение: <b>диастолическое выше систолического</b> — ошибка объясняется, сохранить нельзя.', 500);
        await type(step.locator('[data-field=dia] input'), '180');
        await step.locator('[data-input-check=bp_order][data-check-level=block]').waitFor();
        await hl(step.locator('[data-input-check=bp_order]'), 3500);
        await type(step.locator('[data-field=dia] input'), '98');
        await type(step.locator('[data-field=hr] input'), '80');
        await caption('Необычное, но возможное значение (<b>t 34,2 °C</b>) — система просит перемерить и подтвердить.', 500);
        await type(step.locator('[data-field=temp] input'), '34,2');
        await step.locator('[data-check-ok=temp_odd]').waitFor();
        await hl(step.locator('[data-input-check=temp_odd]'), 3500);
        await caption('Исправили на реальное значение — предупреждение исчезло само.', 500);
        await type(step.locator('[data-field=temp] input'), '38,4');
        await step.locator('[data-input-check=temp_odd]').waitFor({ state: 'detached' });
        await page.locator('#autosave').getByText('Qoralama saqlandi').waitFor();
        await caption('Черновик сохраняется сам. Сервер оценивает показатель по возрастной норме — <b>метка рядом с полем</b>.', 500);
        await step.locator('[data-field=sys] [data-flag-level]').waitFor();
        await hl(step.locator('[data-field=sys]'), 3500);
      },
      anthropometry: async step => {
        await caption('Рост ввели в метрах («1,65») — система <b>предлагает исправить на 165 см</b> одним нажатием.', 500);
        await type(step.locator('[data-field=height] input'), '1,65');
        await hl(step.locator('[data-check-fix=height_m]'), 2500);
        await click(step.locator('[data-check-fix=height_m]').getByText('165 cm deb tuzatish'));
        await type(step.locator('[data-field=weight] input'), '92');
        await caption('<b>ИМТ считается сразу</b>: 92 / 1,65² = 33,8.', 500);
        await hl(step.locator('[data-field=bmi]'), 2500);
        await type(step.locator('[data-field=waist] input'), '96');
        await wait(800);
      },
      triage: async step => {
        await caption('Опасные признаки (триаж): при «да» — <b>экстренный путь</b> и подсказка вызвать 103.', 3000);
        await answerMissing(step);
      },
      risk: async step => {
        await caption('Факторы риска: стаж и сигареты в день → <b>пачка-лет считает сервер</b>, клиент показывает то же самое.', 500);
        await click(step.locator('[data-field=smoke] .seg label').filter({ hasText: 'Hozir chekadi' }));
        await type(step.locator('[data-field=cpd] input'), '20');
        await type(step.locator('[data-field=yrs] input'), '12');
        await click(step.locator('[data-field=fdm] .seg label').filter({ hasText: 'Ha' }));
        await step.locator('[data-field=pack_years] input').evaluate(e => e.value).catch(() => {});
        await wait(1200);
        await hl(step.locator('[data-field=pack_years]'), 2500);
      },
      screening: async step => {
        await caption('Скрининг-анкеты подобраны <b>по полу и возрасту</b> (женщина, 58 лет). Рост, вес, талия в FINDRISC — уже из антропометрии.', 500);
        const fr = step.locator('[data-form-box="scr.findrisc"]');
        await hl(fr.locator('[data-field=height]'), 3000);
        await caption('Зависимые вопросы: ответ «да» — уточняющие вопросы появляются сразу.', 500);
        const angina = step.locator('[data-form-box="scr.angina"]');
        await click(angina.locator('[data-field=a1] .seg label').filter({ hasText: 'Ha' }));
        await angina.locator('[data-field=a2]').waitFor();
        await hl(angina.locator('[data-field=a2]'), 2000);
        await click(angina.locator('[data-field=a1] .seg label').filter({ hasText: 'Yoʻq' }));
        await click(angina.locator('[data-field=a4] .seg label').filter({ hasText: 'Yoʻq' }));
      },
      advice: async step => {
        await step.locator('[data-advice]').first().waitFor();
        await caption('<b>Прогноз по валидированным шкалам.</b> FINDRISC — с диапазоном, если ответов не хватает; SCORE2 честно пишет, чего нет (липиды).', 500);
        await hl(step.locator('[data-score=findrisc]'), 3000);
        await hl(step.locator('[data-score=score2]'), 3000);
        await caption('Предварительная группа риска — <b>с причиной</b> (ИМТ ≥ 25).', 500);
        await hl(step.locator('#risk-preview'), 3000);
        await click(step.locator('#primary'));
      },
      education: async step => {
        await step.locator('.suggest').first().waitFor();
        await caption('Темы обучения пациента предложены <b>по правилам и с причиной</b>; сами не отмечаются — медсестра решает.', 500);
        await hl(step.locator('.suggest').first(), 2500);
        await click(step.locator('#edu-all'));
        await click(step.locator('#primary'));
        await page.locator('#steps .step[data-key=education][data-state=done]').waitFor();
      },
    });
    await caption('Все шаги готовы — главная кнопка: <b>«Отправить к врачу»</b>.', 2500);
    await click(page.locator('#primary'));
    await page.locator('.toast').filter({ hasText: 'shifokorga yuborildi' }).waitFor();
    await wait(1500);

    /* ───── 3. Shifokor ───── */
    console.log('3. Shifokor');
    await roleLogin(/Oilaviy shifokor/);
    await page.locator('#workplace-title').filter({ hasText: 'Oilaviy shifokor' }).waitFor();
    await page.locator(`#waiting [data-patient="${PATIENT}"]`).waitFor();
    await caption('<b>Врач.</b> Пациентка в очереди с отметкой «острое».', 2500);
    await click(page.locator(`#waiting [data-patient="${PATIENT}"] button`).last(), 1500);
    await page.locator('#win [data-form="form.doctor.complaints"]').waitFor();
    await caption('Карта открывается сразу. Сверху — <b>«Обратите внимание»</b>: АД 162/98 от медсестры и прогноз по диабету.', 500);
    await hl(page.locator('#attention'), 3500);
    await caption('Тип приёма система только <b>предлагает</b> («Taklif: Birlamchi») — решает врач.', 500);
    await hl(page.locator('[data-kind-choice]'), 2500);
    await click(page.locator('[data-kind-choice] label', { hasText: 'Birlamchi' }));
    await caption('Жалобы: открыты только системы, о которых сказала медсестра. Врач отмечает, что есть…', 500);
    await click(page.locator('#win [data-section=sec_gen] [data-field=weak] label').filter({ hasText: 'Ha' }), 1200);
    const rest = page.locator('#win [data-section=sec_gen] [data-rest-normal]');
    await caption('…а остальное закрывает <b>одной кнопкой «Остальные N — нет»</b>. Отмеченное не меняется.', 500);
    await hl(rest, 2500);
    await click(rest, 1200);
    const restResp = page.locator('#win [data-section=sec_resp] [data-rest-normal]');
    if (await restResp.count()) {
      await click(page.locator('#win [data-section=sec_resp] [data-field]').first().locator('label').filter({ hasText: 'Ha' }), 800).catch(() => {});
      if (await restResp.count()) await click(restResp, 800);
    }
    await page.locator('#autosave').getByText('Qoralama saqlandi').waitFor();

    await passSteps({
      dx: async step => {
        await caption('<b>Диагноз.</b> Поиск по МКБ. Код, не подходящий по полу (N40 у женщины), <b>добавить нельзя</b> — причина написана.', 500);
        await type(step.locator('#dx-search'), 'N40');
        await step.locator('#dx-found [data-dx=N40]').getByText('Faqat erkaklar uchun').waitFor();
        await hl(step.locator('#dx-found [data-dx=N40]'), 3500);
        await caption('Не подходящий по возрасту (перинатальный P07.3 у взрослой) — не запрещён, но <b>помечен и будет спрошен перед подписью</b>.', 500);
        await type(step.locator('#dx-search'), 'P07.3');
        await step.locator('#dx-found [data-dx="P07.3"] [data-dx-age]').waitFor();
        await hl(step.locator('#dx-found [data-dx="P07.3"]'), 3500);
        await caption('Поиск понимает реестр DMED: <b>код без точки, кириллицу</b>; рубрика без уточнения — подсказка выбрать точный код.', 500);
        await type(step.locator('#dx-search'), 'ўткир аппендицит');
        await step.locator('#dx-found [data-dx=K35]').waitFor();
        await hl(step.locator('#dx-found'), 3500);
        await caption('Острая респираторная инфекция — J06.9.', 500);
        await type(step.locator('#dx-search'), 'j069');
        await click(step.locator('#dx-found [data-dx="J06.9"]').getByRole('button', { name: 'Qoʻshish' }), 1000);
        await step.locator('#dx-chosen [data-dx="J06.9"]').waitFor();
        await caption('И гипертония, выявленная на приёме — I10.', 500);
        await type(step.locator('#dx-search'), 'I10');
        await click(step.locator('#dx-found [data-dx=I10]').getByRole('button', { name: 'Qoʻshish' }), 1000);
        const chosen = step.locator('#dx-chosen [data-dx=I10]');
        await chosen.waitFor();
        await caption('<b>Клинический диагноз из реестра DMED</b>: основа → признаки; несовместимые признаки исчезают сами.', 500);
        await click(chosen.getByRole('button', { name: 'Klinik tashxisni aniqlashtirish' }));
        const cl = chosen.locator('[data-dx-clinical=I10]');
        await click(cl.locator('[data-cl-bases]').getByRole('button', { name: 'Gipertoniya kasalligi', exact: true }));
        await cl.locator('[data-cl-axis]').first().waitFor();
        const save = cl.locator('#cl-save-I10');
        for (let i = 0; i < 12 && (await save.getAttribute('aria-disabled')) === 'true'; i++) await click(cl.locator('[data-cl-axis] button[aria-pressed=false]'), 500);
        await hl(cl.locator('[data-cl-preview]'), 3000);
        await click(save, 1000);
        await chosen.locator('[data-dx-route=formulation]').waitFor();
        await chosen.locator('[data-dx-route=formulation]').evaluate(el => { el.open = true; });
        await caption('Подсказка маршрутизации пациента по формулировке (помечено: проект, Минздравом не утверждено).', 500);
        await hl(chosen.locator('[data-dx-route]'), 3500);
        // Shifokor bemorni AG boʻyicha dispanser hisobiga oladi — imzo oldidan «keyingi nazorat» shu rejadan.
        await page.evaluate(async name => {
          const found = await (await fetch(`/api/patients?q=${encodeURIComponent(name)}`)).json();
          await fetch(`/api/care/patient/${found.items[0].id}/dispensary`, { method: 'POST', headers: { 'content-type': 'application/json', 'x-requested-with': 'dmd' }, body: JSON.stringify({ nosology: 'fd1', basis: 'AG 2 daraja, shifokor qarori' }) });
        }, PATIENT);
        await click(step.locator('#primary'));
      },
      plan: async step => {
        await step.locator('.suggest').first().waitFor();
        await caption('<b>План обследования</b>: каждое предложение — с причиной (скрининг по возрасту, диагноз, правило). Сами не отмечаются.', 500);
        await hl(step.locator('.suggest').first(), 3000);
        await click(step.locator('#plan-accept'), 1000);
        await caption('Чего нет в предложениях — из справочника; причина записывается как «решение врача».', 500);
        await type(step.locator('#plan-search'), 'kreatinin');
        await click(step.locator('#plan-found [data-order=creat]').getByRole('button', { name: 'Qoʻshish' }), 1500);
        await click(step.locator('#primary'));
      },
      rx: async step => {
        const offer = step.locator('[data-rx-offer=enal]');
        await offer.waitFor();
        await caption('<b>Обоснование назначения.</b> АД 162/98, гипертония, лечения нет → протокол: начать с двух препаратов. Причина — со значениями пациента.', 500);
        await hl(offer, 4500);
        await caption('Ссылка ведёт на <b>конкретную страницу протокола</b> (с. 45) — врач проверяет источник одним нажатием.', 500);
        await hl(offer.locator('[data-ref=ag_pr]'), 3000);
        await click(offer.getByRole('button', { name: 'Retseptga qoʻshish' }), 1000);
        const drug = step.locator('section[data-rx=enal]');
        await drug.waitFor();
        await caption('Доза и кратность — кнопками; <b>рецепт на латыни</b> и подпись для пациента собираются сами.', 500);
        await click(drug.locator('[data-rx-part=dose] label').filter({ hasText: '10 mg' }));
        await click(drug.locator('[data-rx-part=days] label').filter({ hasText: '30 kun' }));
        await hl(drug.locator('[data-rx-line]'), 3500);
        const search = step.locator('#rx-search');
        await caption('Поиск по <b>торговому названию из госреестра</b> (латиницей или кириллицей) → МНН.', 500);
        await type(search, 'Diroton');
        await step.locator('#rx-found [data-rx=lisin]').waitFor();
        await hl(step.locator('#rx-found'), 3000);
        await caption('Препарат есть в реестре, но не в справочнике (мельдоний) — <b>в рецепт не добавить</b>.', 500);
        await type(search, 'мельдон');
        await step.locator('#rx-found [data-rx-unlisted=C01EB22]').waitFor();
        await hl(step.locator('#rx-found [data-rx-unlisted=C01EB22]'), 3500);
        await caption('<b>Опасное сочетание:</b> к эналаприлу (иАПФ) добавляем лозартан (сартан)…', 500);
        await type(search, 'Losartan');
        await click(step.locator('#rx-found [data-rx=losar]').getByRole('button', { name: 'Retseptga qoʻshish' }), 1000);
        const losar = step.locator('section[data-rx=losar][data-rx-blocked]');
        await losar.waitFor();
        await hl(losar, 3500);
        await caption('…дальше пройти нельзя: карточка подсвечена, <b>причина написана</b>. Убираем лозартан.', 500);
        await click(step.locator('#primary'), 1200);
        await hl(step.locator('section[data-rx=losar]'), 3000);
        await click(losar.getByRole('button', { name: 'Olib tashlash' }), 1000);
        await caption('Добавим антибиотик амоксициллин — при ОРВИ (J06.9) <b>без осложнения</b>. Не запрещено — но будет спрошено перед подписью.', 500);
        await type(search, 'Amoksitsillin');
        const amox = step.locator('#rx-found [data-rx=amox]');
        if (!(await amox.count())) await type(search, 'Amoxicillin');
        await click(step.locator('#rx-found [data-rx=amox]').getByRole('button', { name: 'Retseptga qoʻshish' }), 1200);
        await step.locator('section[data-rx=amox]').waitFor();
        await answerMissing(step.locator('section[data-rx=amox]')).catch(() => {});
        await type(search, '');
        await caption('Назначена <b>только половина комбинации</b> (без амлодипина) — система требует указать причину.', 500);
        await step.locator('[data-rx-half=enal]').waitFor();
        await click(step.locator('#primary'), 1200);
        await hl(step.locator('[data-rx-half=enal]'), 3000);
        await click(step.locator('[data-rx-half=enal] [data-skip=step]'), 1200);
        await caption('Причина «поэтапно» записана в карту.', 2000);
        await click(step.locator('#primary'));
      },
      outcome: async step => {
        await step.locator('[data-derived-note=next]').waitFor();
        await caption('<b>Дата следующего визита</b> подставлена из плана диспансерного наблюдения — и написано, откуда она.', 500);
        await hl(step.locator('[data-field=next]'), 4000);
      },
      sign: async step => {
        await caption('<b>Перед подписью.</b> Группа риска — предложена по приказу, с причиной; врач может изменить.', 500);
        await step.locator('#risk').getByText(/Taklif:/).waitFor();
        await hl(step.locator('#risk'), 3500);
        const next = step.locator('[data-next-control]');
        if (await next.count()) {
          await caption('Следующий контроль: система предлагает срок — врач <b>сразу записывает</b> пациентку на время.', 500);
          await hl(next, 2500);
          await click(next.locator('[data-next-time]'), 1500);
        }
        const review = step.locator('#review');
        await review.waitFor();
        await caption('<b>Проверка карты.</b> Система не запрещает — она <b>спрашивает</b>: антибиотик при ОРВИ без осложнения (со ссылкой на протокол).', 500);
        await hl(review, 5000);
        await caption('Пока пункты не подтверждены или не исправлены — кнопка подписи неактивна и говорит почему.', 500);
        await hl(step.locator('[data-block=sign] .btn-why'), 3000);
        const items = await review.locator('[data-review-item]').evaluateAll(els => els.map(e => e.dataset.reviewItem));
        console.log(`     kartani tekshirish: ${items.join(', ')}`);
        await caption('Врач подтверждает осознанно — <b>подтверждение попадает в запись карты</b> и в отчёт для главврача.', 500);
        for (const code of items) {
          await click(review.locator(`[data-review-item="${code}"]`).getByRole('button', { name: 'Tasdiqlayman' }), 800);
          await review.locator(`[data-review-item="${code}"][data-review-ok=true]`).waitFor();
        }
        await review.getByText('Hammasi tekshirildi').waitFor();
        await wait(1500);
        await click(step.locator('#primary'), 800);
        await step.getByText('Tasdiqlaysizmi?').waitFor();
        await click(step.locator('#primary-yes'));
        return true;
      },
    });
    await page.locator('#signed').getByText('Koʻrik imzolandi').waitFor();
    await caption('<b>Осмотр подписан.</b> Памятка для пациента: лекарства, дата контроля, когда звонить 103.', 500);
    await hl(page.locator('#signed [data-memo]'), 4500);
    await caption('Готовый текст записи в стиле врача — <b>для переноса в DMED</b> одной кнопкой.', 500);
    await hl(page.locator('#transfer'), 4500);
    await caption('Печатная форма амбулаторной карты.', 500);
    await click(page.locator('#prints').getByRole('button', { name: /Ambulatoriya kartasi/ }), 800);
    await page.locator('[data-sheet="doc.visit_record"] .print-sheet').getByText(/Imzolagan:/).waitFor();
    await page.locator('.print-sheet').first().scrollIntoViewIfNeeded();
    await wait(2500);
    await page.mouse.wheel(0, 700); await wait(2500);
    await page.mouse.wheel(0, 900); await wait(3000);
    await caption('', 0);
    await card(`<div class="k">Что ещё есть в системе</div><h1>Кроме карты приёма</h1>
      <ul><li>Карта наблюдения пациента: диспансерный учёт, беременность, прививки и календарь</li>
      <li>Направления в лабораторию и на ФД, приём образцов, результаты в карте врача</li>
      <li>Аптека: отпуск по рецепту; кабинет пациента и памятки в Telegram</li>
      <li>«Мой участок»: панель врача и патронажной медсестры, обзвон голосовым ассистентом</li>
      <li>Конструктор форм и правил, отчёты (в т.ч. по проверке карт)</li></ul>`, 9000);
    const video = page.video();
    await context.close();
    console.log('VIDEO', await video.path());
  } finally {
    await browser.close();
    server.kill('SIGTERM');
  }
}
main().then(() => console.log('demo-video: OK')).catch(e => { console.error(e); process.exit(1); });
