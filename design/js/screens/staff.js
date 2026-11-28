/* 7. Tuzilma va shtat (TZ 5.3–5.5). Rahbar aholi sonini kiritadi — Platforma shtatni me’yor bo‘yicha taklif qiladi (E.1 ilova, 186-son buyruq).
   Tayinlash: kadrlar xizmati taklif qiladi, rahbar tasdiqlaydi; rad etish — sabab bilan. */
(function () {
  'use strict';
  const { t, esc, icon, $, d } = UI;
  const S = { node: 'c2', pop: 24000, now: Object.assign({}, DATA.staffNow), req: 'open', rejecting: false, reason: '' };

  // Yaxlitlash (TZ 5.4): 0,33 dan kichik qoldiq tashlanadi, 0,33 dan boshlab — bitta stavka.
  const round = x => Math.floor(x) + (x - Math.floor(x) >= 0.33 ? 1 : 0);
  const norm = n => (n.fixed != null ? n.fixed : Math.min(round(S.pop / n.per), n.max || Infinity));
  // Poliklinika turi aholi soni bo‘yicha (TZ 5.2): filial — 3 000 gacha; 1-tur — 3 001–12 000; 2-tur — 12 001–51 000.
  const typeOf = p => (p <= 3000 ? 'branch' : p <= 12000 ? 'clinic1' : p <= 51000 ? 'clinic2' : 'over');
  const find = (id, list) => { for (const n of list || DATA.tree) { if (n.id === id) return n; const k = n.kids && find(id, n.kids); if (k) return k; } return null; };
  const tree = list => `<ul>${list.map(n => `<li><button type="button" data-act="node" data-arg="${n.id}" ${n.id === S.node ? 'aria-current="true"' : ''}>${icon(n.type === 'team' ? 'users' : 'building', 'icon--sm')}<span>${d(n.name)}</span></button>${n.kids ? tree(n.kids) : ''}</li>`).join('')}</ul>`;

  function slots(n) {
    const need = norm(n), busy = Math.min(S.now[n.k], need), cand = S.req === 'open' && DATA.request.post === n.k && need > busy ? 1 : 0, free = need - busy - cand, over = S.now[n.k] - need;
    return `<span class="slots">${busy ? UI.status('ok', t('staff.busy', { n: busy })) : ''}${cand ? UI.status('info', t('staff.cand', { n: cand })) : ''}${free > 0 ? UI.status('warn', t('staff.free', { n: free })) : ''}${over > 0 ? UI.status('danger', t('staff.over', { n: over })) : ''}</span>`;
  }
  const tableRows = () => DATA.staffNorms.map(n => `<tr><td>${t('post.' + n.k)}</td><td class="muted">${n.fixed != null ? t('staff.norm.fixed') : t('staff.norm.per', { n: n.per.toLocaleString('ru').replace(/,/g, ' ') }) + (n.max ? ', ' + t('staff.norm.max', { n: n.max }) : '')}</td>
      <td class="n"><b>${UI.count(norm(n), 'n-' + n.k)}</b></td><td class="n">${S.now[n.k]}</td><td id="sl-${n.k}">${slots(n)}</td></tr>`).join('');
  function typeNote() {
    const ty = typeOf(S.pop);
    if (ty === 'clinic2') return `<p class="row small muted">${icon('check', 'icon--sm')}${t('staff.type.ok')}</p>`;
    return UI.note('warn', t('staff.type.changed', { type: t('staff.type.' + ty) }), t('staff.type.changedText'));
  }
  function request() {
    const r = DATA.request;
    if (S.req === 'ok') return UI.note('ok', t('staff.req.okTitle', { name: UI.typo(r.person) }), t('staff.req.okText'));
    if (S.req === 'no') return UI.note('info', t('staff.req.noTitle'), t('staff.req.noText', { reason: S.reason }));
    return `<div class="card stack" id="req-card"><div class="row row--between"><h2>${t('staff.req.title')}</h2>${UI.status('info', t('staff.req.state'))}</div>
      <dl class="kv"><dt>${t('staff.req.post')}</dt><dd>${t('post.' + r.post)}</dd><dt>${t('staff.req.person')}</dt><dd>${d(r.person)}</dd><dt>${t('staff.req.spec')}</dt><dd>${d(r.spec)}</dd><dt>${t('staff.req.from')}</dt><dd>${d(r.from)}, ${r.date}</dd></dl>
      ${S.rejecting ? `<label class="field enter" for="rej"><span class="field__label">${t('staff.req.reason')}</span><input class="input" id="rej" value="${esc(S.reason)}"></label>
        <div class="row" id="rej-actions">${rejActions()}</div>`
        : `<div class="row">${UI.btn({ level: 'primary', id: 'primary', label: t('staff.req.approve'), act: 'approve', icon: 'check' })}${UI.btn({ level: 'danger', label: t('staff.req.reject'), act: 'reject' })}</div>`}</div>`;
  }
  const rejActions = () => UI.btn({ level: 'danger', id: 'rej-go', label: t('staff.req.rejectGo'), act: 'reject-go', why: S.reason.trim() ? [] : [{ text: t('staff.req.reason'), goto: 'rej' }] }) + UI.btn({ level: 'text', label: t('common.back'), act: 'reject-back' });

  function detail() {
    const n = find(S.node);
    if (n.id !== 'c2') return `<h2>${d(n.name)}</h2>` + UI.empty('building', t('staff.empty.title'), t('staff.empty.text'), UI.btn({ level: 'secondary', label: t('staff.empty.action'), act: 'node', arg: 'c2' }));
    return `<div class="row row--between"><h2>${d(n.name)}</h2>${UI.tag('accent', t('staff.type.clinic2'))}</div>
      <div id="req">${request()}</div>
      <div class="row row--top">${UI.num({ id: 'pop', label: t('staff.pop'), unit: t('staff.pop.unit'), min: 0, max: 99999, value: S.pop })}
        <div class="stack stack--tight grow"><p>${t('staff.teams')}: <b>${UI.count(round(S.pop / 3000), 'teams')}</b> <span class="muted small">${t('staff.teams.rule')}</span></p><div id="type-note">${typeNote()}</div></div></div>
      <div class="scroll-x"><table class="table"><thead><tr><th>${t('staff.col.post')}</th><th>${t('staff.col.norm')} ${UI.status('ok', t('basis.state.byAct'))}</th><th class="n">${t('staff.col.need')}</th><th class="n">${t('staff.col.now')}</th><th>${t('staff.col.state')}</th></tr></thead><tbody id="staff-rows">${tableRows()}</tbody></table></div>
      <p class="small muted">${t('staff.basis')}</p>`;
  }
  function recalc() {
    DATA.staffNorms.forEach(n => { UI.setCount($('#n-' + n.k), norm(n)); $('#sl-' + n.k).innerHTML = slots(n); });
    UI.setCount($('#teams'), round(S.pop / 3000)); $('#type-note').innerHTML = typeNote();
  }

  APP.register('shtat', {
    role: 'head', wide: true,
    render(root) {
      root.innerHTML = `<h1>${t('screen.shtat')}</h1><div class="cols cols--tree"><nav class="card" aria-label="${t('staff.tree')}"><div class="tree">${tree(DATA.tree)}</div></nav><div class="stack stack--loose" id="detail">${detail()}</div></div>`;
    },
    onInput(el) {
      if (el.id === 'pop') { S.pop = UI.val('pop') || 0; recalc(); }
      if (el.id === 'rej') { S.reason = el.value; $('#rej-actions').innerHTML = rejActions(); }
    },
    on: {
      node(el, id) { S.node = id; UI.$$('.tree button').forEach(b => { if (b.dataset.arg === id) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current'); }); $('#detail').innerHTML = `<div class="stack stack--loose screen-enter">${detail()}</div>`; },
      goto(el, id) { const f = document.getElementById(id); if (f) f.focus(); },
      approve() {
        const k = DATA.request.post; S.req = 'ok'; S.now[k] += 1; $('#req').innerHTML = request(); $('#staff-rows').innerHTML = tableRows(); UI.flash($('#sl-' + k));
        UI.toast(t('staff.req.toast'), () => { S.req = 'open'; S.now[k] -= 1; $('#req').innerHTML = request(); $('#staff-rows').innerHTML = tableRows(); });
      },
      reject() { S.rejecting = true; $('#req').innerHTML = request(); $('#rej').focus(); },
      'reject-back'() { S.rejecting = false; $('#req').innerHTML = request(); },
      'reject-go'() { S.req = 'no'; S.rejecting = false; $('#req').innerHTML = request(); $('#staff-rows').innerHTML = tableRows(); }
    }
  });
})();
