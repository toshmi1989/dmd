import { useState } from 'react';
import { locAny, t, type Key } from '../../i18n';
import type { Cond, Json } from '../../lib/conditions';
import type { Field as FieldDesc } from '../../lib/forms';
import { Btn, Field, Select } from '../../ui/kit';

/* Shart muharriri oddiy soʻzlar bilan: «agar [nima] [qanday] [qiymat]». Bir nechta shart — «hammasi» yoki «bittasi».
   Nima — «manba»: savol javobi, hisoblangan qiymat (TVI), bemor (jinsi, yoshi, homiladorlik, hisobdagi tashxislar),
   visit va tahlillar (tashxislar, joriy dorilar, oxirgi tahlil natijasi). Savolnomada — shu savolnomaning savollari;
   tavsiya qoidasida — barcha savolnomalar va kontekst. Murakkabroq shart (ichma-ich, «emas», «kamida N ta») oʻzgartirilmaydi:
   matn bilan koʻrsatiladi va xohlasa oddiysi bilan almashtiriladi. Shart koʻrinishi — server forms/engine.py bilan bir xil. */

export type SrcType = 'yesno' | 'choice' | 'multi' | 'number' | 'text' | 'codes' | 'sex' | 'bool';
export type CondSource = { src: 'field' | 'calc' | 'patient'; key: string; label: string; type: SrcType; options?: { v: string; l: string }[] };
export type Leaf = { src: CondSource['src']; key: string; op: string; value: Json };
type State = { mode: 'always' } | { mode: 'if'; join: 'all' | 'any'; leaves: Leaf[]; list?: boolean } | { mode: 'complex'; raw: Cond };

const OPS = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'filled', 'prefix'];
const OP_WORD: Record<string, Key> = { eq: 'cond.op.eq', ne: 'cond.op.ne', gt: 'cond.op.gt', gte: 'cond.op.gte', lt: 'cond.op.lt', lte: 'cond.op.lte', in: 'cond.op.in', contains: 'cond.op.contains', filled: 'cond.op.filled', prefix: 'cond.op.prefix' };
const BY_TYPE: Record<SrcType, string[]> = { yesno: ['eq'], choice: ['eq', 'ne', 'in'], multi: ['contains'], number: ['gte', 'gt', 'lte', 'lt', 'eq'], text: ['filled'], codes: ['prefix'], sex: ['eq'], bool: ['eq'] };
const id = (s: { src: string; key: string }) => `${s.src}:${s.key}`;

/** Savolnoma savollaridan manbalar (kalit — savol kodi yoki «savolnoma.kod») + bemorning jinsi, yoshi va homiladorligi. */
export function fieldSources(fields: FieldDesc[], prefix = '', group = ''): CondSource[] {
  return fields.filter(f => !['section', 'note'].includes(f.type) && !f.retired).map(f => ({
    src: 'field' as const, key: prefix + f.code, label: (group ? `${group} → ` : '') + (locAny(f.label) || f.code),
    type: (f.type === 'calc' || f.type === 'date' ? (f.type === 'calc' ? 'number' : 'text') : f.type) as SrcType,
    options: f.type === 'yesno' ? [{ v: 'yes', l: t('common.yes') }, { v: 'no', l: t('common.no') }] : f.options?.map(o => ({ v: o.code, l: locAny(o.label) || o.code })),
  }));
}
export const patientSources = (): CondSource[] => [
  { src: 'patient', key: 'sex', label: t('cond.src.sex'), type: 'sex', options: [{ v: 'f', l: t('patient.sex.f') }, { v: 'm', l: t('patient.sex.m') }] },
  { src: 'patient', key: 'age', label: t('cond.src.age'), type: 'number' },
  { src: 'patient', key: 'pregnant', label: t('cond.src.pregnant'), type: 'bool' },
];

function leafOf(c: Cond): Leaf | null {
  const o = c as Record<string, Json>;
  const op = Object.keys(o).find(k => OPS.includes(k));
  const src = (['field', 'calc', 'patient'] as const).find(k => typeof o[k] === 'string');
  if (!op || !src || Object.keys(o).length !== 2) return null;
  return { src, key: o[src] as string, op, value: o[op] ?? null };
}

export function parseCond(c: Cond | undefined): State {
  if (!c) return { mode: 'always' };
  const o = c as Record<string, Json>;
  const list = (o['all'] ?? o['any']) as Cond[] | undefined;
  if (list && Object.keys(o).length === 1) {
    const leaves = list.map(leafOf);
    return leaves.every(Boolean) ? { mode: 'if', join: o['all'] ? 'all' : 'any', leaves: leaves as Leaf[], list: true } : { mode: 'complex', raw: c };
  }
  const one = leafOf(c);
  return one ? { mode: 'if', join: 'all', leaves: [one] } : { mode: 'complex', raw: c };
}

const leafCond = (l: Leaf): Cond => ({ [l.src]: l.key, [l.op]: l.value } as unknown as Cond);

export function buildCond(s: State): Cond | undefined {
  if (s.mode === 'always') return undefined;
  if (s.mode === 'complex') return s.raw;
  const ok = s.leaves.filter(l => l.key && l.value !== null && l.value !== '' && !(Array.isArray(l.value) && !l.value.length));
  if (!ok.length) return undefined;
  if (ok.length === 1 && !s.list) return leafCond(ok[0]!);     // roʻyxat koʻrinishida kelgan shart roʻyxat boʻlib qoladi
  return { [s.join]: ok.map(leafCond) } as unknown as Cond;
}

/** Roʻyxatda yoʻq manba (masalan, boshqa savolnoma maydoni) — kalit bilan, turi qiymatdan taxmin qilinadi. */
function sourceOf(l: Leaf, sources: CondSource[]): CondSource {
  const found = sources.find(s => s.src === l.src && s.key === l.key);
  if (found) return found;
  const type: SrcType = l.op === 'prefix' ? 'codes' : l.op === 'contains' ? 'multi' : l.op === 'filled' ? 'text' : typeof l.value === 'number' ? 'number' : typeof l.value === 'boolean' ? 'bool' : 'choice';
  return { src: l.src, key: l.key, label: l.key, type };
}

/** Shartning matni: «Holsizlik — Ha va yoshi ≥ 18». */
export function condText(c: Cond | undefined, sources: CondSource[]): string {
  const s = parseCond(c);
  if (s.mode === 'always') return '';
  if (s.mode === 'complex') return complexText(s.raw, sources);
  const part = (l: Leaf) => {
    const src = sourceOf(l, sources);
    if (src.type === 'sex') return t(l.value === 'f' ? 'cond.sex.f' : 'cond.sex.m');
    if (src.type === 'bool' && l.src === 'patient' && l.key === 'pregnant') return t(l.value ? 'cond.pregnant' : 'cond.notPregnant');
    const name = src.src === 'patient' && l.key === 'age' ? t('cond.age') : `«${src.label}»`;
    const word = (v: Json) => src.options?.find(o => o.v === v)?.l ?? (typeof v === 'boolean' ? t(v ? 'common.yes' : 'common.no') : String(v).replace('.', ','));
    if (l.op === 'filled') return `${name} ${t(l.value ? 'cond.filled' : 'cond.empty')}`;
    const val = Array.isArray(l.value) ? l.value.map(word).join(` ${t('cond.or')} `) : word(l.value);
    return `${name} ${t(OP_WORD[l.op] ?? 'cond.op.eq')} ${val}`;
  };
  return s.leaves.map(part).join(` ${t(s.join === 'all' ? 'cond.and' : 'cond.or')} `);
}

/** Murakkab shart matni (faqat oʻqish uchun): «kamida 2 tasi: …», «… emas», ichma-ich «va / yoki». */
function complexText(c: Cond, sources: CondSource[]): string {
  const o = c as Record<string, Json>;
  if (o['not']) return `${t('cond.not')} (${complexText(o['not'] as Cond, sources)})`;
  if (o['count']) {
    const op = Object.keys(o).find(k => k !== 'count') ?? 'gte';
    return t('cond.count', { op: t(OP_WORD[op] ?? 'cond.op.gte'), n: String(o[op]), list: (o['count'] as Cond[]).map(x => complexText(x, sources)).join('; ') });
  }
  const list = (o['all'] ?? o['any']) as Cond[] | undefined;
  if (list) return list.map(x => { const p = complexText(x, sources); return (x as Record<string, Json>)['all'] || (x as Record<string, Json>)['any'] ? `(${p})` : p; }).join(` ${t(o['all'] ? 'cond.and' : 'cond.or')} `);
  return condText(c, sources);
}

function defaultValue(op: string, src: CondSource): Json {
  if (op === 'filled') return true;
  if (op === 'in' || op === 'prefix') return [];
  if (src.type === 'bool') return true;
  if (src.options?.length) return src.options[0]!.v;
  return null;
}

function LeafRow({ i, l, sources, set, remove }: { i: number; l: Leaf; sources: CondSource[]; set: (l: Leaf) => void; remove: () => void }) {
  const src = sourceOf(l, sources);
  const list = sources.some(s => id(s) === id(src)) ? sources : [src, ...sources];
  const ops = BY_TYPE[src.type];
  const pick = (v: string) => { const n = list.find(s => id(s) === v)!; const op = BY_TYPE[n.type][0]!; set({ src: n.src, key: n.key, op, value: defaultValue(op, n) }); };
  const opts = src.options ?? [];
  return (
    <div className="pg-cond" data-cond-row={i}>
      <Select id={`cond-${i}-what`} label={i === 0 ? t('cond.if') : t('cond.andIf')} value={id(src)} onChange={pick} options={list.map(s => ({ v: id(s), l: s.label }))} />
      {ops.length > 1 && <Select id={`cond-${i}-op`} label={t('cond.how')} value={l.op} onChange={op => set({ ...l, op, value: op === l.op ? l.value : defaultValue(op, src) })} options={ops.map(o => ({ v: o, l: t(OP_WORD[o] ?? 'cond.op.eq') }))} />}
      {l.op === 'filled' || src.type === 'bool'
        ? <Select id={`cond-${i}-val`} label={t('cond.value')} value={l.value ? 'y' : 'n'} onChange={v => set({ ...l, value: v === 'y' })}
            options={l.op === 'filled' ? [{ v: 'y', l: t('cond.filled') }, { v: 'n', l: t('cond.empty') }] : l.key === 'pregnant' ? [{ v: 'y', l: t('cond.pregnant') }, { v: 'n', l: t('cond.notPregnant') }] : [{ v: 'y', l: t('common.yes') }, { v: 'n', l: t('common.no') }]} />
        : src.type === 'number'
          ? <Field id={`cond-${i}-val`} label={t('cond.value')} value={l.value == null ? '' : String(l.value).replace('.', ',')} inputMode="decimal" pattern={/^-?\d*[.,]?\d*$/} onChange={v => set({ ...l, value: v === '' || v === '-' ? null : Number(v.replace(',', '.')) })} />
          : src.type === 'codes'
            ? <Field id={`cond-${i}-val`} label={t('cond.codes')} hint={t('cond.codesHint')} value={Array.isArray(l.value) ? (l.value as string[]).join(', ') : String(l.value ?? '')} mono
                onChange={v => set({ ...l, value: v.toUpperCase().split(/[,\s]+/).filter(Boolean) })} />
            : l.op === 'in'
              ? <div className="stack stack--tight" role="group" aria-label={t('cond.value')}>{opts.map(o => {
                  const cur = Array.isArray(l.value) ? (l.value as string[]) : [];
                  return <label key={o.v} className="row" htmlFor={`cond-${i}-in-${o.v}`}><input type="checkbox" id={`cond-${i}-in-${o.v}`} checked={cur.includes(o.v)} onChange={e => set({ ...l, value: e.target.checked ? [...cur, o.v] : cur.filter(x => x !== o.v) })} /><span>{o.l}</span></label>;
                })}</div>
              : opts.length
                ? <Select id={`cond-${i}-val`} label={t('cond.value')} value={String(l.value ?? '')} onChange={v => set({ ...l, value: v })} options={opts} />
                : <Field id={`cond-${i}-val`} label={t('cond.value')} value={String(l.value ?? '')} onChange={v => set({ ...l, value: v })} />}
      <Btn level="text" icon="close" id={`cond-${i}-remove`} onClick={remove}>{t('pg.remove')}</Btn>
    </div>
  );
}

/** Shart muharriri. required — shartsiz boʻlmaydi (tavsiya qoidasi): «doim» varianti chiqmaydi. */
export function CondEdit({ value, sources, onChange, required, title }: { value: Cond | undefined; sources: CondSource[]; onChange: (c: Cond | undefined) => void; required?: boolean; title?: string }) {
  const first = (): Leaf => { const f = sources[0]!; const op = BY_TYPE[f.type][0]!; return { src: f.src, key: f.key, op, value: defaultValue(op, f) }; };
  const [s, setS] = useState<State>(() => { const p = parseCond(value); return required && p.mode === 'always' ? { mode: 'if', join: 'all', leaves: sources.length ? [first()] : [] } : p; });
  const update = (n: State) => { setS(n); onChange(buildCond(n)); };
  return (
    <fieldset className="stack stack--tight pg-condset" id="pg-cond">
      <legend className="label-caps">{title ?? t('cond.title')}</legend>
      {!required && <>
        <label className="row" htmlFor="cond-always"><input type="radio" name="cond-mode" id="cond-always" checked={s.mode === 'always'} onChange={() => update({ mode: 'always' })} /><span>{t('cond.always')}</span></label>
        <label className="row" htmlFor="cond-if"><input type="radio" name="cond-mode" id="cond-if" checked={s.mode !== 'always'} onChange={() => { if (s.mode === 'always') update({ mode: 'if', join: 'all', leaves: [first()] }); }} /><span>{t('cond.onlyIf')}</span></label>
      </>}
      {s.mode === 'complex' && <div className="stack stack--tight"><p className="small">{t('cond.complexLead')}</p><p className="small muted mono">{JSON.stringify(s.raw)}</p>
        <div className="row"><Btn level="secondary" id="cond-replace" onClick={() => update({ mode: 'if', join: 'all', leaves: [first()] })}>{t('cond.replace')}</Btn></div></div>}
      {s.mode === 'if' && <>
        {s.leaves.length > 1 && <Select id="cond-join" label={t('cond.join')} value={s.join} onChange={v => update({ ...s, join: v as 'all' | 'any' })} options={[{ v: 'all', l: t('cond.join.all') }, { v: 'any', l: t('cond.join.any') }]} />}
        {s.leaves.map((l, i) => <LeafRow key={i} i={i} l={l} sources={sources} set={nl => update({ ...s, leaves: s.leaves.map((x, k) => (k === i ? nl : x)) })}
          remove={() => { const leaves = s.leaves.filter((_, k) => k !== i); update(leaves.length || required ? { ...s, leaves } : { mode: 'always' }); }} />)}
        <div className="row"><Btn level="secondary" icon="plus" id="cond-add" onClick={() => update({ ...s, leaves: [...s.leaves, first()] })}>{t('cond.add')}</Btn></div>
        {buildCond(s) && <p className="small muted" data-cond-text>{t('cond.reads', { text: condText(buildCond(s), sources) })}</p>}
      </>}
    </fieldset>
  );
}
