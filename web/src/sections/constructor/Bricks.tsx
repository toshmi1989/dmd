import { useEffect, useRef, useState, type ReactNode } from 'react';
import { locAny, t, type Key } from '../../i18n';
import type { FieldType, Text } from '../../lib/forms';
import { Icon, type IconName } from '../../ui/Icon';
import { Select } from '../../ui/kit';

/* Konstruktor «lego» sifatida: bemor kartasi tayyor gʻishtlardan yigʻiladi. Har bir gʻisht — nima qiladi va qayerga mos,
   ish joyida qanday koʻrinadi. «+» bosilganda oyna ochiladi: gʻishtni tanlaysiz — u kartaga oʻz joyiga qoʻyiladi
   (tizim bloklari, tayyor savolnomalar, tayyor toʻplamlar), matn kerak boʻlsa — oʻng panelda nomini yozasiz. */

type Json = Record<string, unknown>;
export type FormInfo = { code: string; title?: Text; fields: number };

/** Gʻisht turi: savollar, koʻrish, shifokor qarori, yakun. place — kartadagi tabiiy oʻrni (tartib raqami). */
export type Brick = {
  key: string; icon: IconName; title: Key; text: Key; group: BrickGroup; rank: number;
  block?: string; select?: boolean; kind?: 'repeated'; needsForm?: 'edit' | 'view'; needsName?: boolean;
};
export type BrickGroup = 'sets' | 'questions' | 'view' | 'decision' | 'finish';
export const BRICK_GROUPS: { v: BrickGroup; l: Key; lead: Key }[] = [
  { v: 'sets', l: 'lg.g.sets', lead: 'lg.g.sets.lead' },
  { v: 'questions', l: 'lg.g.questions', lead: 'lg.g.questions.lead' },
  { v: 'view', l: 'lg.g.view', lead: 'lg.g.view.lead' },
  { v: 'decision', l: 'lg.g.decision', lead: 'lg.g.decision.lead' },
  { v: 'finish', l: 'lg.g.finish', lead: 'lg.g.finish.lead' },
];

export const BRICKS: Brick[] = [
  { key: 'form-lib', icon: 'list', title: 'lg.b.formLib', text: 'lg.b.formLib.text', group: 'questions', rank: 2, needsForm: 'edit' },
  { key: 'form-new', icon: 'edit', title: 'lg.b.formNew', text: 'lg.b.formNew.text', group: 'questions', rank: 2, needsName: true },
  { key: 'screening', icon: 'search', title: 'lg.b.screening', text: 'lg.b.screening.text', group: 'questions', rank: 3, select: true },
  { key: 'attention', icon: 'alert', title: 'lg.b.attention', text: 'lg.b.attention.text', group: 'view', rank: 0, block: 'attention' },
  { key: 'readonly', icon: 'doc', title: 'lg.b.readonly', text: 'lg.b.readonly.text', group: 'view', rank: 1, needsForm: 'view' },
  { key: 'dynamics', icon: 'refresh', title: 'lg.b.dynamics', text: 'lg.b.dynamics.text', group: 'view', rank: 1, block: 'dynamics', kind: 'repeated' },
  { key: 'advice', icon: 'bulb', title: 'lg.b.advice', text: 'lg.b.advice.text', group: 'decision', rank: 4, block: 'advice' },
  { key: 'education', icon: 'message', title: 'lg.b.education', text: 'lg.b.education.text', group: 'decision', rank: 5, block: 'education' },
  { key: 'dx', icon: 'heart', title: 'lg.b.dx', text: 'lg.b.dx.text', group: 'decision', rank: 6, block: 'dx' },
  { key: 'plan', icon: 'flask', title: 'lg.b.plan', text: 'lg.b.plan.text', group: 'decision', rank: 7, block: 'plan' },
  { key: 'rx', icon: 'scale', title: 'lg.b.rx', text: 'lg.b.rx.text', group: 'decision', rank: 8, block: 'rx' },
  { key: 'sign', icon: 'check', title: 'lg.b.sign', text: 'lg.b.sign.text', group: 'finish', rank: 10, block: 'sign' },
];

/** Tayyor toʻplamlar: bir bosishda bir nechta gʻisht. Kartada borlari qayta qoʻshilmaydi. */
export type BrickSet = { key: string; icon: IconName; title: Key; text: Key; parts: ({ brick: string } | { form: string; rank: number })[] };
export const SETS: BrickSet[] = [
  { key: 'set-anamnesis', icon: 'list', title: 'lg.s.anamnesis', text: 'lg.s.anamnesis.text',
    parts: [{ form: 'form.doctor.complaints', rank: 2 }, { form: 'form.doctor.morbi', rank: 2 }, { form: 'form.doctor.vitae', rank: 2 }, { form: 'form.doctor.epid', rank: 2 }] },
  { key: 'set-exam', icon: 'user', title: 'lg.s.exam', text: 'lg.s.exam.text', parts: [{ form: 'form.doctor.objective', rank: 2 }, { form: 'form.doctor.physical', rank: 2 }] },
  { key: 'set-nurse', icon: 'heart', title: 'lg.s.nurse', text: 'lg.s.nurse.text',
    parts: [{ form: 'form.nurse.purpose', rank: 2 }, { form: 'form.nurse.vitals', rank: 2 }, { form: 'form.nurse.anthropometry', rank: 2 }, { form: 'form.nurse.triage', rank: 2 }] },
  { key: 'set-prevent', icon: 'bulb', title: 'lg.s.prevent', text: 'lg.s.prevent.text', parts: [{ form: 'form.nurse.risk', rank: 2 }, { brick: 'screening' }, { brick: 'advice' }, { brick: 'education' }] },
  { key: 'set-decision', icon: 'check', title: 'lg.s.decision', text: 'lg.s.decision.text', parts: [{ brick: 'dx' }, { brick: 'plan' }, { brick: 'rx' }, { brick: 'sign' }] },
];

/* ───────── Kartadagi oʻrin ───────── */

const BLOCK_RANK: Record<string, number> = Object.fromEntries(BRICKS.filter(b => b.block).map(b => [b.block!, b.rank]));
/** Mavjud bosqichning tartib raqami: tizim bloki — oʻz raqami, skrining — 3, faqat koʻrish — 1, qolgan savolnomalar — 2. */
export const stepRank = (s: Json): number => (typeof s['block'] === 'string' ? BLOCK_RANK[s['block']] ?? 2 : s['select'] ? 3 : s['readonly'] ? 1 : 2);
/** Yangi gʻisht qayerga tushadi: oʻzidan katta raqamli birinchi bosqichdan oldin (imzo — oxirida, «eʼtibor bering» — boshida). */
export const placeFor = (steps: Json[], rank: number): number => { const i = steps.findIndex(s => stepRank(s) > rank); return i < 0 ? steps.length : i; };

/** Gʻisht kartada bormi: tizim bloki va skrining kartada bitta boʻladi. */
export const hasBrick = (steps: Json[], b: Brick): boolean => (b.block ? steps.some(s => s['block'] === b.block) : b.select ? steps.some(s => !!s['select']) : false);

/** Tanlangan gʻishtdan bosqich: kod — avtomatik, nomi — gʻisht yoki savolnoma nomi. */
export function brickStep(b: Brick, taken: string[], form?: FormInfo): Json {
  const code = (base: string) => { let c = base.replace(/[^a-z0-9_]/g, '_').replace(/^[^a-z]+/, '') || 'step'; let n = 2; const s = c; while (taken.includes(c)) c = `${s}_${n++}`; return c; };
  if (form) return { code: code(form.code.split('.').pop() ?? 'form'), title: form.title ?? { uz: form.code }, forms: [form.code], ...(b.needsForm === 'view' ? { readonly: true } : {}) };
  if (b.select) return { code: code('screening'), title: { uz: t(b.title) }, select: { prefix: 'scr.' } };
  return { code: code(b.block ?? b.key), title: { uz: t(b.title) }, block: b.block, ...(b.kind ? { kind: b.kind } : {}) };
}

/** Toʻplamdan kartada yoʻq qismlar: [bosqich, tartib raqami]. */
export function setSteps(s: BrickSet, steps: Json[], forms: FormInfo[]): [Json, number][] {
  const taken = steps.map(x => String(x['code'] ?? ''));
  const out: [Json, number][] = [];
  for (const p of s.parts) {
    if ('brick' in p) {
      const b = BRICKS.find(x => x.key === p.brick)!;
      if (hasBrick(steps, b) || out.some(([x]) => (b.block ? x['block'] === b.block : !!x['select']))) continue;
      const st = brickStep(b, [...taken, ...out.map(([x]) => String(x['code']))]);
      out.push([st, b.rank]);
    } else {
      const f = forms.find(x => x.code === p.form);
      if (!f || steps.some(x => ((x['forms'] as string[] | undefined) ?? []).includes(p.form))) continue;
      out.push([brickStep(BRICKS[0]!, [...taken, ...out.map(([x]) => String(x['code']))], f), p.rank]);
    }
  }
  return out;
}

/* ───────── Oyna ───────── */

export function Dialog({ open, title, lead, onClose, children, id, foot }: { open: boolean; title: string; lead?: string; onClose: () => void; children: ReactNode; id: string; foot?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = ref.current; if (!d) return; if (open && !d.open) d.showModal(); if (!open && d.open) d.close(); }, [open]);
  return (
    <dialog ref={ref} className="lg-dlg" id={id} aria-label={title} onCancel={e => { e.preventDefault(); onClose(); }} onClick={e => { if (e.target === ref.current) onClose(); }}>
      {open && <>
        <div className="lg-dlg__head">
          <div className="stack stack--tight"><h2>{title}</h2>{lead && <p className="small muted">{lead}</p>}</div>
          <button type="button" className="btn btn--text btn--icon" aria-label={t('lg.close')} onClick={onClose}><Icon name="close" /></button>
        </div>
        <div className="lg-dlg__body">{children}</div>
        {foot && <div className="lg-dlg__foot">{foot}</div>}
      </>}
    </dialog>
  );
}

/** Gʻisht plitkasi: belgi, nomi, nima qiladi; band boʻlsa — nega. */
export function Tile({ icon, title, text, off, badge, onPick, data }: { icon: IconName; title: string; text: string; off?: string; badge?: string; onPick: () => void; data?: Record<string, string> }) {
  return (
    <button type="button" className="lg-tile" aria-disabled={off ? true : undefined} onClick={() => { if (!off) onPick(); }} {...Object.fromEntries(Object.entries(data ?? {}).map(([k, v]) => [`data-${k}`, v]))}>
      <span className="lg-tile__icon"><Icon name={icon} /></span>
      <span className="lg-tile__body"><span className="strong">{title}</span><span className="small muted">{text}</span>
        {(off || badge) && <span className="small lg-tile__note">{off ?? badge}</span>}</span>
    </button>
  );
}

/** Bosqich qoʻshish oynasi: toʻplamlar → savollar → koʻrish → qarorlar → yakun. Savolnoma kerak boʻlsa — kutubxona. */
export function StepPicker({ open, onClose, steps, forms, onAdd, onName }: {
  open: boolean; onClose: () => void; steps: Json[]; forms: FormInfo[];
  /** Bosqichlarni qoʻshish: [bosqich, joyi]. */ onAdd: (parts: [Json, number][]) => void;
  /** Boʻsh savolnoma: nomini oʻng panelda yozish (joyi bilan). */ onName: (at: number) => void;
}) {
  const [lib, setLib] = useState<Brick | null>(null);
  const [q, setQ] = useState('');
  const [pos, setPos] = useState('auto');
  useEffect(() => { if (!open) { setLib(null); setQ(''); setPos('auto'); } }, [open]);
  const at = (rank: number) => (pos === 'auto' ? placeFor(steps, rank) : Number(pos));
  const used = new Set(steps.flatMap(s => (s['forms'] as string[] | undefined) ?? []));
  const posSel = (
    <Select id="lg-pos" label={t('lg.pos')} value={pos} onChange={setPos}
      options={[{ v: 'auto', l: t('lg.pos.auto') }, ...steps.map((s, k) => ({ v: String(k), l: t('pg.before', { name: locAny(s['title'] as Text) }) })), { v: String(steps.length), l: t('pg.atEnd') }]} />);
  if (lib) {
    const query = q.trim().toLowerCase();
    const list = forms.filter(f => !f.code.startsWith('scr.') && (!query || locAny(f.title).toLowerCase().includes(query)));
    const groups: [Key, FormInfo[]][] = [['lg.lib.nurse', list.filter(f => f.code.startsWith('form.nurse.'))], ['lg.lib.doctor', list.filter(f => f.code.startsWith('form.doctor.'))],
      ['lg.lib.other', list.filter(f => !f.code.startsWith('form.nurse.') && !f.code.startsWith('form.doctor.'))]];
    return (
      <Dialog open={open} id="lg-step" onClose={onClose} title={t(lib.title)} lead={t(lib.needsForm === 'view' ? 'lg.lib.leadView' : 'lg.lib.lead')} foot={posSel}>
        <div className="row"><button type="button" className="btn btn--text" id="lg-back" onClick={() => setLib(null)}><Icon name="undo" />{t('lg.back')}</button></div>
        <label className="field" htmlFor="lg-lib-q"><span className="field__label">{t('lg.lib.search')}</span>
          <span className="search search--full"><Icon name="search" /><input className="input" id="lg-lib-q" type="search" autoComplete="off" value={q} onChange={e => setQ(e.target.value)} autoFocus /></span></label>
        {groups.filter(([, fs]) => fs.length).map(([label, fs]) => (
          <section key={label} className="stack stack--tight"><p className="label-caps">{t(label)}</p>
            <div className="lg-grid">{fs.map(f => (
              <Tile key={f.code} icon={lib.needsForm === 'view' ? 'doc' : 'list'} title={locAny(f.title) || f.code} text={t('pg.nFields', { n: f.fields })} data={{ 'lg-form': f.code }}
                off={used.has(f.code) && lib.needsForm !== 'view' ? t('lg.inCard') : undefined}
                onPick={() => onAdd([[brickStep(lib, steps.map(s => String(s['code'] ?? '')), f), at(lib.rank)]])} />))}</div>
          </section>))}
        {!list.length && <p className="muted">{t('lg.lib.none')}</p>}
      </Dialog>
    );
  }
  return (
    <Dialog open={open} id="lg-step" onClose={onClose} title={t('lg.step.title')} lead={t('lg.step.lead')} foot={posSel}>
      {BRICK_GROUPS.map(g => (
        <section key={g.v} className="stack stack--tight" data-lg-group={g.v}>
          <div><p className="label-caps">{t(g.l)}</p><p className="small muted">{t(g.lead)}</p></div>
          <div className="lg-grid">
            {g.v === 'sets' ? SETS.map(s => {
              const parts = setSteps(s, steps, forms);
              return <Tile key={s.key} icon={s.icon} title={t(s.title)} text={t(s.text)} data={{ lg: s.key }} off={parts.length ? undefined : t('lg.setFull')}
                badge={t('lg.setAdds', { n: parts.length })} onPick={() => onAdd(parts.map(([st, rank]) => [st, at(rank)]))} />;
            }) : BRICKS.filter(b => b.group === g.v).map(b => (
              <Tile key={b.key} icon={b.icon} title={t(b.title)} text={t(b.text)} data={{ lg: b.key }}
                off={hasBrick(steps, b) ? t('lg.inCard') : undefined} badge={b.kind === 'repeated' ? t('lg.repeatedOnly') : undefined}
                onPick={() => (b.needsForm ? setLib(b) : b.needsName ? onName(at(b.rank)) : onAdd([[brickStep(b, steps.map(s => String(s['code'] ?? ''))), at(b.rank)]]))} />))}
          </div>
        </section>))}
    </Dialog>
  );
}

/** Savolnoma qoʻshish oynasi (bosqich ichida): boʻsh yangi yoki kutubxonadan. */
export function FormPicker({ open, onClose, have, forms, onPick, onNew }: { open: boolean; onClose: () => void; have: string[]; forms: FormInfo[]; onPick: (code: string) => void; onNew: () => void }) {
  const [q, setQ] = useState('');
  useEffect(() => { if (!open) setQ(''); }, [open]);
  const query = q.trim().toLowerCase();
  const list = forms.filter(f => !f.code.startsWith('scr.') && (!query || locAny(f.title).toLowerCase().includes(query)));
  const groups: [Key, FormInfo[]][] = [['lg.lib.nurse', list.filter(f => f.code.startsWith('form.nurse.'))], ['lg.lib.doctor', list.filter(f => f.code.startsWith('form.doctor.'))],
    ['lg.lib.other', list.filter(f => !f.code.startsWith('form.nurse.') && !f.code.startsWith('form.doctor.'))]];
  return (
    <Dialog open={open} id="lg-form" onClose={onClose} title={t('lg.form.title')} lead={t('lg.form.lead')}>
      <div className="lg-grid"><Tile icon="edit" title={t('lg.b.formNew')} text={t('lg.form.newText')} data={{ lg: 'form-new' }} onPick={onNew} /></div>
      <label className="field" htmlFor="lg-form-q"><span className="field__label">{t('lg.lib.search')}</span>
        <span className="search search--full"><Icon name="search" /><input className="input" id="lg-form-q" type="search" autoComplete="off" value={q} onChange={e => setQ(e.target.value)} /></span></label>
      {groups.filter(([, fs]) => fs.length).map(([label, fs]) => (
        <section key={label} className="stack stack--tight"><p className="label-caps">{t(label)}</p>
          <div className="lg-grid">{fs.map(f => <Tile key={f.code} icon="list" title={locAny(f.title) || f.code} text={t('pg.nFields', { n: f.fields })} data={{ 'lg-form': f.code }}
            off={have.includes(f.code) ? t('lg.inStep') : undefined} onPick={() => onPick(f.code)} />)}</div>
        </section>))}
    </Dialog>
  );
}

/* ───────── Savol turlari ───────── */

export const FIELD_KINDS: { v: FieldType; icon: IconName; l: Key; text: Key; look: string[] }[] = [
  { v: 'yesno', icon: 'check', l: 'pg.type.yesno', text: 'lg.f.yesno', look: [] },
  { v: 'choice', icon: 'list', l: 'pg.type.choice', text: 'lg.f.choice', look: ['●', '○', '○'] },
  { v: 'multi', icon: 'list', l: 'pg.type.multi', text: 'lg.f.multi', look: ['☑', '☑', '☐'] },
  { v: 'number', icon: 'scale', l: 'pg.type.number', text: 'lg.f.number', look: ['120 mm'] },
  { v: 'text', icon: 'edit', l: 'pg.type.text', text: 'lg.f.text', look: ['Aa…'] },
  { v: 'date', icon: 'calendar', l: 'pg.type.date', text: 'lg.f.date', look: ['09.12.2026'] },
  { v: 'section', icon: 'doc', l: 'pg.type.section', text: 'lg.f.section', look: ['— —'] },
  { v: 'note', icon: 'info', l: 'pg.type.note', text: 'lg.f.note', look: ['i'] },
];

export function FieldPicker({ open, onClose, onPick, after }: { open: boolean; onClose: () => void; onPick: (type: FieldType) => void; after?: string }) {
  return (
    <Dialog open={open} id="lg-field" onClose={onClose} title={t('lg.field.title')} lead={after ? t('pg.afterField', { name: after }) : t('lg.field.lead')}>
      <div className="lg-grid">
        {FIELD_KINDS.map(k => (
          <button key={k.v} type="button" className="lg-tile" data-lg-type={k.v} onClick={() => onPick(k.v)}>
            <span className="lg-tile__icon"><Icon name={k.icon} /></span>
            <span className="lg-tile__body"><span className="strong">{t(k.l)}</span><span className="small muted">{t(k.text)}</span>
              <span className="lg-look" aria-hidden="true">{(k.v === 'yesno' ? [t('common.yes'), t('common.no')] : k.look).map((x, i) => <span key={i} className="pg-opt">{x}</span>)}</span></span>
          </button>))}
      </div>
    </Dialog>
  );
}
