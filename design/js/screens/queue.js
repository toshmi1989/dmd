/* 1. Navbat — rol ish joyining birinchi sahifasi: kim kutmoqda, qancha, nima shoshilinch (TZ 8.1). */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const S = { waiting: DATA.queue.slice(), inRoom: null, urgentShown: false };

  const avg = () => (S.waiting.length ? Math.round(S.waiting.reduce((a, p) => a + p.wait, 0) / S.waiting.length) : 0);
  const short = p => UI.typo(p.name.split(' ').slice(0, 2).join(' '));

  function row(p, i) {
    return `<li class="q-row ${p.urgent ? 'q-row--urgent' : ''}" data-key="${p.id}">
      <span class="q-row__pos" aria-hidden="true">${i + 1}</span>
      <div class="stack stack--tight"><div class="row"><span class="strong">${d(p.name)}</span><span class="muted">${esc(t('patient.ageValue', { n: p.age }))}</span>${p.urgent ? UI.status('danger', t('queue.urgent')) : ''}</div>
        <span class="small muted">${t('queue.purpose')}: ${d(p.purpose)}</span></div>
      <span class="q-row__wait">${icon('clock', 'icon--sm')}${esc(t('queue.waitMin', { n: p.wait }))}</span>
      <span></span></li>`;
  }
  function lists() {
    const p = S.inRoom;
    return `<section class="stack" aria-labelledby="h-room"><h2 id="h-room">${t('queue.inRoom')}</h2>
      <div id="room">${p ? `<div class="q-row" data-key="${p.id}"><span class="q-row__pos">${icon('user')}</span>
          <div class="stack stack--tight"><span class="strong">${d(p.name)}</span><span class="small muted">${t('queue.purpose')}: ${d(p.purpose)}</span></div>
          ${UI.tag('accent', t('queue.called'))}${UI.btn({ level: 'secondary', label: t('queue.openVisit'), act: 'open-visit', icon: 'right' })}</div>`
        : UI.empty('user', t('queue.roomEmpty.title'), t('queue.roomEmpty.text'))}</div></section>
      <section class="stack" aria-labelledby="h-wait"><div class="row row--between"><h2 id="h-wait">${t('queue.waiting')}</h2>
        <button class="btn btn--text" type="button" data-act="refresh">${icon('refresh', 'icon--sm')}${t('common.refresh')}</button></div>
      <ol class="stack plain-list" id="waiting">${S.waiting.length ? S.waiting.map(row).join('') : ''}</ol>
      ${S.waiting.length ? '' : UI.empty('check', t('queue.empty.title'), t('queue.empty.text'))}</section>`;
  }
  function primary() {
    const next = S.waiting[0];
    const why = S.inRoom ? [{ text: t('queue.why.busy', { name: short(S.inRoom) }) }] : !next ? [{ text: t('queue.why.empty') }] : [];
    return UI.btn({ level: 'primary', id: 'primary', act: 'call', label: next ? t('queue.callNextName', { name: short(next) }) : t('queue.callNext'), why, whyLead: t('common.because') });
  }
  function counters() {
    UI.setCount($('#c-wait'), S.waiting.length);
    UI.setCount($('#c-urgent'), S.waiting.filter(p => p.urgent).length);
    UI.setCount($('#c-avg'), avg());
  }
  function update() {
    UI.flip($('#lists'), () => { $('#lists').innerHTML = lists(); });
    $('#primary-slot').innerHTML = primary();
    counters();
  }

  APP.register('navbat', {
    role: 'nurse',
    render(root) {
      root.innerHTML = `<div class="page__actions"><div class="stack stack--tight"><h1>${t('screen.navbat')}</h1>
          <p class="muted">${t('queue.stat.waiting')}: <b>${UI.count(S.waiting.length, 'c-wait')}</b> · ${t('queue.stat.urgent')}: <b>${UI.count(S.waiting.filter(p => p.urgent).length, 'c-urgent')}</b> · ${t('queue.stat.avg')}: <b>${UI.count(avg(), 'c-avg')}</b> ${t('common.min')}</p></div>
        <div id="primary-slot">${primary()}</div></div>
        <div class="stack stack--loose" id="lists">${lists()}</div>
        ${S.urgentShown ? '' : `<p class="small muted" id="demo">${t('maket.demo')}: <button class="btn btn--text" type="button" data-act="demo-urgent">${t('queue.demoUrgent')}</button></p>`}`;
    },
    on: {
      call() {
        const p = S.waiting.shift(); S.inRoom = p; APP.state.current = p; update();
        UI.toast(t('queue.calledToast', { name: short(p) }), () => { S.waiting.unshift(p); S.inRoom = null; update(); });
      },
      'open-visit'() { APP.state.current = S.inRoom; APP.go('hamshira'); },
      // Shoshilinch ogohlantirish — foydalanuvchi harakatisiz boshlanadigan yagona harakat (TZ 8.2v).
      'demo-urgent'() { S.urgentShown = true; S.waiting.unshift(DATA.urgent); $('#demo').remove(); update(); },
      // Yuklanish: aylanuvchi belgi emas, ekran skeleti.
      refresh() { const box = $('#waiting'), html = box.innerHTML; box.innerHTML = UI.skeleton(S.waiting.length || 2); setTimeout(() => { box.innerHTML = html; }, UI.dur('--dur-screen')); }
    }
  });
})();
