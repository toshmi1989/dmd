/* 5. Bemor kabineti (telefon). TZ, B.3, 43-qator: bemor natijani faqat shifokor ko‘rib chiqqandan keyin ko‘radi.
   B.4, 51-qator: xabarda qavat, xona, shifokor, vaqt va tayyorgarlik bo‘ladi. */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const S = { tab: 'home', booked: null, slot: null, open: null };
  const TABS = [['home', 'home'], ['book', 'calendar'], ['results', 'flask'], ['msgs', 'message']];
  const SLOTS = ['09:00', '09:20', '10:40', '14:00'];

  const kv = rows => `<dl class="kv">${rows.map(r => `<dt>${esc(r[0])}</dt><dd>${r[1]}</dd>`).join('')}</dl>`;
  function home() {
    return `<h1>${t('pt.hello')}</h1>
      <div class="card stack"><div class="row row--between"><h2>${t('pt.today')}</h2>${UI.tag('accent', t('pt.now'))}</div>
        ${kv([[t('pt.when'), esc(t('pt.whenValue'))], [t('pt.where'), esc(t('pt.whereValue'))], [t('pt.who'), esc(t('pt.whoValue'))]])}
        <ol class="todo">${[['pt.step.reg', true], ['pt.step.nurse', true], ['pt.step.doctor', false, true], ['pt.step.lab', false]].map(s =>
          `<li><a data-done="${s[1]}">${icon(s[1] ? 'check' : s[2] ? 'right' : 'clock', 'icon--sm')}<span class="${s[2] ? 'strong' : ''}">${t(s[0])}</span></a></li>`).join('')}</ol></div>
      ${UI.note('info', t('pt.prep.title'), UI.typo(DATA.prepUsabd))}
      ${S.booked ? UI.note('ok', t('pt.booked', { time: S.booked }), t('pt.whoValue')) : ''}
      ${UI.btn({ level: 'primary', id: 'primary', label: t('pt.book'), act: 'tab', arg: 'book', block: true })}`;
  }
  function book() {
    return `<h1>${t('pt.book')}</h1><p class="muted">${t('pt.book.lead')}</p>
      <div class="stack stack--tight"><p class="strong">${t('pt.book.day')}</p>${UI.seg('pt-slot', SLOTS.map(s => ({ v: s, l: s })), S.slot, t('pt.book.day'))}</div>
      <div id="book-action">${bookAction()}</div>`;
  }
  const bookAction = () => UI.btn({ level: 'primary', id: 'primary', label: S.slot ? t('pt.book.confirmAt', { time: S.slot }) : t('pt.book.confirm'), act: 'book', block: true, why: S.slot ? [] : [{ text: t('pt.book.why') }], whyLead: t('common.because') });
  function results() {
    const reviewed = APP.state.signed;
    return `<h1>${t('pt.results')}</h1>
      <div class="card card--list">
        <button type="button" class="list-row" data-act="open-result"><span class="grow stack stack--tight"><span class="strong">${t('pt.res.cbc')}</span><span class="small muted">${t('pt.res.cbcDate')}</span></span>${UI.status('ok', t('pt.res.reviewed'))}${icon('right', 'icon--sm')}</button>
        <div class="list-row" aria-disabled="true"><span class="grow stack stack--tight"><span class="strong">${t('pt.res.ecg')}</span><span class="small muted">${icon('lock', 'icon--sm')} ${t('pt.res.lockedWhy')}</span></span>${UI.status('warn', t('pt.res.waiting'))}</div>
      </div><div id="result">${S.open ? resultBody() : ''}</div>`;
  }
  const resultBody = () => `<div class="card card--result stack enter"><p class="label-caps">${t('pt.res.cbc')}</p><p class="result__value">${t('pt.res.value')}</p><p class="muted">${t('pt.res.note')}</p>${UI.btn({ level: 'secondary', label: t('pt.res.sheet'), act: 'not-in-maket', icon: 'doc' })}</div>`;
  function msgs() {
    return `<h1>${t('pt.msgs')}</h1>${S.booked
      ? `<div class="card stack stack--tight enter"><p class="strong">${t('pt.msg.booked', { time: S.booked })}</p><p class="muted">${t('pt.whereValue')} · ${t('pt.whoValue')}</p></div>` : ''}
      <div class="card stack stack--tight"><p class="strong">${t('pt.msg.doctor')}</p><p class="muted">${t('pt.whereValue')}</p></div>
      ${UI.empty('message', t('pt.msgs.emptyTitle'), t('pt.msgs.emptyText'))}`;
  }
  const VIEW = { home, book, results, msgs };
  function paint() {
    $('#pt-body').innerHTML = `<div class="stack stack--loose screen-enter">${VIEW[S.tab]()}</div>`;
    UI.$$('.phone__tabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.arg === S.tab)));
  }

  APP.register('bemor', {
    role: 'patient',
    render(root) {
      root.innerHTML = `<div class="phone-stage"><div class="phone"><main class="phone__body" id="pt-body"></main>
        <nav class="phone__tabs" role="tablist" aria-label="${t('nav.label')}">${TABS.map(x => `<button type="button" role="tab" data-act="tab" data-arg="${x[0]}">${icon(x[1])}<span>${t('pt.tab.' + x[0])}</span></button>`).join('')}</nav></div></div>`;
      paint();
    },
    onChange(el) { if (el.name === 'pt-slot') { S.slot = el.value; $('#book-action').innerHTML = bookAction(); } },
    on: {
      tab(el, arg) { S.tab = arg; S.open = null; paint(); },
      book() {
        const time = S.slot; S.booked = time; S.slot = null; S.tab = 'home'; paint();
        UI.toast(t('pt.bookedToast', { time }), () => { S.booked = null; paint(); });
      },
      // Yuklanish — skelet; natija shundan keyin joyida ochiladi.
      'open-result'() { const box = $('#result'); box.innerHTML = UI.skeleton(2); setTimeout(() => { S.open = true; if ($('#result')) $('#result').innerHTML = resultBody(); }, UI.dur('--dur-screen')); }
    }
  });
})();
