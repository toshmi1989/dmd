/* 4. Tashxis va reja (TZ, B.2, 25–35-qatorlar): tashxis qidiruvi va tavsiyalar; jinsga mos kelmaydigan tashxis kulrang, izoh bilan;
   tekshiruvlar guruhlar bo‘yicha, tavsiya etilgani sababi bilan; mutaxassisga yo‘llanma vaqt bilan; oxirida «Tasdiqlaysizmi?» va imzo. */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const P = DATA.queue[0], N = DATA.nurseData;
  let S, stepper;

  const dxOk = x => !x.sex || x.sex === P.sex;
  function dxList() {
    const q = S.q.trim().toLowerCase();
    const list = DATA.dx.filter(x => !S.dx.includes(x.code) && (!q ? true : (x.code + ' ' + x.name).toLowerCase().includes(q)));
    if (!list.length) return `<p class="list-row muted">${t('dx.notFound')}</p>`;
    return list.map(x => dxOk(x)
      ? `<button type="button" class="list-row" data-act="dx-add" data-arg="${x.code}"><span class="dx-code">${x.code}</span><span class="grow">${d(x.name)}</span>${x.hint ? UI.tag('accent', t('dx.hint', N), 'bulb') : ''}${icon('plus', 'icon--sm')}</button>`
      : `<div class="list-row muted" aria-disabled="true"><span class="dx-code">${x.code}</span><span class="grow">${d(x.name)}</span><span class="small">${icon('info', 'icon--sm')} ${t('dx.sexOnly.m')}</span></div>`).join('');
  }
  const dxChosen = () => (S.dx.length ? S.dx.map(c => { const x = DATA.dx.find(y => y.code === c); return `<div class="list-row" data-key="dx-${c}"><span class="dx-code">${c}</span><span class="grow">${d(x.name)}</span><button class="btn btn--text" type="button" data-act="dx-remove" data-arg="${c}" aria-label="${t('common.remove')}: ${c}">${icon('close', 'icon--sm')}${t('common.remove')}</button></div>`; }).join('') : `<p class="list-row muted">${t('dx.none')}</p>`);
  const suggested = () => DATA.orders.filter(o => o.why);
  const orderName = k => UI.typo(DATA.orders.find(o => o.k === k).name);
  function ordersHtml() {
    return ['lab', 'fd'].map(g => `<div class="stack stack--tight"><p class="label-caps">${t('order.group.' + g)}</p>` + DATA.orders.filter(o => o.group === g).map(o =>
      `<div class="suggest"><label class="check"><input type="checkbox" data-order="${o.k}" id="ord-${o.k}" ${S.orders.includes(o.k) ? 'checked' : ''}><span class="sr">${d(o.name)}</span></label>
        <label for="ord-${o.k}">${d(o.name)}</label>${o.why ? UI.tag('accent', t('order.why.' + o.why, Object.assign({ age: P.age }, N)), 'bulb') : '<span></span>'}</div>`).join('') + '</div>').join('');
  }
  const revisits = ['r1w', 'r2w', 'r1m'];

  function steps() {
    return [
      { key: 'dx', title: t('dx.s1'), action: t('dx.s1.action'),
        body: () => `<label class="field" for="dx-q"><span class="field__label">${t('dx.search')}</span><input class="input" id="dx-q" type="search" autocomplete="off" value="${esc(S.q)}" placeholder="${t('dx.search.ph')}"></label>
          <div class="card card--list" id="dx-list">${dxList()}</div>
          <div class="stack stack--tight"><p class="label-caps">${t('dx.chosen')}</p><div class="card card--list" id="dx-chosen">${dxChosen()}</div></div>`,
        missing: () => (S.dx.length ? [] : [{ text: t('dx.s1'), goto: 'dx-q' }]),
        summary: () => S.dx.map(c => c + ' ' + UI.typo(DATA.dx.find(y => y.code === c).name)).join('; ') },
      { key: 'orders', title: t('dx.s2'), action: t('dx.s2.action'),
        body: () => `<div class="row row--between"><p class="muted">${t('order.lead')}</p><button class="btn btn--text" type="button" data-act="accept-suggested">${icon('bulb', 'icon--sm')}${t('order.accept')}</button></div><div class="stack" id="orders">${ordersHtml()}</div>`,
        summary: () => (S.orders.length ? t('order.summary', { n: S.orders.length, list: S.orders.map(orderName).join(', ') }) : t('order.none')) },
      { key: 'ref', title: t('dx.s3'), action: t('dx.s3.action'),
        body: () => `<div class="qa"><span class="strong">${t('ref.q')}</span>${UI.seg('ref', [{ v: 'no', l: t('ref.no') }, { v: 'card', l: t('ref.card') }], S.ref, t('ref.q'))}</div>
          <div id="ref-more">${refMore()}</div>`,
        missing: () => (!S.ref ? [{ text: t('ref.q'), goto: 'ref-0' }] : S.ref === 'card' && !S.slot ? [{ text: t('ref.slot'), goto: 'slot-0' }] : S.ref === 'no' && !S.revisit ? [{ text: t('ref.revisit'), goto: 'revisit-0' }] : []),
        summary: () => (S.ref === 'card' ? (() => { const s = DATA.slots.find(x => x.id === S.slot); return UI.typo(s.doctor + ', ' + s.room + ', ' + s.time); })() : t('ref.revisit') + ': ' + t('ref.' + S.revisit)) },
      { key: 'confirm', title: t('dx.s4'), action: null,
        body: () => `<div class="confirm">
            <div class="card stack stack--tight"><p class="label-caps">${t('confirm.findings')}</p><p>${UI.status('warn', t('doc.att.bp', N))}</p><p>${UI.status('warn', t('doc.att.bmi', N))}</p><p class="muted">${d(DATA.complaint)}</p></div>
            <div class="card stack stack--tight"><p class="label-caps">${t('confirm.dx')}</p>${S.dx.map(c => `<p><span class="dx-code">${c}</span> ${d(DATA.dx.find(y => y.code === c).name)}</p>`).join('')}
              <p>${t('patient.risk')}: ${UI.tag('', t('patient.riskValue', { n: P.risk }))}</p></div></div>
          <div class="stack" id="sign">${signHtml()}</div>`,
        summary: () => t('confirm.signedAt', { time: S.signed || '' }) }
    ];
  }
  // Mutaxassisga yo‘llanma bo‘lsa — takroriy ko‘rik uning tayinlashiga ko‘ra (TZ, B.2, 33-qator).
  function refMore() {
    if (S.ref === 'card') return `<div class="stack enter"><div class="qa"><span class="strong">${t('ref.slot')}</span></div>${UI.seg('slot', DATA.slots.map(s => ({ v: s.id, l: UI.typo(s.time + ' · ' + s.doctor.split(' — ')[1] + ' · ' + s.room) })), S.slot, t('ref.slot'))}
      ${UI.note('info', t('ref.bySpecialist'), '')}</div>`;
    if (S.ref === 'no') return `<div class="qa enter"><span class="strong">${t('ref.revisit')}</span>${UI.seg('revisit', revisits.map(r => ({ v: r, l: t('ref.' + r) })), S.revisit, t('ref.revisit'))}</div>`;
    return '';
  }
  function signHtml() {
    if (S.signed) return UI.note('ok', t('confirm.signedAt', { time: S.signed }), t('confirm.signedText')) +
      `<div class="row">${UI.btn({ level: 'secondary', label: t('nurse.backToQueue'), act: 'to-queue' })}${UI.btn({ level: 'text', label: t('confirm.seePatient'), act: 'to-patient', icon: 'right' })}</div>`;
    if (S.asking) return UI.note('warn', t('confirm.ask'), t('confirm.askText')) +
      `<div class="row">${UI.btn({ level: 'primary', id: 'primary', label: t('confirm.yes'), act: 'sign-yes', icon: 'check' })}${UI.btn({ level: 'text', label: t('common.back'), act: 'sign-no' })}</div>`;
    return `<div class="row">${UI.btn({ level: 'primary', id: 'primary', label: t('confirm.sign'), act: 'sign' })}</div>`;
  }
  function side() {
    $('#side').innerHTML = `<div class="card stack"><h3>${t('common.todo')}</h3>${UI.todo(stepper.steps, S)}</div>
      <p class="small muted" id="autosave">${S.saved ? UI.tick(t('common.draftSaved', { time: S.saved })) : t('common.draftHint')}</p>`;
  }
  function autosave() { S.saved = UI.now(); const el = $('#autosave'); if (el) el.innerHTML = UI.tick(t('common.draftSaved', { time: S.saved })); }

  APP.register('tashxis', {
    role: 'doctor', navAs: 'shifokor', wide: true,
    render(root) {
      if (!APP.state.dx) APP.state.dx = { q: '', dx: [], orders: [], done: {} };
      S = APP.state.dx;
      root.innerHTML = `${UI.patientHead(P, t('stage.doctor'))}<h1>${t('screen.tashxis')}</h1>
        <div class="cols"><div class="stack" id="steps"></div><aside class="stack" id="side" aria-label="${t('common.todo')}"></aside></div>`;
      stepper = UI.Stepper($('#steps'), steps(), S, { onChange: () => $('#side') && side() });
      stepper.render();
    },
    onInput(el) { if (el.id === 'dx-q') { S.q = el.value; $('#dx-list').innerHTML = dxList(); } },
    onChange(el) {
      if (el.dataset.order) { const k = el.dataset.order; S.orders = el.checked ? S.orders.concat(k) : S.orders.filter(x => x !== k); }
      else if (el.name === 'ref') { S.ref = el.value; S.slot = null; $('#ref-more').innerHTML = refMore(); }
      else if (el.name === 'slot') S.slot = el.value;
      else if (el.name === 'revisit') S.revisit = el.value;
      else return;
      stepper.refreshAction(); autosave();
    },
    on: {
      'step-done'(el, key) { stepper.complete(key); },
      'step-toggle'(el, key) { if (S.signed) return UI.toast(t('confirm.locked')); stepper.toggle(key); },
      goto(el, arg) {
        if (S.signed) return UI.toast(t('confirm.locked'));
        const st = stepper.steps.find(x => x.key === arg);
        if (st) { if (S.done[arg] || S.open === arg) stepper.open(arg); else stepper.toggle(arg); return; }
        const f = document.getElementById(arg); if (f) f.focus();
      },
      'dx-add'(el, code) { S.dx.push(code); S.q = ''; $('#dx-q').value = ''; UI.flip($('#dx-chosen'), () => { $('#dx-chosen').innerHTML = dxChosen(); }); $('#dx-list').innerHTML = dxList(); stepper.refreshAction(); autosave(); $('#primary').focus(); },
      'dx-remove'(el, code) { S.dx = S.dx.filter(c => c !== code); UI.flip($('#dx-chosen'), () => { $('#dx-chosen').innerHTML = dxChosen(); }); $('#dx-list').innerHTML = dxList(); stepper.refreshAction(); $('#dx-q').focus(); },
      'accept-suggested'() { suggested().forEach(o => { if (!S.orders.includes(o.k)) S.orders.push(o.k); }); $('#orders').innerHTML = ordersHtml(); suggested().forEach(o => UI.flash(document.querySelector(`label[for="ord-${o.k}"]`))); autosave(); $('#primary').focus(); },
      sign() { S.asking = true; $('#sign').innerHTML = signHtml(); $('#primary').focus(); },
      'sign-no'() { S.asking = false; $('#sign').innerHTML = signHtml(); $('#primary').focus(); },
      'sign-yes'() { S.asking = false; S.signed = UI.now(); S.done.confirm = true; S.open = 'confirm'; $('#sign').innerHTML = signHtml(); side(); APP.state.signed = true; },
      'to-queue'() { APP.go('navbat'); },
      'to-patient'() { APP.go('bemor'); }
    }
  });
})();
