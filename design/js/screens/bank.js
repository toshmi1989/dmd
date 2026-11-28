/* 6. Savollar banki — «savol × kimga» jadvali (TZ 6.2.1): savol bitta nusxada; adresat — «so‘raydi» yoki «javobni ko‘radi».
   Asos paneli (TZ 6.4b): har bir element yonida akt talabi va to‘rt holatdan biri. Hayot sikli (6.3): qoralama → tekshiruv → sinov maydoni → nashr. */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const S = { set: 'ang', sel: null, rows: JSON.parse(JSON.stringify(DATA.bank)), texts: {}, sent: false };
  DATA.angina.qs.forEach(q => { S.texts[q.k] = q.q; });
  DATA.bank.forEach(r => { if (r.text) S.texts[r.k] = r.text; });
  const NEXT = { '': 'ask', ask: 'see', see: '' };
  const rows = () => S.rows.filter(r => r.set === S.set);
  const noAddr = () => S.rows.filter(r => !Object.values(r.to).some(Boolean));
  const emptyPosts = () => DATA.posts.filter(p => !rows().some(r => r.to[p[0]]));

  const cell = (r, p) => { const v = r.to[p[0]] || ''; return `<button type="button" class="mx" data-act="cell" data-arg="${r.k}:${p[0]}" data-v="${v}" aria-label="${UI.typo(p[1])}: ${t('bank.cell.' + (v || 'none'))}">${v ? icon(v === 'ask' ? 'message' : 'check', 'icon--sm') : ''}${t('bank.cell.' + (v || 'none'))}</button>`; };
  function table() {
    if (S.set === 'brs') return UI.empty('doc', t('bank.brs.emptyTitle'), t('bank.brs.emptyText'));
    return `<div class="scroll-x"><table class="table"><thead><tr><th>${t('bank.col.q')}</th>${DATA.posts.map(p => `<th class="th-rot">${d(p[1])}${emptyPosts().includes(p) ? '<br>' + UI.tag('', t('bank.noQuestions')) : ''}</th>`).join('')}</tr></thead><tbody>` +
      rows().map(r => `<tr data-key="${r.k}" data-selected="${S.sel === r.k}"><td><button type="button" class="q-text" data-act="select" data-arg="${r.k}"><span id="qt-${r.k}">${d(S.texts[r.k])}</span></button>
        <span class="row small muted"><span id="qv-${r.k}">${t('bank.version', { n: r.v })}</span>${r.cond ? UI.tag('', t('bank.cond'), 'link') : ''}${noAddr().includes(r) ? UI.status('warn', t('bank.noAddr')) : ''}</span></td>
        ${DATA.posts.map(p => `<td>${cell(r, p)}</td>`).join('')}</tr>`).join('') + '</tbody></table></div>';
  }
  function basis() {
    if (S.set === 'brs') return `<div class="card stack"><div class="row row--between"><h3>${t('basis.title')}</h3>${UI.status('warn', t('basis.state.waiting'))}</div>
      <p class="strong">${t('basis.brs.act')}</p><p>${t('basis.brs.text')}</p><p class="muted">${t('basis.brs.waiting')}</p></div>`;
    return `<div class="card stack"><div class="row row--between"><h3>${t('basis.title')}</h3>${UI.status('danger', t('basis.state.none'))}</div><p>${t('basis.none.text')}</p>
      ${UI.btn({ level: 'secondary', label: t('basis.attach'), act: 'not-in-maket', icon: 'scale' })}</div>`;
  }
  function editor() {
    const r = S.rows.find(x => x.k === S.sel);
    if (!r) return `<div class="card stack"><h3>${t('bank.edit.title')}</h3><p class="muted">${t('bank.edit.hint')}</p></div>`;
    const n = Object.values(r.to).filter(Boolean).length;
    return `<div class="card stack enter"><h3>${t('bank.edit.title')}</h3>
      <label class="field" for="q-edit"><span class="field__label">${t('bank.edit.text')}</span><textarea class="textarea" id="q-edit">${d(S.texts[r.k])}</textarea></label>
      <div class="field"><span class="field__label">${t('bank.edit.options')}</span><div class="row">${UI.status('ok', t('common.no') + ' — ' + t('bank.edit.norm'))}${UI.tag('', t('common.yes'))}</div></div>
      ${r.cond ? `<div class="field"><span class="field__label">${t('bank.edit.cond')}</span><p>${t('bank.edit.condValue')}</p></div>` : ''}
      ${UI.note('info', t('bank.edit.once', { n }), '')}
      ${UI.btn({ level: 'secondary', label: t('bank.edit.save'), act: 'save-q' })}</div>`;
  }
  function problems() {
    const w = [];
    if (noAddr().length) w.push({ text: t('bank.why.noAddr', { n: noAddr().length }), goto: noAddr()[0].k });
    w.push({ text: t('bank.why.noBasis') });
    return w;
  }
  const primary = () => (S.sent ? UI.tick(t('bank.sent')) : UI.btn({ level: 'primary', id: 'primary', act: 'submit', label: t('bank.submit'), why: problems(), whyLead: t('bank.blocked') }));
  function paint(flipIt) {
    const f = () => { $('#bank-table').innerHTML = table(); };
    if (flipIt) UI.flip($('#bank-table'), f); else f();
    $('#bank-side').innerHTML = editor() + basis();
    $('#primary-slot').innerHTML = primary();
  }

  APP.register('savollar', {
    role: 'method', wide: true,
    render(root) {
      root.innerHTML = `<div class="page__actions"><div class="stack stack--tight"><h1>${t('screen.savollar')}</h1>
          <ol class="life" aria-label="${t('bank.life')}">${['draft', 'check', 'sandbox', 'publish'].map((s, i) => `<li ${i === 0 ? 'aria-current="step"' : ''}>${i === 0 ? UI.tag('accent', t('bank.life.' + s), 'edit') : t('bank.life.' + s)}</li>`).join('')}</ol></div>
        <div id="primary-slot"></div></div>
        <div class="row"><label class="field" for="bank-set"><span class="field__label">${t('bank.filter.set')}</span>
          <select class="select" id="bank-set"><option value="ang">${d(DATA.angina.title)}</option><option value="gen">${t('bank.set.gen')}</option><option value="brs">${t('bank.set.brs')}</option></select></label>
          <p class="muted small">${t('bank.legend')}</p></div>
        <div class="cols"><div id="bank-table"></div><aside class="stack" id="bank-side"></aside></div>`;
      $('#bank-set').value = S.set; paint();
    },
    onChange(el) { if (el.id === 'bank-set') { S.set = el.value; S.sel = null; paint(); } },
    on: {
      cell(el, arg) {
        const [k, p] = arg.split(':'), r = S.rows.find(x => x.k === k), prev = r.to[p] || '';
        r.to[p] = NEXT[prev]; paint();
        const again = document.querySelector(`[data-arg="${arg}"]`); again.focus(); UI.flash(again);
      },
      select(el, k) { S.sel = k; paint(); $('#q-edit').focus(); },
      goto(el, k) { S.sel = k; paint(); UI.flash(document.querySelector(`tr[data-key="${k}"] .q-text`)); },
      'save-q'() {
        const r = S.rows.find(x => x.k === S.sel), old = S.texts[r.k], oldV = r.v, val = $('#q-edit').value.trim();
        if (!val || val === UI.typo(old)) return UI.toast(t('bank.edit.same'));
        S.texts[r.k] = val; r.v += 1; paint(); UI.flash($('#qt-' + r.k)); UI.flash($('#qv-' + r.k));
        UI.toast(t('bank.edit.saved', { n: r.v }), () => { S.texts[r.k] = old; r.v = oldV; paint(); });
      },
      submit() { S.sent = true; paint(); }
    }
  });
})();
