/* Platforma maketi — qobiq: maket paneli, rol ish joyi (yon panel), yagona qidiruv, ekranlar orasida o‘tish. */
(function () {
  'use strict';
  const { t, esc, icon, $, $$ } = UI;
  const d = s => esc(UI.typo(s));
  UI.d = d;
  const SCREENS = {};
  const ORDER = ['navbat', 'hamshira', 'shifokor', 'tashxis', 'bemor', 'savollar', 'shtat', 'komponentlar'];
  const APP = (window.APP = {
    state: { current: null },               // ekranlar orasida umumiy: tanlangan bemor
    register(id, def) { SCREENS[id] = def; },
    go(id) { if (location.hash === '#' + id) show(); else location.hash = id; }
  });

  // Rol ish joylari: yon panel bo‘limlari. screen — maketda bor ekran; qolganlari maketga kirmagan.
  const ROLES = {
    nurse: { user: 'role.nurse.user', nav: [['navbat', 'list', 'nav.queue'], [null, 'doc', 'nav.journal'], [null, 'message', 'nav.requests']] },
    doctor: { user: 'role.doctor.user', nav: [['shifokor', 'heart', 'nav.visit'], [null, 'users', 'nav.district'], [null, 'doc', 'nav.reports'], [null, 'link', 'nav.referrals']] },
    method: { user: 'role.method.user', nav: [['savollar', 'list', 'nav.bank'], [null, 'doc', 'nav.forms'], [null, 'scale', 'nav.acts'], [null, 'link', 'nav.links']] },
    head: { user: 'role.head.user', nav: [['shtat', 'building', 'nav.staff'], [null, 'users', 'nav.appointments'], [null, 'doc', 'nav.reports']] }
  };

  function maketBar(cur) {
    const pref = k => { try { return localStorage.getItem('maket.' + k) || ''; } catch (e) { return ''; } };
    const sel = (key, opts) => `<label>${t('maket.' + key)} <select id="maket-${key}" data-pref="${key}">${opts.map(o => `<option value="${o[0]}" ${pref(key) === o[0] ? 'selected' : ''}>${t(o[1])}</option>`).join('')}</select></label>`;
    return `<div class="maket" role="navigation" aria-label="${t('maket.label')}">
      <span class="label-caps">${t('maket.label')}</span>
      <nav class="maket__nav">${ORDER.map((id, i) => `<a href="#${id}" ${id === cur ? 'aria-current="page"' : ''}>${i < 7 ? (i + 1) + '. ' : ''}${t('screen.' + id)}</a>`).join('')}</nav>
      <div class="maket__set">
        ${sel('theme', [['', 'maket.theme.auto'], ['light', 'maket.theme.light'], ['dark', 'maket.theme.dark']])}
        ${sel('density', [['', 'maket.density.normal'], ['compact', 'maket.density.compact']])}
        ${sel('motion', [['', 'maket.motion.auto'], ['reduce', 'maket.motion.reduce']])}
      </div></div>`;
  }
  function applyPrefs() {
    ['theme', 'density', 'motion'].forEach(k => {
      let v = ''; try { v = localStorage.getItem('maket.' + k) || ''; } catch (e) { /* xotira yopiq bo‘lsa — sukut bo‘yicha */ }
      if (v) document.documentElement.setAttribute('data-' + k, v); else document.documentElement.removeAttribute('data-' + k);
    });
  }

  function sidebar(def, cur) {
    const r = ROLES[def.role];
    return `<aside class="side">
      <div class="brand"><span class="brand__mark">${icon('plus')}</span><span>${t('brand.name')}</span></div>
      <nav class="side__nav" aria-label="${t('nav.label')}">${r.nav.map(n => {
        const here = n[0] === cur || (def.navAs && n[0] === def.navAs);
        return n[0] ? `<a href="#${n[0]}" ${here ? 'aria-current="page"' : ''}>${icon(n[1])}${t(n[2])}</a>` : `<a href="#${cur}" data-act="not-in-maket">${icon(n[1])}${t(n[2])}</a>`;
      }).join('')}</nav>
      <div class="side__user"><span class="strong">${t(r.user)}</span><span class="small muted">${t('role.' + def.role)}</span><button class="btn btn--text" type="button" data-act="not-in-maket">${t('common.logout')}</button></div>
    </aside>`;
  }
  const topbar = () => `<div class="topbar"><div class="search" role="search">${icon('search')}
      <input class="input" id="search" type="search" autocomplete="off" placeholder="${t('search.placeholder')}" aria-label="${t('search.label')}" aria-controls="search-pop">
      <div id="search-pop" hidden></div></div><span class="kbd" title="${t('search.hotkey')}">/</span></div>`;

  let curDef = null;
  function show() {
    const id = (location.hash || '').slice(1), cur = SCREENS[id] ? id : 'navbat', def = SCREENS[cur];
    curDef = def;
    document.title = t('brand.name') + ' — ' + t('screen.' + cur);
    const body = def.role === 'patient' || def.role === 'maket'
      ? `<div class="shell shell--plain"><div class="main" id="main"></div></div>`
      : `<div class="shell">${sidebar(def, cur)}<div class="main">${topbar()}<main class="page ${def.wide ? 'page--wide' : ''} screen-enter" id="main" tabindex="-1"></main></div></div>`;
    $('#root').innerHTML = maketBar(cur) + body;
    def.render($('#main'));
    window.scrollTo(0, 0);
  }

  /* ── Yagona qidiruv: bemor, amal va bo‘lim bo‘yicha ── */
  function searchItems(q) {
    q = q.toLowerCase();
    const items = [];
    DATA.queue.concat(DATA.urgent).forEach(p => items.push({ kind: 'search.kind.patient', label: UI.typo(p.name), go: () => { APP.state.current = p; APP.go('hamshira'); } }));
    ORDER.slice(0, 7).forEach(id => items.push({ kind: 'search.kind.section', label: t('screen.' + id), go: () => APP.go(id) }));
    items.push({ kind: 'search.kind.action', label: t('queue.callNext'), go: () => APP.go('navbat') });
    return items.filter(i => i.label.toLowerCase().includes(q)).slice(0, 6);
  }
  let found = [];
  function renderSearch(q) {
    const pop = $('#search-pop'); if (!pop) return;
    found = q ? searchItems(q) : [];
    if (!q) { pop.hidden = true; return; }
    pop.hidden = false; pop.className = 'search__pop';
    pop.innerHTML = found.length
      ? found.map((f, i) => `<button type="button" class="list-row" data-act="search-go" data-arg="${i}" ${i === 0 ? 'aria-selected="true"' : ''}><span class="grow">${esc(f.label)}</span><span class="small muted">${t(f.kind)}</span></button>`).join('')
      : `<p class="list-row muted">${t('search.empty')}</p>`;
  }

  /* ── Hodisalar: bitta joyda ── */
  const GLOBAL = {
    'not-in-maket': () => UI.toast(t('maket.notIncluded')),
    'search-go': (el, arg) => { const f = found[+arg]; if (f) f.go(); }
  };
  document.addEventListener('click', e => {
    const el = e.target.closest('[data-act]'); if (!el) return;
    const act = el.dataset.act, arg = el.dataset.arg;
    if (el.getAttribute('aria-disabled') === 'true') { UI.flash(document.getElementById((el.id || act) + '-why')); return; }  // sabab yoritiladi
    if (act === 'not-in-maket') e.preventDefault();
    const fn = (curDef.on && curDef.on[act]) || GLOBAL[act];
    if (fn) fn(el, arg, e);
  });
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { const s = $('#search'); if (s) { e.preventDefault(); s.focus(); } }
    if (e.key === 'Escape' && document.activeElement.id === 'search') { document.activeElement.value = ''; renderSearch(''); }
    if (e.key === 'Enter' && document.activeElement.id === 'search' && found[0]) found[0].go();
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('a[data-act]:not([href])')) { e.preventDefault(); e.target.click(); }
  });
  document.addEventListener('input', e => {
    if (e.target.id === 'search') return renderSearch(e.target.value.trim());
    if (curDef.onInput) curDef.onInput(e.target, e);
  });
  document.addEventListener('change', e => {
    const p = e.target.dataset && e.target.dataset.pref;
    if (p) { try { localStorage.setItem('maket.' + p, e.target.value); } catch (err) { /* xotirasiz ham ishlaydi */ } if (e.target.value) document.documentElement.setAttribute('data-' + p, e.target.value); else document.documentElement.removeAttribute('data-' + p); return; }
    if (curDef.onChange) curDef.onChange(e.target, e);
  });
  document.addEventListener('focusout', e => { if (e.target.id === 'search') setTimeout(() => { if (document.activeElement.closest && !document.activeElement.closest('.search')) renderSearch(''); }, UI.dur('--dur-fast')); });

  window.addEventListener('hashchange', show);
  APP.start = function () { applyPrefs(); show(); };
})();
