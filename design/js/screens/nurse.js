/* 2. Hamshira qabuli — shifokorgacha ko‘rik. Kartalar tartibi Prototipdan (TZ, B.1, 3-qator):
   tashrif maqsadi → hayotiy ko‘rsatkichlar → birlamchi baholash va xavfli belgilar → glyukoza → xavf omillari → skrining → yakun va yo‘naltirish. */
(function () {
  'use strict';
  const { t, esc, icon, $, $$, d } = UI;
  let S, stepper, P;

  const yn = () => [{ v: 'no', l: t('common.no') }, { v: 'yes', l: t('common.yes'), level: 'warn' }];

  // AB chegaralari — Prototip, 99-zcare.js: ≥140/90 — yuqori; ≥130/85 — chegarada.
  function bpFlag(s, dia) {
    if (s == null || dia == null) return null;
    if (s >= 140 || dia >= 90) return { level: 'warn', text: t('nurse.bp.high') };
    if (s >= 130 || dia >= 85) return { level: 'warn', text: t('nurse.bp.border') };
    return null;
  }
  const flagHtml = f => (f ? `${icon('alert', 'icon--sm')}${esc(f.text)}` : '');
  const flagsYes = () => DATA.redFlags.filter(f => S.rf[f[0]] === 'yes');
  const rfList = () => DATA.redFlags.filter(f => !f[2] || f[2] === P.sex);

  function steps() {
    return [
      { key: 'purpose', title: t('nurse.s1'), action: t('nurse.s1.action'),
        body: () => `<label class="field" for="purpose"><span class="field__label">${t('nurse.purpose.label')} ${UI.tag('info', t('common.fromPatient'))}</span>
          <textarea class="textarea" id="purpose">${d(S.purpose)}</textarea><span class="field__hint">${t('nurse.purpose.hint')}</span></label>`,
        missing: () => (S.purpose.trim() ? [] : [{ text: t('nurse.purpose.label'), goto: 'purpose' }]),
        summary: () => UI.typo(S.purpose) },

      { key: 'vitals', title: t('nurse.s2'), action: t('nurse.s2.action'),
        body: () => `<div class="fields">
            ${UI.num({ id: 'v-sys', label: t('nurse.v.sys'), unit: t('unit.mmhg'), min: 50, max: 300, value: S.v.sys })}
            ${UI.num({ id: 'v-dia', label: t('nurse.v.dia'), unit: t('unit.mmhg'), min: 30, max: 200, value: S.v.dia, flagHtml: flagHtml(bpFlag(S.v.sys, S.v.dia)) })}
            ${UI.num({ id: 'v-hr', label: t('nurse.v.hr'), unit: t('unit.perMin'), min: 20, max: 250, value: S.v.hr })}
            ${UI.num({ id: 'v-temp', label: t('nurse.v.temp'), unit: '°C', min: 30, max: 43, dec: true, value: S.v.temp })}
            ${UI.num({ id: 'v-spo2', label: 'SpO₂', unit: '%', min: 50, max: 100, value: S.v.spo2 })}
          </div>
          <div class="stack stack--tight"><p class="label-caps">${t('nurse.anth')}</p>
            <div class="fields" id="anth">
              ${UI.num({ id: 'v-h', label: t('nurse.v.height'), unit: t('unit.cm'), min: 30, max: 250, value: S.v.height, auto: !S.remeasure, readonly: !S.remeasure })}
              ${UI.num({ id: 'v-w', label: t('nurse.v.weight'), unit: t('unit.kg'), min: 1, max: 300, value: S.v.weight, auto: !S.remeasure, readonly: !S.remeasure })}
            </div>
            ${S.remeasure ? '' : `<p class="row small muted" id="anth-note">${icon('lock', 'icon--sm')}<span>${t('nurse.anth.auto', { date: DATA.nurseData.anthDate })}</span><button class="btn btn--text" type="button" data-act="remeasure">${t('nurse.anth.again')}</button></p>`}</div>`,
        missing: () => [['sys', 'v-sys', 'nurse.v.sys'], ['dia', 'v-dia', 'nurse.v.dia'], ['hr', 'v-hr', 'nurse.v.hr'], ['temp', 'v-temp', 'nurse.v.temp'], ['spo2', 'v-spo2', 'SpO₂']]
          .filter(x => S.v[x[0]] == null).map(x => ({ text: x[2].includes('.') ? t(x[2]) : x[2], goto: x[1] })),
        flag: () => (bpFlag(S.v.sys, S.v.dia) ? 'warn' : ''),
        summary: () => t('nurse.v.summary', Object.assign({}, S.v, { temp: String(S.v.temp).replace('.', ',') })) + (bpFlag(S.v.sys, S.v.dia) ? ' — ' + bpFlag(S.v.sys, S.v.dia).text : '') },

      { key: 'triage', title: t('nurse.s3'), action: t('nurse.s3.action'),
        body: () => `<div class="qa"><span class="strong">${t('nurse.state')}</span>${UI.seg('g-state', DATA.general.state.map((l, i) => ({ v: i, l: UI.typo(l), level: i > 1 ? 'danger' : i ? 'warn' : '' })), S.g.state, t('nurse.state'))}</div>
          <div class="qa"><span class="strong">${t('nurse.cons')}</span>${UI.seg('g-cons', DATA.general.cons.map((l, i) => ({ v: i, l: UI.typo(l), level: i > 1 ? 'danger' : i ? 'warn' : '' })), S.g.cons, t('nurse.cons'))}</div>
          <div class="row row--between"><p class="label-caps">${t('nurse.rf')}</p><button class="btn btn--text" type="button" data-act="rf-all-no">${t('nurse.rf.allNo')}</button></div>
          <div id="rf-list">${rfList().map(f => `<div class="qa" id="rf-row-${f[0]}"><span>${d(f[1])}</span>${UI.seg('rf-' + f[0], [{ v: 'no', l: t('common.absent') }, { v: 'yes', l: t('common.present'), level: 'danger' }, { v: 'ne', l: t('common.notAssessed') }], S.rf[f[0]], UI.typo(f[1]))}</div>`).join('')}</div>
          <div id="rf-alert">${rfAlert()}</div>`,
        missing: () => {
          const m = [];
          if (S.g.state == null) m.push({ text: t('nurse.state'), goto: 'g-state-0' });
          if (S.g.cons == null) m.push({ text: t('nurse.cons'), goto: 'g-cons-0' });
          const left = rfList().filter(f => !S.rf[f[0]]);
          if (left.length) m.push({ text: t('nurse.rf.left', { n: left.length }), goto: 'rf-' + left[0][0] + '-0' });
          return m;
        },
        flag: () => (flagsYes().length || S.g.state > 1 || S.g.cons > 1 ? 'danger' : S.g.state > 0 || S.g.cons > 0 ? 'warn' : ''),
        onDone: () => { if (flagsYes().length) S.route = 'emergency'; },
        summary: () => (flagsYes().length ? t('nurse.rf.found', { list: flagsYes().map(f => UI.typo(f[1])).join(', ') }) : t('nurse.rf.none')) + ' · ' + UI.typo(DATA.general.state[S.g.state]) },

      { key: 'glucose', title: t('nurse.s4'), action: t('nurse.s4.action'),
        body: () => `<div class="qa"><span class="strong">${t('nurse.glu.q')}</span>${UI.seg('glu', [{ v: 'done', l: t('nurse.glu.done') }].concat(DATA.gluNo.map((l, i) => ({ v: 'no' + i, l: UI.typo(l) }))), S.glu, t('nurse.glu.q'))}</div>
          <div id="glu-val">${S.glu === 'done' ? UI.num({ id: 'v-glu', label: t('nurse.glu.value'), unit: t('unit.mmol'), min: 1, max: 40, dec: true, value: S.gluVal }) : ''}</div>`,
        missing: () => (!S.glu ? [{ text: t('nurse.glu.q'), goto: 'glu-0' }] : S.glu === 'done' && S.gluVal == null ? [{ text: t('nurse.glu.value'), goto: 'v-glu' }] : []),
        summary: () => (S.glu === 'done' ? t('nurse.glu.summary', { v: String(S.gluVal).replace('.', ',') }) : t('nurse.glu.notDone', { why: UI.typo(DATA.gluNo[+S.glu.slice(2)]) })) },

      // Xavf omillari yiliga bir marta so‘raladi: muddat o‘tmagan bo‘lsa, o‘tgan javoblar sana bilan qo‘yiladi (TZ, B.1, 8-qator).
      { key: 'risk', title: t('nurse.s5'), action: t('nurse.s5.action'), auto: () => !S.riskEdited,
        body: () => UI.note('info', t('nurse.risk.carried', { date: DATA.nurseData.riskDate }), t('nurse.risk.yearly')),
        summary: () => t('nurse.risk.summary', { date: DATA.nurseData.riskDate }) },

      { key: 'screening', title: t('nurse.s6'), action: t('nurse.s6.action'),
        body: () => `<div class="row row--between"><h3>${d(DATA.angina.title)}</h3>
            <span class="pop-wrap"><button class="btn btn--text" type="button" data-act="why-asked" aria-expanded="false">${icon('info', 'icon--sm')}${t('nurse.scr.why')}</button></span></div>
          <label class="row"><span class="check"><input type="checkbox" id="scr-refused" ${S.refused ? 'checked' : ''}></span><span>${t('nurse.scr.refused')}</span></label>
          <div id="scr-qs">${S.refused ? '' : scrQs()}</div><div id="scr-result">${scrResult()}</div>`,
        missing: () => (S.refused ? [] : scrVisible().filter(q => !S.scr[q.k]).map((q, i) => ({ text: t('nurse.scr.qn', { n: DATA.angina.qs.indexOf(q) + 1 }), goto: 'scr-' + q.k + '-0' }))),
        flag: () => (scrBad() ? 'warn' : ''),
        summary: () => (S.refused ? t('nurse.scr.refusedSum') : scrBad() ? t('nurse.scr.bad') : t('nurse.scr.saved')) },

      { key: 'final', title: t('nurse.s7'), action: null,
        body: () => `<div class="card card--list"><p class="label-caps list-row">${t('nurse.final.attention')}</p>${attention().map(a => `<a class="list-row" data-act="goto" data-arg="${a.goto}" role="link" tabindex="0">${UI.status(a.level, a.text)}<span class="grow"></span>${icon('right', 'icon--sm')}</a>`).join('') || `<p class="list-row muted">${t('nurse.final.allNormal')}</p>`}</div>
          <div class="qa"><span class="strong">${t('nurse.route')}</span>${UI.seg('route', DATA.routing.map(r => ({ v: r[0], l: UI.typo(r[1]), level: r[2] })), S.route, t('nurse.route'))}</div>
          <div id="route-note">${routeNote()}</div><div class="row" id="final-action">${finalAction()}</div>`,
        summary: () => UI.typo(DATA.routing.find(r => r[0] === S.route)[1]) }
    ];
  }
  const rfAlert = () => (flagsYes().length ? UI.note('danger', t('nurse.rf.alert', { list: flagsYes().map(f => UI.typo(f[1])).join(', ') }), t('nurse.rf.alertText')) : '');
  const routeNote = () => (S.route === 'emergency' && flagsYes().length ? UI.note('danger', t('nurse.route.auto'), '') : '');
  const scrVisible = () => DATA.angina.qs.filter(q => !q.dep || S.scr.a1 === 'yes' || S.scr.a4 === 'yes');
  // Natija qoidasi — TZ, A ilova: a1, a2 va a3 «ha» → tipik stenokardiyaga shubha; rejaga EKG va kardiolog taklif qilinadi.
  const scrBad = () => !S.refused && S.scr.a1 === 'yes' && S.scr.a2 === 'yes' && S.scr.a3 === 'yes';
  const scrQs = () => scrVisible().map(q => `<div class="qa" data-key="q-${q.k}"><span><span class="qa__n">${DATA.angina.qs.indexOf(q) + 1}.</span> ${d(q.q)}</span>${UI.seg('scr-' + q.k, yn(), S.scr[q.k], UI.typo(q.q))}</div>`).join('');
  const scrResult = () => (scrBad() ? UI.note('warn', t('nurse.scr.bad'), t('nurse.scr.badText')) : '');
  function attention() {
    const a = [], f = bpFlag(S.v.sys, S.v.dia);
    flagsYes().forEach(x => a.push({ level: 'danger', text: UI.typo(x[1]), goto: 'triage' }));
    if (f) a.push({ level: 'warn', text: t('nurse.v.bp', S.v) + ' — ' + f.text, goto: 'vitals' });
    if (scrBad()) a.push({ level: 'warn', text: t('nurse.scr.bad'), goto: 'screening' });
    return a;
  }
  const finalAction = () => (S.sent
    ? UI.tick(t('nurse.sent', { time: S.sent })) + UI.btn({ level: 'secondary', label: t('nurse.backToQueue'), act: 'to-queue' }) + UI.btn({ level: 'text', label: t('nurse.seeDoctor'), act: 'to-doctor', icon: 'right' })
    : UI.btn({ level: 'primary', id: 'primary', act: 'send', label: S.route === 'emergency' ? t('nurse.sendEmergency') : t('nurse.send') }));

  function side() {
    $('#side').innerHTML = `<div class="card stack"><h3>${t('common.todo')}</h3>${UI.todo(stepper.steps, S)}</div>
      <p class="small muted" id="autosave">${S.saved ? UI.tick(t('common.draftSaved', { time: S.saved })) : t('common.draftHint')}</p>`;
  }
  function autosave() { S.saved = UI.now(); const el = $('#autosave'); if (el) el.innerHTML = UI.tick(t('common.draftSaved', { time: S.saved })); }

  function init(p) {
    P = p;
    S = { purpose: p.purpose, v: { height: DATA.nurseData.height, weight: DATA.nurseData.weight }, g: {}, rf: {}, scr: {}, route: 'normal', done: {}, pid: p.id };
    APP.state.nurse = S;
  }

  APP.register('hamshira', {
    role: 'nurse', navAs: 'navbat', wide: true,
    render(root) {
      const p = APP.state.current || DATA.queue[0];
      if (!APP.state.nurse || APP.state.nurse.pid !== p.id) init(p); else { S = APP.state.nurse; P = p; }
      root.innerHTML = `${UI.patientHead(p, t('stage.nurse'))}<h1>${t('screen.hamshira')}</h1>
        <div class="cols"><div class="stack" id="steps"></div><aside class="stack" id="side" aria-label="${t('common.todo')}"></aside></div>`;
      stepper = UI.Stepper($('#steps'), steps(), S, { onChange: () => $('#side') && side() });
      stepper.render();
    },
    onInput(el) {
      const map = { 'v-sys': 'sys', 'v-dia': 'dia', 'v-hr': 'hr', 'v-temp': 'temp', 'v-spo2': 'spo2', 'v-h': 'height', 'v-w': 'weight' };
      if (el.id === 'purpose') S.purpose = el.value;
      else if (map[el.id]) {
        S.v[map[el.id]] = UI.val(el.id);
        const f = bpFlag(S.v.sys, S.v.dia);
        ['v-sys', 'v-dia'].forEach(id => { const i = document.getElementById(id); if (i) i.dataset.flag = f ? f.level : ''; });
        const fl = $('#v-dia-flag'); if (fl) fl.innerHTML = flagHtml(f);
      } else if (el.id === 'v-glu') S.gluVal = UI.val('v-glu');
      else return;
      stepper.refreshAction(); autosave();
    },
    onChange(el) {
      const n = el.name || '';
      if (n === 'g-state') S.g.state = +el.value;
      else if (n === 'g-cons') S.g.cons = +el.value;
      else if (n.startsWith('rf-')) { S.rf[n.slice(3)] = el.value; $('#rf-alert').innerHTML = rfAlert(); }
      else if (n === 'glu') { S.glu = el.value; $('#glu-val').innerHTML = S.glu === 'done' ? UI.num({ id: 'v-glu', label: t('nurse.glu.value'), unit: t('unit.mmol'), min: 1, max: 40, dec: true, value: S.gluVal }) : ''; if (S.glu === 'done') $('#v-glu').focus(); }
      else if (n.startsWith('scr-')) {
        S.scr[n.slice(4)] = el.value;
        if (S.scr.a1 !== 'yes' && S.scr.a4 !== 'yes') { delete S.scr.a2; delete S.scr.a3; }
        // Bog‘liq savollar joyida paydo bo‘ladi; fokus javob berilgan savolda qoladi.
        UI.flip($('#scr-qs'), () => { $('#scr-qs').innerHTML = scrQs(); });
        const again = document.querySelector(`input[name="${n}"]:checked`); if (again) again.focus();
        $('#scr-result').innerHTML = scrResult();
      } else if (el.id === 'scr-refused') { S.refused = el.checked; $('#scr-qs').innerHTML = S.refused ? '' : scrQs(); $('#scr-result').innerHTML = scrResult(); }
      else if (n === 'route') { S.route = el.value; $('#route-note').innerHTML = routeNote(); $('#final-action').innerHTML = finalAction(); }
      else return;
      stepper.refreshAction(); autosave();
    },
    on: {
      'step-done'(el, key) { if (key === 'risk') S.riskEdited = false; stepper.complete(key); },
      'step-toggle'(el, key) { stepper.toggle(key); },
      goto(el, arg) {
        const st = stepper.steps.find(x => x.key === arg);
        if (st) { if (S.done[arg] || S.open === arg) stepper.open(arg); else stepper.toggle(arg); return; }
        const f = document.getElementById(arg); if (f) f.focus();
      },
      remeasure() { S.remeasure = true; S.v.height = S.v.weight = null; UI.flip($('#steps'), () => stepper.render()); $('#v-h').focus(); },
      'rf-all-no'() { rfList().forEach(f => { S.rf[f[0]] = 'no'; }); stepper.render(); autosave(); $('#primary').focus(); },
      'why-asked'(el) {
        const open = el.getAttribute('aria-expanded') === 'true', wrap = el.parentNode, old = wrap.querySelector('.pop');
        if (old) old.remove(); el.setAttribute('aria-expanded', String(!open));
        if (!open) wrap.insertAdjacentHTML('beforeend', `<div class="pop stack stack--tight" role="note"><p class="strong">${t('basis.title')}</p><p>${t('basis.pending')}</p></div>`);
      },
      send() {
        S.sent = UI.now(); S.done.final = true; S.open = 'final'; $('#final-action').innerHTML = finalAction(); side();
        UI.toast(t('nurse.sentToast'), () => { S.sent = null; S.done.final = false; $('#final-action').innerHTML = finalAction(); side(); });
      },
      'to-queue'() { APP.go('navbat'); },
      'to-doctor'() { APP.go('shifokor'); }
    }
  });
})();
