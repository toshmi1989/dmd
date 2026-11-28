/* Platforma maketi — umumiy yordamchilar va komponentlar.
   Matnlar bu yerda yozilmaydi: hammasi i18n/uz.js dan t('kalit') orqali olinadi (TZ 8.2).
   Rang, o‘lcham va davomiylik bu yerda yozilmaydi: harakat davomiyligi tokenlardan o‘qiladi. */
(function () {
  'use strict';
  const UI = (window.UI = {});

  /* ── Matnlar ── */
  // O‘zbek lotin yozuvi: manbada oddiy apostrof yoziladi, ekranga to‘g‘ri belgi chiqadi (oʻ, gʻ — U+02BB; tutuq — U+02BC).
  const typo = s => s.replace(/([oOgG])'/g, '$1ʻ').replace(/'/g, 'ʼ');
  UI.t = function (key, vars) {
    let s = window.UZ[key];
    if (s == null) { console.error('i18n: kalit yoʻq — ' + key); return '⟦' + key + '⟧'; }
    s = typo(s);
    if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] != null ? vars[k] : m));
    return s;
  };
  UI.typo = typo;
  const t = UI.t;
  UI.esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const esc = UI.esc;
  UI.$ = (sel, root) => (root || document).querySelector(sel);
  UI.$$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  /* ── Belgilar: bitta to‘plam, 24×24, chiziqli ── */
  const ICONS = {
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    alert: '<path d="M12 4l9 15.5H3L12 4z"/><path d="M12 10v4.5M12 17v.5"/>',
    danger: '<path d="M8.2 3.5h7.6l4.7 4.7v7.6l-4.7 4.7H8.2l-4.7-4.7V8.2l4.7-4.7z"/><path d="M12 8v5M12 16v.5"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.5v.5"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    print: '<path d="M7 8V4h10v4M7 17H4.5V9.5h15V17H17"/><path d="M7 14h10v6H7z"/>',
    right: '<path d="M9 5.5l6.5 6.5L9 18.5"/>',
    down: '<path d="M5.5 9l6.5 6.5L18.5 9"/>',
    user: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c1-4 4-5.5 7.5-5.5s6.5 1.5 7.5 5.5"/>',
    users: '<circle cx="9" cy="9" r="3.3"/><path d="M2.5 19.5c.8-3.4 3.3-4.8 6.5-4.8s5.700 1.4 6.5 4.8"/><path d="M15.500 6a3.300 3.300 0 010 6.500M18 15.200c1.800.6 3 1.900 3.500 4.300"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    undo: '<path d="M8 5L3.500 9.500 8 14"/><path d="M4 9.500h9.500a5.500 5.500 0 010 11H10"/>',
    lock: '<rect x="5" y="10.500" width="14" height="9.500" rx="2"/><path d="M8 10.500V8a4 4 0 018 0v2.500"/>',
    doc: '<path d="M6.500 3.500h7.500l4 4v13h-11.500z"/><path d="M9.500 12h5.500M9.500 16h5.500"/>',
    flask: '<path d="M9.500 3.500h5M10.500 3.500v6L5 19a1.500 1.500 0 001.300 2h11.400A1.500 1.500 0 0019 19l-5.500-9.500v-6"/>',
    calendar: '<rect x="4" y="5.500" width="16" height="14.500" rx="2"/><path d="M4 10h16M8.500 3.500v4M15.500 3.500v4"/>',
    home: '<path d="M4 11l8-7 8 7v9h-5.500v-5.500h-5V20H4z"/>',
    message: '<path d="M4 5.500h16v11H10l-4.500 4v-4H4z"/>',
    building: '<path d="M5 20.500v-16h9v16M14 9.500h5v11M3 20.500h18"/><path d="M8 8h3M8 11.500h3M8 15h3"/>',
    link: '<path d="M10 14a4 4 0 005.700 0l3-3a4 4 0 00-5.700-5.700l-1 1"/><path d="M14 10a4 4 0 00-5.700 0l-3 3a4 4 0 005.700 5.700l1-1"/>',
    list: '<path d="M8.500 7h11M8.500 12h11M8.500 17h11M4.500 7h.5M4.500 12h.5M4.500 17h.5"/>',
    heart: '<path d="M12 19.500s-7.500-4.500-7.500-9.800A4.200 4.200 0 0112 7.300a4.200 4.200 0 017.500 2.400c0 5.300-7.500 9.800-7.500 9.800z"/>',
    edit: '<path d="M4.500 19.500l1-4L16 5l3 3L8.500 18.500z"/><path d="M14 7l3 3"/>',
    refresh: '<path d="M19.500 12a7.500 7.500 0 11-2.300-5.400"/><path d="M19.500 4.500v4.500H15"/>',
    scale: '<path d="M12 4v16M6 20h12M5 8h14"/><path d="M5 8l-2.500 6h5zM19 8l-2.500 6h5z"/>',
    bulb: '<path d="M9 17.500h6M10 20.500h4"/><path d="M12 3.500a6 6 0 00-3.500 10.900V17h7v-2.600A6 6 0 0012 3.500z"/>'
  };
  UI.icon = (name, cls) => `<svg class="icon ${cls || ''}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
  const icon = UI.icon;

  /* ── Harakat: davomiylik va egri chiziq — tokenlardan ── */
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  UI.dur = name => { const v = css(name); return v.endsWith('ms') ? parseFloat(v) : parseFloat(v) * 1000; };
  UI.noMotion = () => UI.dur('--dur-base') === 0;

  // FLIP: tarkib o‘zgarganda elementlar yangi joyiga silliq ko‘chadi (faqat transform).
  // Kalit — data-key; yangi paydo bo‘lgan element .enter oladi.
  UI.flip = function (root, mutate, sel) {
    sel = sel || '[data-key]';
    const before = new Map(UI.$$(sel, root).map(e => [e.dataset.key, e.getBoundingClientRect()]));
    mutate();
    if (UI.noMotion()) return;
    UI.$$(sel, root).forEach(e => {
      const a = before.get(e.dataset.key), b = e.getBoundingClientRect();
      if (!a) { e.classList.add('enter'); return; }
      const dx = a.left - b.left, dy = a.top - b.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      e.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }],
        { duration: UI.dur('--dur-base'), easing: css('--ease-enter') });
    });
  };

  // Hisoblagich: qiymat o‘zgarsa raqam varaqlanadi.
  UI.count = (n, id) => `<span class="count" ${id ? `id="${id}"` : ''}><span>${esc(n)}</span></span>`;
  UI.setCount = function (el, n) {
    if (!el || el.firstElementChild.textContent === String(n)) return;
    el.firstElementChild.textContent = n;
    el.removeAttribute('data-flip'); void el.offsetWidth; el.setAttribute('data-flip', '');
  };
  // Hozirgina o‘zgargan qiymat 1 soniya yoritiladi.
  UI.flash = function (el) { if (!el) return; el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); };

  /* ── Xabar: saqlash tasdig‘i; qaytariladigan amal uchun «Bekor qilish» 10 soniya ── */
  UI.toast = function (text, undo) {
    let box = UI.$('.toasts');
    if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite'); document.body.appendChild(box); }
    const el = document.createElement('div'); el.className = 'toast';
    el.innerHTML = `${icon('check', 'icon--sm')}<span>${esc(text)}</span>` +
      (undo ? `<button class="btn btn--text" type="button">${icon('undo', 'icon--sm')}${t('common.undo')}</button><span class="toast__bar"></span>` : '');
    box.appendChild(el);
    const close = () => { el.setAttribute('data-leaving', ''); setTimeout(() => el.remove(), UI.dur('--dur-base-out')); };
    const timer = setTimeout(close, undo ? UI.dur('--time-undo') : UI.dur('--time-highlight') * 3);
    if (undo) el.querySelector('button').addEventListener('click', () => { clearTimeout(timer); close(); undo(); });
    return el;
  };

  /* ── Komponentlar (HTML qaytaradi) ── */
  UI.tag = (kind, label, ic) => `<span class="tag ${kind ? 'tag--' + kind : ''}">${ic ? icon(ic, 'icon--sm') : ''}${esc(label)}</span>`;
  const TAG_ICON = { ok: 'check', warn: 'alert', danger: 'danger', info: 'info' };
  UI.status = (kind, label) => UI.tag(kind, label, TAG_ICON[kind]);

  // Tugma. Faol bo‘lmasa — sababi bir qatorda, kerak bo‘lsa joyiga o‘tish havolalari bilan.
  UI.btn = function (o) {
    const dis = o.why && o.why.length;
    const b = `<button type="button" class="btn btn--${o.level || 'secondary'} ${o.block ? 'btn--block' : ''}" data-act="${o.act || ''}" ${o.arg != null ? `data-arg="${esc(o.arg)}"` : ''} ${dis ? 'aria-disabled="true"' : ''} ${o.id ? `id="${o.id}"` : ''}>${o.icon ? icon(o.icon) : ''}${esc(o.label)}</button>`;
    if (!dis) return b;
    const links = o.why.map(w => (w.goto ? `<a data-act="goto" data-arg="${esc(w.goto)}" tabindex="0" role="link">${esc(w.text)}</a>` : esc(w.text))).join(', ');
    return `<div class="btn-wrap">${b}<p class="btn-why" id="${o.id || o.act}-why">${icon('info', 'icon--sm')}<span>${esc(o.whyLead || t('common.missing'))} ${links}</span></p></div>`;
  };

  // Segment — bitta tanlov. Me’yor birinchi variant bo‘lib beriladi. level: warn/danger — tanlanganda holat rangi + belgi.
  UI.seg = function (name, options, value, label) {
    return `<div class="seg" role="radiogroup" ${label ? `aria-label="${esc(label)}"` : ''}>` + options.map((o, i) =>
      `<input type="radio" name="${name}" id="${name}-${i}" value="${esc(o.v)}" ${o.level ? `data-level="${o.level}"` : ''} ${String(value) === String(o.v) ? 'checked' : ''}>` +
      `<label for="${name}-${i}">${icon(o.level === 'danger' ? 'danger' : o.level === 'warn' ? 'alert' : 'check', 'icon--sm')}${esc(o.l)}</label>`).join('') + '</div>';
  };

  // Son maydoni: birlik, oraliq, qadam. Noto‘g‘ri qiymatni kiritib bo‘lmaydi (xato xabari emas — oldini olish).
  UI.num = function (o) {
    return `<label class="field" for="${o.id}"><span class="field__label">${esc(o.label)}</span>
      <span class="num"><input class="input ${o.auto ? 'input--auto' : ''}" id="${o.id}" data-num data-min="${o.min}" data-max="${o.max}" ${o.dec ? 'data-dec="1"' : ''} inputmode="${o.dec ? 'decimal' : 'numeric'}" autocomplete="off" value="${esc(o.value == null ? '' : o.value)}" ${o.readonly ? 'readonly' : ''} aria-describedby="${o.id}-flag"><span class="num__unit">${esc(o.unit || '')}</span></span>
      <span class="field__flag" id="${o.id}-flag" aria-live="polite">${o.flagHtml || ''}</span></label>`;
  };
  // Kiritishni cheklash: faqat raqam (va bitta vergul), eng katta qiymatdan oshmaydi.
  document.addEventListener('beforeinput', e => {
    const el = e.target; if (!el.matches || !el.matches('[data-num]') || !e.data) return;
    const next = el.value.slice(0, el.selectionStart) + e.data + el.value.slice(el.selectionEnd);
    const digits = String(el.dataset.max).length;
    const ok = new RegExp(el.dataset.dec ? '^\\d{0,' + digits + '}([.,]\\d?)?$' : '^\\d{0,' + digits + '}$').test(next);
    if (!ok || parseFloat(next.replace(',', '.')) > +el.dataset.max) e.preventDefault();
  });
  UI.val = id => { const el = document.getElementById(id); if (!el || el.value === '') return null; return parseFloat(el.value.replace(',', '.')); };

  UI.empty = (ic, title, text, actionHtml) => `<div class="empty">${icon(ic)}<p class="strong">${esc(title)}</p><p>${esc(text)}</p>${actionHtml || ''}</div>`;
  UI.note = (kind, title, text, extra) => `<div class="card card--${kind} enter" role="${kind === 'danger' ? 'alert' : 'note'}">${icon(TAG_ICON[kind])}<div class="stack stack--tight grow"><p class="strong">${esc(title)}</p>${text ? `<p>${esc(text)}</p>` : ''}${extra || ''}</div></div>`;
  UI.skeleton = n => `<div class="stack" aria-busy="true" aria-label="${t('common.loading')}">${Array.from({ length: n }, () => '<div class="skel skel--row"></div>').join('')}</div>`;
  UI.tick = text => `<span class="tick">${icon('check', 'icon--sm')}${esc(text)}</span>`;
  UI.now = () => new Date().toLocaleTimeString('uz-Latn', { hour: '2-digit', minute: '2-digit', hour12: false });

  // Bemor sarlavhasi — doimiy: F.I.Sh., yosh, jins, allergiya, xavf guruhi, bosqich.
  UI.patientHead = function (p, stage) {
    const item = (label, val) => `<div class="phead__item"><span class="small">${esc(label)}</span><span>${val}</span></div>`;
    return `<header class="phead" aria-label="${t('patient.header')}">
      <div class="grow"><p class="phead__name">${esc(p.name)}</p></div>
      ${item(t('patient.age'), esc(t('patient.ageValue', { n: p.age })))}
      ${item(t('patient.sex'), esc(t('patient.sex.' + p.sex)))}
      ${item(t('patient.allergy'), p.allergy ? UI.status('danger', p.allergy) : esc(t('patient.allergy.none')))}
      ${item(t('patient.risk'), UI.tag('', t('patient.riskValue', { n: p.risk })))}
      ${item(t('patient.stage'), UI.tag('accent', stage))}
    </header>`;
  };

  /* ── Qadamlar: bir vaqtda faqat bittasi ochiq; tayyori bir qatorli yakunga yig‘iladi ──
     steps: [{ key, title, body(s), summary(s), missing(s) -> [{text, goto}], action, flag(s), auto }]
     Holat s.done[key] = true bo‘lsa «tayyor»; s.open — ochiq qadam kaliti. */
  UI.Stepper = function (root, steps, s, opts) {
    opts = opts || {};
    s.done = s.done || {};
    const firstTodo = () => (steps.find(st => !s.done[st.key]) || {}).key || null;
    if (s.open === undefined) s.open = firstTodo();
    const stateOf = st => (s.open === st.key ? 'open' : s.done[st.key] ? 'done' : 'wait');
    const LABEL = { open: 'step.open', done: 'step.done', wait: 'step.wait' };
    const KIND = { open: 'accent', done: 'ok', wait: '' };
    const ICON = { open: null, done: 'check', wait: 'clock' };

    function stepHtml(st, i) {
      const state = stateOf(st), flag = st.flag ? st.flag(s) : '';
      const sum = state === 'done' ? st.summary(s) : '';
      const kind = state === 'done' && flag ? flag : KIND[state];
      return `<section class="step" data-key="${st.key}" data-state="${state}" data-flag="${flag || ''}" id="step-${st.key}">
        <button class="step__head" type="button" data-act="step-toggle" data-arg="${st.key}" aria-expanded="${state === 'open'}" ${state === 'wait' ? `aria-describedby="step-${st.key}-why"` : ''}>
          <span class="step__num">${state === 'done' && !flag ? icon('check', 'icon--sm') : i + 1}</span>
          <span class="step__title">${esc(st.title)}</span>
          <span class="step__summary">${esc(sum)}</span>
          ${UI.tag(kind, state === 'done' && st.auto && st.auto(s) ? t('step.auto') : t(LABEL[state]), state === 'done' && flag ? TAG_ICON[flag] : ICON[state])}
        </button>
        ${state === 'open' ? `<div class="step__body">${st.body(s)}<div class="row" data-slot="action">${actionHtml(st)}</div></div>` : ''}
      </section>`;
    }
    function actionHtml(st) {
      if (!st.action) return '';
      return UI.btn({ level: 'primary', label: st.action, act: 'step-done', arg: st.key, id: 'primary', why: st.missing ? st.missing(s) : [] });
    }
    const api = {
      render() { root.innerHTML = steps.map(stepHtml).join(''); if (opts.onChange) opts.onChange(); },
      // Asosiy tugma holatini (sabab bilan) qayta chizadi — maydon fokusini yo‘qotmasdan.
      refreshAction() { const st = steps.find(x => x.key === s.open), slot = UI.$('[data-slot="action"]', root); if (st && slot) slot.innerHTML = actionHtml(st); },
      open(key) { UI.flip(root, () => { s.open = key; api.render(); }); const el = document.getElementById('step-' + key); if (el) { el.scrollIntoView({ block: 'nearest', behavior: UI.noMotion() ? 'auto' : 'smooth' }); const f = el.querySelector('input, textarea, select, button.btn'); if (f) f.focus({ preventScroll: true }); } },
      complete(key) {
        const st = steps.find(x => x.key === key);
        if (st.missing && st.missing(s).length) return false;
        if (st.onDone) st.onDone(s);
        UI.flip(root, () => { s.done[key] = true; s.open = firstTodo(); api.render(); });
        const next = s.open && document.getElementById('step-' + s.open);
        if (next) { const f = next.querySelector('input:not([type=radio]), textarea, select, input:checked, input[type=radio], button.btn'); if (f) f.focus({ preventScroll: true }); }
        return true;
      },
      toggle(key) {
        const st = steps.find(x => x.key === key), state = stateOf(st);
        if (state === 'done') api.open(key);
        else if (state === 'wait') { const cur = steps.find(x => x.key === s.open); UI.toast(t('step.waitWhy', { step: cur ? cur.title : '' })); }
      },
      steps, allDone: () => steps.every(st => s.done[st.key])
    };
    return api;
  };

  // «Nima qoldi» ro‘yxati — joyiga o‘tish bilan.
  UI.todo = function (steps, s) {
    return `<ul class="todo">` + steps.map(st => `<li><a data-act="goto" data-arg="${st.key}" data-done="${!!s.done[st.key]}" tabindex="0" role="link">${icon(s.done[st.key] ? 'check' : s.open === st.key ? 'right' : 'clock', 'icon--sm')}${esc(st.title)}</a></li>`).join('') + '</ul>';
  };
})();
