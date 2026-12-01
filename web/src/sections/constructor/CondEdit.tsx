import { useState } from 'react';
import { locAny, t, type Key } from '../../i18n';
import type { Cond, Json } from '../../lib/conditions';
import type { Field as FieldDesc } from '../../lib/forms';
import { Btn, Field, Select } from '../../ui/kit';

/* «Bu savol qachon chiqadi?» — koʻrsatish sharti oddiy soʻzlar bilan: «agar [savol] [=] [javob]», «agar bemor ayol», «agar yoshi ≥ 18».
   Bir nechta shart — «hammasi bajarilsa» yoki «bittasi bajarilsa». Formatdagi murakkabroq shart (ichma-ich, «emas», «kamida N ta»)
   oʻzgartirilmaydi: matn bilan koʻrsatiladi, xohlasa — oddiysi bilan almashtiriladi. Shart koʻrinishi — server forms/engine.py bilan bir xil. */

type Src = 'field' | 'sex' | 'age' | 'pregnant';
export type Leaf = { src: Src; key: string; op: string; value: Json };
type State = { mode: 'always' } | { mode: 'if'; join: 'all' | 'any'; leaves: Leaf[] } | { mode: 'complex'; raw: Cond };

const OPS = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'filled'];
const OP_WORD: Record<string, Key> = { eq: 'cond.op.eq', ne: 'cond.op.ne', gt: 'cond.op.gt', gte: 'cond.op.gte', lt: 'cond.op.lt', lte: 'cond.op.lte', in: 'cond.op.in', contains: 'cond.op.contains', filled: 'cond.op.filled' };
const asked = (f: FieldDesc) => !['section', 'note', 'calc'].includes(f.type) && !f.retired;

function leafOf(c: Cond): Leaf | null {
  const o = c as Record<string, Json>;
  const op = Object.keys(o).find(k => OPS.includes(k));
  if (!op || Object.keys(o).length !== 2) return null;
  if (typeof o['field'] === 'string') return { src: 'field', key: o['field'] as string, op, value: o[op] ?? null };
  if (o['patient'] === 'sex' && op === 'eq') return { src: 'sex', key: 'sex', op, value: o[op] ?? null };
  if (o['patient'] === 'age') return { src: 'age', key: 'age', op, value: o[op] ?? null };
  if (o['patient'] === 'pregnant' && op === 'eq') return { src: 'pregnant', key: 'pregnant', op, value: o[op] ?? null };
  return null;
}

export function parseCond(c: Cond | undefined): State {
  if (!c) return { mode: 'always' };
  const o = c as Record<string, Json>;
  const list = (o['all'] ?? o['any']) as Cond[] | undefined;
  if (list && Object.keys(o).length === 1) {
    const leaves = list.map(leafOf);
    return leaves.every(Boolean) ? { mode: 'if', join: o['all'] ? 'all' : 'any', leaves: leaves as Leaf[] } : { mode: 'complex', raw: c };
  }
  const one = leafOf(c);
  return one ? { mode: 'if', join: 'all', leaves: [one] } : { mode: 'complex', raw: c };
}

function leafCond(l: Leaf): Cond {
  const key = l.src === 'field' ? { field: l.key } : { patient: l.src };
  return { ...key, [l.op]: l.value } as unknown as Cond;
}

export function buildCond(s: State): Cond | undefined {
  if (s.mode === 'always') return undefined;
  if (s.mode === 'complex') return s.raw;
  const ok = s.leaves.filter(l => l.key && l.value !== null && l.value !== '' && !(Array.isArray(l.value) && !l.value.length));
  if (!ok.length) return undefined;
  if (ok.length === 1) return leafCond(ok[0]!);
  return { [s.join]: ok.map(leafCond) } as unknown as Cond;
}

/** Shartning matni: «Holsizlik — Ha va yoshi 18 dan katta». */
export function condText(c: Cond | undefined, fields: FieldDesc[]): string {
  const s = parseCond(c);
  if (s.mode === 'always') return '';
  if (s.mode === 'complex') return t('cond.complex');
  const part = (l: Leaf) => {
    if (l.src === 'sex') return t(l.value === 'f' ? 'cond.sex.f' : 'cond.sex.m');
    if (l.src === 'pregnant') return t(l.value ? 'cond.pregnant' : 'cond.notPregnant');
    const f = l.src === 'field' ? fields.find(x => x.code === l.key) : undefined;
    const name = l.src === 'age' ? t('cond.age') : f ? `«${locAny(f.label)}»` : l.key;
    const word = (v: Json) => {
      if (f?.type === 'yesno') return t(v === 'yes' ? 'common.yes' : 'common.no');
      const o = f?.options?.find(x => x.code === v);
      return o ? locAny(o.label) : String(v);
    };
    if (l.op === 'filled') return `${name} ${t(l.value ? 'cond.filled' : 'cond.empty')}`;
    const val = Array.isArray(l.value) ? l.value.map(word).join(` ${t('cond.or')} `) : word(l.value);
    return `${name} ${t(OP_WORD[l.op] ?? 'cond.op.eq')} ${val}`;
  };
  return s.leaves.map(part).join(` ${t(s.join === 'all' ? 'cond.and' : 'cond.or')} `);
}

function opsFor(l: Leaf, f?: FieldDesc): string[] {
  if (l.src === 'age') return ['gte', 'gt', 'lte', 'lt', 'eq'];
  if (l.src !== 'field' || !f) return ['eq'];
  if (f.type === 'number') return ['gte', 'gt', 'lte', 'lt', 'eq'];
  if (f.type === 'multi') return ['contains'];
  if (f.type === 'choice') return ['eq', 'ne', 'in'];
  if (f.type === 'text' || f.type === 'date') return ['filled'];
  return ['eq'];
}

function defaultValue(op: string, f?: FieldDesc): Json {
  if (op === 'filled') return true;
  if (op === 'in') return [];
  if (f?.type === 'yesno') return 'yes';
  if (f?.options?.length) return f.options[0]!.code;
  return null;
}

function LeafRow({ i, l, fields, set, remove }: { i: number; l: Leaf; fields: FieldDesc[]; set: (l: Leaf) => void; remove: () => void }) {
  const f = l.src === 'field' ? fields.find(x => x.code === l.key) : undefined;
  const ops = opsFor(l, f);
  const what = l.src === 'field' ? `f:${l.key}` : l.src;
  const pickWhat = (v: string) => {
    if (v.startsWith('f:')) { const nf = fields.find(x => x.code === v.slice(2)); const op = opsFor({ src: 'field', key: v.slice(2), op: 'eq', value: null }, nf)[0]!; set({ src: 'field', key: v.slice(2), op, value: defaultValue(op, nf) }); }
    else if (v === 'sex') set({ src: 'sex', key: 'sex', op: 'eq', value: 'f' });
    else if (v === 'pregnant') set({ src: 'pregnant', key: 'pregnant', op: 'eq', value: true });
    else set({ src: 'age', key: 'age', op: 'gte', value: 18 });
  };
  const opts = f?.type === 'yesno' ? [{ v: 'yes', l: t('common.yes') }, { v: 'no', l: t('common.no') }] : (f?.options ?? []).map(o => ({ v: o.code, l: locAny(o.label) || o.code }));
  return (
    <div className="pg-cond" data-cond-row={i}>
      <Select id={`cond-${i}-what`} label={i === 0 ? t('cond.if') : t('cond.andIf')} value={what} onChange={pickWhat}
        options={[...fields.map(x => ({ v: `f:${x.code}`, l: locAny(x.label) || x.code })), { v: 'sex', l: t('cond.src.sex') }, { v: 'age', l: t('cond.src.age') }, { v: 'pregnant', l: t('cond.src.pregnant') }]} />
      {ops.length > 1 && <Select id={`cond-${i}-op`} label={t('cond.how')} value={l.op} onChange={op => set({ ...l, op, value: op === 'in' ? [] : op === l.op ? l.value : defaultValue(op, f) })} options={ops.map(o => ({ v: o, l: t(OP_WORD[o] ?? 'cond.op.eq') }))} />}
      {l.src === 'sex' ? <Select id={`cond-${i}-val`} label={t('cond.value')} value={String(l.value)} onChange={v => set({ ...l, value: v })} options={[{ v: 'f', l: t('patient.sex.f') }, { v: 'm', l: t('patient.sex.m') }]} />
        : l.src === 'pregnant' ? <Select id={`cond-${i}-val`} label={t('cond.value')} value={l.value ? 'y' : 'n'} onChange={v => set({ ...l, value: v === 'y' })} options={[{ v: 'y', l: t('cond.pregnant') }, { v: 'n', l: t('cond.notPregnant') }]} />
        : l.op === 'filled' ? <Select id={`cond-${i}-val`} label={t('cond.value')} value={l.value ? 'y' : 'n'} onChange={v => set({ ...l, value: v === 'y' })} options={[{ v: 'y', l: t('cond.filled') }, { v: 'n', l: t('cond.empty') }]} />
        : l.src === 'age' || f?.type === 'number' ? <Field id={`cond-${i}-val`} label={t('cond.value')} value={l.value == null ? '' : String(l.value)} inputMode="decimal" pattern={/^\d*[.,]?\d*$/} onChange={v => set({ ...l, value: v === '' ? null : Number(v.replace(',', '.')) })} />
        : l.op === 'in' ? <div className="stack stack--tight" role="group" aria-label={t('cond.value')}>{opts.map(o => {
            const list = Array.isArray(l.value) ? (l.value as string[]) : [];
            return <label key={o.v} className="row" htmlFor={`cond-${i}-in-${o.v}`}><input type="checkbox" id={`cond-${i}-in-${o.v}`} checked={list.includes(o.v)} onChange={e => set({ ...l, value: e.target.checked ? [...list, o.v] : list.filter(x => x !== o.v) })} /><span>{o.l}</span></label>;
          })}</div>
        : <Select id={`cond-${i}-val`} label={t('cond.value')} value={String(l.value ?? '')} onChange={v => set({ ...l, value: v })} options={opts} />}
      <Btn level="text" icon="close" id={`cond-${i}-remove`} onClick={remove}>{t('pg.remove')}</Btn>
    </div>
  );
}

/** Koʻrsatish sharti muharriri. fields — shu savolnomaning boshqa savollari (oʻzi va sarlavhalar emas). */
export function CondEdit({ value, fields, onChange }: { value: Cond | undefined; fields: FieldDesc[]; onChange: (c: Cond | undefined) => void }) {
  const [s, setS] = useState<State>(() => parseCond(value));
  const pool = fields.filter(asked);
  const update = (n: State) => { setS(n); onChange(buildCond(n)); };
  const first = (): Leaf => { const f = pool[pool.length - 1]; const l: Leaf = f ? { src: 'field', key: f.code, op: 'eq', value: null } : { src: 'sex', key: 'sex', op: 'eq', value: 'f' }; return f ? { ...l, op: opsFor(l, f)[0]!, value: defaultValue(opsFor(l, f)[0]!, f) } : l; };
  return (
    <fieldset className="stack stack--tight pg-condset" id="pg-cond">
      <legend className="label-caps">{t('cond.title')}</legend>
      <label className="row" htmlFor="cond-always"><input type="radio" name="cond-mode" id="cond-always" checked={s.mode === 'always'} onChange={() => update({ mode: 'always' })} /><span>{t('cond.always')}</span></label>
      <label className="row" htmlFor="cond-if"><input type="radio" name="cond-mode" id="cond-if" checked={s.mode !== 'always'} onChange={() => { if (s.mode === 'always') update({ mode: 'if', join: 'all', leaves: [first()] }); }} /><span>{t('cond.onlyIf')}</span></label>
      {s.mode === 'complex' && <div className="stack stack--tight"><p className="small">{t('cond.complexLead')}</p>
        <div className="row"><Btn level="secondary" id="cond-replace" onClick={() => update({ mode: 'if', join: 'all', leaves: [first()] })}>{t('cond.replace')}</Btn></div></div>}
      {s.mode === 'if' && <>
        {s.leaves.length > 1 && <Select id="cond-join" label={t('cond.join')} value={s.join} onChange={v => update({ ...s, join: v as 'all' | 'any' })} options={[{ v: 'all', l: t('cond.join.all') }, { v: 'any', l: t('cond.join.any') }]} />}
        {s.leaves.map((l, i) => <LeafRow key={i} i={i} l={l} fields={pool} set={nl => update({ ...s, leaves: s.leaves.map((x, k) => (k === i ? nl : x)) })}
          remove={() => { const leaves = s.leaves.filter((_, k) => k !== i); update(leaves.length ? { ...s, leaves } : { mode: 'always' }); }} />)}
        <div className="row"><Btn level="secondary" icon="plus" id="cond-add" onClick={() => update({ ...s, leaves: [...s.leaves, first()] })}>{t('cond.add')}</Btn></div>
        {buildCond(s) && <p className="small muted" data-cond-text>{t('cond.reads', { text: condText(buildCond(s), fields) })}</p>}
      </>}
    </fieldset>
  );
}
