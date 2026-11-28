/* Komponentlar va tokenlar galereyasi — dizayn-tizimning jonli ma’lumotnomasi (TZ 8.1). */
(function () {
  'use strict';
  const { t, esc, icon, $ } = UI;
  const COLORS = ['bg', 'surface', 'surface-2', 'border', 'border-strong', 'text', 'text-muted', 'accent', 'accent-soft', 'ok', 'ok-soft', 'warn', 'warn-soft', 'danger', 'danger-soft', 'info', 'info-soft'];
  const SPACES = [1, 2, 3, 4, 5, 6, 8, 10, 12];
  const MOTION = [['--dur-instant', 'gal.m.instant'], ['--dur-fast', 'gal.m.fast'], ['--dur-base', 'gal.m.base'], ['--dur-screen', 'gal.m.screen']];
  const sec = (title, body) => `<section class="stack"><h2>${title}</h2>${body}</section>`;
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

  APP.register('komponentlar', {
    role: 'maket',
    render(root) {
      root.innerHTML = `<main class="page page--wide screen-enter"><div class="stack stack--tight"><h1>${t('screen.komponentlar')}</h1><p class="muted">${t('gal.lead')}</p></div>
        ${sec(t('gal.colors'), `<div class="swatches">${COLORS.map(c => `<div class="swatch"><span class="swatch__chip" style="background:var(--color-${c})"></span><span>--color-${c}</span><span class="muted">${esc(css('--color-' + c))}</span></div>`).join('')}</div>
          <div class="row">${UI.status('ok', t('gal.sem.ok'))}${UI.status('warn', t('gal.sem.warn'))}${UI.status('danger', t('gal.sem.danger'))}${UI.status('info', t('gal.sem.info'))}</div>`)}
        ${sec(t('gal.type'), `<div class="stack stack--tight"><p style="font-size:var(--text-xl);font-weight:var(--weight-strong)">${t('gal.type.xl')}</p><p style="font-size:var(--text-lg);font-weight:var(--weight-strong)">${t('gal.type.lg')}</p><p>${t('gal.type.md')}</p><p class="small muted">${t('gal.type.sm')}</p></div>`)}
        ${sec(t('gal.space'), `<div class="stack stack--tight">${SPACES.map(n => `<div class="row"><span class="small muted" style="width:var(--w-field-num)">--sp-${n} · ${esc(css('--sp-' + n))}</span><span class="sp-bar" style="width:var(--sp-${n})"></span></div>`).join('')}</div>`)}
        ${sec(t('gal.motion'), `<p class="muted">${t('gal.motion.lead')}</p><div class="row">${MOTION.map(m => `<button class="btn btn--secondary" type="button" data-act="play" data-arg="${m[0]}">${t(m[1])} · ${esc(css(m[0]))}</button>`).join('')}</div><div class="demo-box" id="demo-box"></div>`)}
        ${sec(t('gal.buttons'), `<div class="row row--top">${UI.btn({ level: 'primary', label: t('gal.b.primary'), act: 'noop' })}${UI.btn({ level: 'secondary', label: t('gal.b.secondary'), act: 'noop' })}${UI.btn({ level: 'text', label: t('gal.b.text'), act: 'noop' })}${UI.btn({ level: 'danger', label: t('gal.b.danger'), act: 'noop' })}
          ${UI.btn({ level: 'primary', label: t('confirm.sign'), act: 'noop', id: 'gal-dis', why: [{ text: t('dx.s1') }] })}</div>`)}
        ${sec(t('gal.cards'), `<div class="cols cols--even"><div class="stack">
            <section class="step" data-state="wait"><div class="step__head"><span class="step__num">3</span><span class="step__title">${t('nurse.s3')}</span><span class="step__summary"></span>${UI.tag('', t('step.wait'), 'clock')}</div></section>
            <section class="step" data-state="open"><div class="step__head"><span class="step__num">2</span><span class="step__title">${t('nurse.s2')}</span><span class="step__summary"></span>${UI.tag('accent', t('step.open'))}</div></section>
            <section class="step" data-state="done"><div class="step__head"><span class="step__num">${icon('check', 'icon--sm')}</span><span class="step__title">${t('nurse.s1')}</span><span class="step__summary">${t('gal.card.summary')}</span>${UI.tag('ok', t('step.done'), 'check')}</div></section>
            <div class="card stack stack--tight"><p class="label-caps">${t('gal.card.info')}</p><p>${t('gal.card.infoText')}</p></div></div>
          <div class="stack">${UI.note('warn', t('nurse.bp.high'), t('gal.card.warnText'))}${UI.note('danger', t('queue.urgent'), t('nurse.rf.alertText'))}
            <div class="card card--result stack stack--tight"><p class="label-caps">${t('doc.bmi')}</p><p class="result__value">29,8 ${t('unit.bmi')}</p><p class="muted">${t('doc.bmi.high')}</p></div>
            <div class="card card--list"><div class="list-row">${t('gal.card.list')} 1</div><div class="list-row">${t('gal.card.list')} 2</div></div></div></div>`)}
        ${sec(t('gal.fields'), `<div class="fields">${UI.num({ id: 'gal-num', label: t('nurse.v.hr'), unit: t('unit.perMin'), min: 20, max: 250, value: 86 })}
          <div class="field"><span class="field__label">${t('nurse.cons')}</span>${UI.seg('gal-seg', [{ v: 0, l: t('common.absent') }, { v: 1, l: t('common.present'), level: 'danger' }, { v: 2, l: t('common.notAssessed') }], 0)}</div></div>`)}
        ${sec(t('gal.states'), `<div class="cols cols--even">${UI.empty('check', t('queue.empty.title'), t('queue.empty.text'))}<div class="stack">${UI.skeleton(3)}<div class="row">${UI.btn({ level: 'secondary', label: t('gal.toast'), act: 'toast' })}${UI.btn({ level: 'secondary', label: t('gal.toastUndo'), act: 'toast-undo' })}</div></div></div>`)}
      </main>`;
    },
    on: {
      play(el, name) { const b = $('#demo-box'); b.animate([{ opacity: 0, transform: `translateX(-${css('--sp-12')})` }, { opacity: 1, transform: 'none' }], { duration: UI.dur(name), easing: css('--ease-enter') }); },
      toast() { UI.toast(t('gal.toast.text')); },
      'toast-undo'() { UI.toast(t('gal.toast.text'), () => UI.toast(t('gal.toast.undone'))); }
    }
  });
})();
