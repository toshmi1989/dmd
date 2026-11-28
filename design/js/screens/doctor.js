/* 3. Shifokor qabuli. Ko‘rik tartibi Prototipdan (TZ, B.2, 18-qator):
   xavfli belgilar → shikoyatlar → kasallik anamnezi → hayot anamnezi → epidanamnez → o‘lchovlar → skrining → obyektiv holat.
   Hamshira kiritgan ma’lumot qayta so‘ralmaydi: tayyor qadam sifatida keladi, me’yordan tashqarisi tepada alohida ko‘rsatiladi. */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const N = DATA.nurseData;
  let S, stepper;

  const kv = rows => `<dl class="kv">${rows.map(r => `<dt>${esc(r[0])}</dt><dd>${r[1]}</dd>`).join('')}</dl>`;
  const fromNurse = () => UI.tag('info', t('common.fromNurse'));
  const sysName = k => UI.typo(DATA.systems.find(s => s[0] === k)[1]);

  function steps() {
    return [
      { key: 'flags', title: t('doc.s1'), action: t('common.confirm'), auto: () => true,
        body: () => `<div class="row">${UI.status('ok', t('nurse.rf.none'))}${fromNurse()}</div>`,
        summary: () => t('nurse.rf.none') },
      { key: 'complaints', title: t('doc.s2'), action: t('doc.s2.action'),
        body: () => `<label class="field" for="compl"><span class="field__label">${t('doc.compl.label')} ${UI.tag('info', t('common.fromPatient'))}</span><textarea class="textarea" id="compl">${d(S.compl)}</textarea></label>
          <label class="field" for="compl-own"><span class="field__label">${t('doc.compl.own')}</span><input class="input" id="compl-own" value="${esc(S.own)}"><span class="field__hint">${t('common.optional')}</span></label>`,
        missing: () => (S.compl.trim() ? [] : [{ text: t('doc.compl.label'), goto: 'compl' }]),
        summary: () => UI.typo(S.compl) },
      { key: 'morbi', title: t('doc.s3'), action: t('doc.s3.action'),
        body: () => `<label class="field" for="morbi"><span class="field__label">${t('doc.morbi.label')}</span><textarea class="textarea" id="morbi" placeholder="${t('doc.morbi.ph')}">${d(S.morbi)}</textarea></label>`,
        missing: () => (S.morbi.trim() ? [] : [{ text: t('doc.morbi.label'), goto: 'morbi' }]),
        summary: () => UI.typo(S.morbi) },
      { key: 'vitae', title: t('doc.s4'), action: t('common.confirm'), auto: () => true,
        body: () => UI.note('info', t('nurse.risk.carried', { date: N.riskDate }), t('doc.vitae.text')),
        summary: () => t('nurse.risk.summary', { date: N.riskDate }) },
      { key: 'epid', title: t('doc.s5'), action: t('common.confirm'), auto: () => true,
        body: () => kv([[t('doc.epid.contact'), esc(t('common.no')) + ' ' + fromNurse()]]),
        summary: () => t('doc.epid.summary') },
      { key: 'measure', title: t('doc.s6'), action: t('common.confirm'), auto: () => true, flag: () => 'warn',
        body: () => kv([
          [t('nurse.v.bpLabel'), `${N.sys}/${N.dia} ${t('unit.mmhg')} ${UI.status('warn', t('nurse.bp.high'))}`],
          [t('nurse.v.hr'), `${N.hr} ${t('unit.perMin')}`], [t('nurse.v.temp'), `${N.temp} °C`], ['SpO₂', `${N.spo2} %`],
          [t('doc.bmi'), `${N.bmi} ${t('unit.bmi')} ${UI.status('warn', t('doc.bmi.high'))}`],
          [t('nurse.anth'), esc(t('doc.anth', { h: N.height, w: N.weight, date: N.anthDate }))]]) + `<div class="row">${fromNurse()}</div>`,
        summary: () => t('doc.measure.summary', N) },
      { key: 'screening', title: t('doc.s7'), action: t('common.confirm'), auto: () => true,
        body: () => `<p class="muted">${t('doc.scr.lead', { age: DATA.queue[0].age })}</p>` + kv([[d(DATA.angina.title), esc(t('nurse.scr.saved')) + ' ' + fromNurse()], [t('bank.set.brs'), UI.status('warn', t('basis.state.waiting'))]]),
        summary: () => UI.typo(DATA.angina.title) + ' — ' + t('nurse.scr.saved') },
      { key: 'objective', title: t('doc.s8'), action: t('doc.s8.action'),
        body: () => `<div class="qa"><span class="strong">${t('nurse.state')}</span><span>${d(DATA.general.state[0])} ${fromNurse()}</span></div>` +
          DATA.systems.map(s => `<div class="stack stack--tight" data-key="sys-${s[0]}"><div class="qa"><span class="strong">${d(s[1])}</span>${UI.seg('sys-' + s[0], [{ v: 'norm', l: t('doc.obj.norm') }, { v: 'chg', l: t('doc.obj.changed'), level: 'warn' }], S.sys[s[0]], UI.typo(s[1]))}</div>
            ${S.sys[s[0]] === 'chg' ? `<label class="field enter" for="sysd-${s[0]}"><span class="field__label">${t('doc.obj.describe', { sys: sysName(s[0]) })}</span><input class="input" id="sysd-${s[0]}" value="${esc(S.sysd[s[0]] || '')}"></label>` : ''}</div>`).join(''),
        missing: () => DATA.systems.filter(s => !S.sys[s[0]]).map(s => ({ text: UI.typo(s[1]), goto: 'sys-' + s[0] + '-0' }))
          .concat(DATA.systems.filter(s => S.sys[s[0]] === 'chg' && !(S.sysd[s[0]] || '').trim()).map(s => ({ text: t('doc.obj.describe', { sys: sysName(s[0]) }), goto: 'sysd-' + s[0] }))),
        flag: () => (DATA.systems.some(s => S.sys[s[0]] === 'chg') ? 'warn' : ''),
        summary: () => { const c = DATA.systems.filter(s => S.sys[s[0]] === 'chg'); return c.length ? t('doc.obj.sumChanged', { list: c.map(s => UI.typo(s[1]) + ': ' + S.sysd[s[0]]).join('; ') }) : t('doc.obj.sumNorm'); } }
    ];
  }

  function side() {
    const all = stepper.allDone();
    $('#side').innerHTML = `<div class="card stack"><h3>${t('common.todo')}</h3>${UI.todo(stepper.steps, S)}</div>
      ${UI.btn({ level: all ? 'primary' : 'secondary', id: all ? 'primary' : 'next', act: 'to-dx', label: t('doc.toDx'), icon: 'right', block: true,
        why: all ? [] : stepper.steps.filter(st => !S.done[st.key]).map(st => ({ text: st.title, goto: st.key })) })}
      <p class="small muted" id="autosave">${S.saved ? UI.tick(t('common.draftSaved', { time: S.saved })) : t('common.draftHint')}</p>`;
  }
  function autosave() { S.saved = UI.now(); const el = $('#autosave'); if (el) el.innerHTML = UI.tick(t('common.draftSaved', { time: S.saved })); }

  /* ── Ambulator kartalar tarixi (TZ 7.1 A) ──
     Eskidan yangiga; oxirgi uchtasi to‘liq, qolganlari sana bo‘yicha guruhlangan.
     Tarix oxirigacha ko‘rilmaguncha yangi karta ochilmaydi; yangi karta tarix ustidagi oynada ochiladi va yig‘iladi. */
  const MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
  const fullCards = () => DATA.history.slice(-DATA.historyFull);
  const oldCards = () => DATA.history.slice(0, -DATA.historyFull);
  const unseen = () => fullCards().filter(c => !H.seen[c.id]).length;
  const cardHtml = c => `<article class="card stack stack--tight hist" data-key="${c.id}"><div class="row row--between"><h3>${c.date}</h3><span class="muted small">${d(c.doctor)}</span></div>
      <p class="strong">${d(c.dx)}</p><p>${d(c.text)}</p><span class="hist__end" data-seen="${c.id}"></span></article>`;
  function groupsHtml() {
    const groups = {};
    oldCards().forEach(c => { const k = c.date.slice(0, 7); (groups[k] = groups[k] || []).push(c); });
    return Object.keys(groups).sort().map(k => { const open = H.open[k], y = k.slice(0, 4), m = MONTHS[+k.slice(5) - 1];
      return `<div class="stack stack--tight" data-key="g-${k}"><button type="button" class="list-row card" data-act="hist-group" data-arg="${k}" aria-expanded="${!!open}">${icon(open ? 'down' : 'right', 'icon--sm')}<span class="grow strong">${t('hist.group', { year: y, month: m })}</span><span class="muted small">${t('hist.count', { n: groups[k].length })}</span></button>
        ${open ? groups[k].map(cardHtml).join('') : ''}</div>`; }).join('');
  }
  function dockHtml() {
    if ($('#win')) return '';      // oyna ochiq: asosiy tugma — oynaning o‘zida, ekranda bitta
    if (H.win) return `<div class="row row--between"><span>${icon('doc', 'icon--sm')} ${t('hist.minimized', { step: (stepper.steps.find(x => x.key === S.open) || { title: t('doc.toDx') }).title })}</span>${UI.btn({ level: 'primary', id: 'primary', act: 'win-restore', label: t('hist.restore') })}</div>`;
    const n = unseen();
    return UI.btn({ level: 'primary', id: 'primary', act: 'win-open', label: t('hist.open'), icon: 'plus', why: n ? [{ text: t('hist.why', { n }) }] : [], whyLead: t('common.because') });
  }
  const paintDock = () => { const el = $('#dock'); if (el) el.innerHTML = dockHtml(); };
  function watchHistory() {
    if (H.io) H.io.disconnect();
    // Karta «ko‘rilgan» — uning oxiri ekranda yoki ekrandan yuqorida (varaqlab o‘tilgan): tez varaqlash ham hisobga olinadi.
    const marks = Array.from(document.querySelectorAll('[data-seen]'));
    H.io = new IntersectionObserver(() => {
      let ch = false;
      marks.forEach(el => { if (!H.seen[el.dataset.seen] && el.getBoundingClientRect().top < window.innerHeight) { H.seen[el.dataset.seen] = true; ch = true; } });
      if (ch && !document.getElementById('win')) paintDock();
    });
    marks.forEach(el => H.io.observe(el));
  }
  function winHtml() {
    return `<div class="win__scrim"></div><section class="win__panel stack stack--loose" role="dialog" aria-label="${t('screen.shifokor')}">
        <div class="row row--between"><h1>${t('hist.new')}</h1>${UI.btn({ level: 'secondary', act: 'win-min', label: t('hist.minimize'), icon: 'down' })}</div>
        ${UI.patientHead(DATA.queue[0], t('stage.doctor')).replace('class="phead"', 'class="phead phead--static"')}
        <div class="card card--list" aria-labelledby="h-att"><p class="label-caps list-row" id="h-att">${icon('alert', 'icon--sm')}${t('doc.attention')}</p>
          <a class="list-row" data-act="goto" data-arg="measure" role="link" tabindex="0">${UI.status('warn', t('doc.att.bp', N))}<span class="grow"></span>${icon('right', 'icon--sm')}</a>
          <a class="list-row" data-act="goto" data-arg="measure" role="link" tabindex="0">${UI.status('warn', t('doc.att.bmi', N))}<span class="grow"></span>${icon('right', 'icon--sm')}</a></div>
        <div class="cols"><div class="stack" id="steps"></div><aside class="stack" id="side" aria-label="${t('common.todo')}"></aside></div></section>`;
  }
  function openWin() {
    const w = document.createElement('div'); w.className = 'win'; w.id = 'win'; w.innerHTML = winHtml(); $('#main').appendChild(w);
    stepper = UI.Stepper($('#steps'), steps(), S, { onChange: () => $('#side') && side() });
    stepper.render();
    const f = w.querySelector('textarea, input'); if (f) f.focus();
  }
  let H;

  APP.register('shifokor', {
    role: 'doctor', wide: true,
    render(root) {
      if (!APP.state.doctor) APP.state.doctor = { compl: DATA.complaint, own: '', morbi: '', sys: {}, sysd: {}, open: 'complaints',
        done: { flags: true, vitae: true, epid: true, measure: true, screening: true } };
      S = APP.state.doctor;
      H = APP.state.hist = APP.state.hist || { seen: {}, open: {}, win: false };
      stepper = UI.Stepper(document.createElement('div'), steps(), S, {});
      root.innerHTML = `${UI.patientHead(DATA.queue[0], t('stage.doctor'))}<div class="stack stack--tight"><h1>${t('hist.title')}</h1><p class="muted">${t('hist.lead', { n: DATA.history.length, full: DATA.historyFull })}</p></div>
        <div class="stack" id="hist-old">${groupsHtml()}</div><div class="stack" id="hist-full">${fullCards().map(cardHtml).join('')}</div>
        <div class="dock" id="dock">${dockHtml()}</div>`;
      watchHistory();
    },
    onInput(el) {
      if (el.id === 'compl') S.compl = el.value; else if (el.id === 'compl-own') S.own = el.value; else if (el.id === 'morbi') S.morbi = el.value;
      else if (el.id.startsWith('sysd-')) S.sysd[el.id.slice(5)] = el.value; else return;
      stepper.refreshAction(); autosave();
    },
    onChange(el) {
      if (!(el.name || '').startsWith('sys-')) return;
      const k = el.name.slice(4); S.sys[k] = el.value;
      UI.flip($('#steps'), () => stepper.render());
      const f = el.value === 'chg' ? document.getElementById('sysd-' + k) : document.querySelector(`input[name="sys-${k}"]:checked`); if (f) f.focus();
      autosave();
    },
    on: {
      'step-done'(el, key) { stepper.complete(key); },
      'step-toggle'(el, key) { stepper.toggle(key); },
      goto(el, arg) {
        const st = stepper.steps.find(x => x.key === arg);
        if (st) { if (S.done[arg] || S.open === arg) stepper.open(arg); else stepper.toggle(arg); return; }
        const f = document.getElementById(arg); if (f) f.focus();
      },
      'to-dx'() { APP.go('tashxis'); },
      'hist-group'(el, k) { H.open[k] = !H.open[k]; UI.flip($('#main'), () => { $('#hist-old').innerHTML = groupsHtml(); }); watchHistory(); document.querySelector(`[data-act="hist-group"][data-arg="${k}"]`).focus(); },
      'win-open'() { H.win = true; openWin(); paintDock(); },
      // Yig‘ish: kiritilgan ma’lumot holatda qoladi; yig‘ilgan oyna qaysi qadamda to‘xtalganini ko‘rsatadi.
      'win-min'() { const w = $('#win'); if (w) w.remove(); paintDock(); $('#primary').focus(); },
      'win-restore'() { openWin(); paintDock(); }
    }
  });
})();
