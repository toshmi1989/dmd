import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { Fragment, useEffect, useMemo, useState } from 'react';
import { loc, t, type Key } from '../i18n';
import { errorText, get, post } from '../lib/api';
import { fmtDateTime, fmtRate } from '../lib/format';
import { useDebounced } from '../lib/motion';
import { forget, recall, remember } from '../lib/storage';
import type { DescriptionDetail, DescriptionRow, NormChange, NormCheck, NormPost, NormSet, Norms as Content, NormsOut, NodeTypes, Rounding, Rule, Workplace } from '../lib/types';
import { Btn, Confirm, Empty, ErrorNote, Field, Note, Select, Skeleton, Status, Tag, Tick } from '../ui/kit';
import { useToast } from '../ui/toast';
import { normText } from './Structure';
import { useTypes } from './shared';

/* Shtat meʼyorlari tahrirchisi (TZ 5.4, 6.2.3) — Platforma administratori uchun.
   Qoralama brauzerda yashaydi; nashr qilinmaguncha ishlab turgan tizimda hech narsa oʻzgarmaydi.
   Tekshiruv, oʻzgarishlar roʻyxati va sinov hisobi — serverda (/api/staff/norms/check): hisob qoidalari mijozda takrorlanmaydi. */

const DRAFT_KEY = 'dmd.norms.draft';
type Stored = { base: number; content: Content };

type ParamKind = 'num' | 'text' | 'bool' | 'posts';
type Param = { key: keyof Rule; kind: ParamKind; label: Key };
const P = (key: keyof Rule, kind: ParamKind, label: Key): Param => ({ key, kind, label });
const MIN = P('min', 'num', 'norms.p.min'), MAX = P('max', 'num', 'norms.p.max'), IF_POP = P('if_population_gt', 'num', 'norms.p.ifPopulationGt');
/** Qoida turi → faqat shu turga kerak parametrlar (server/dmd/modules/staff/norms.py dagi roʻyxat boʻyicha). */
const RULES: { type: string; label: Key; params: Param[] }[] = [
  { type: 'per_institution', label: 'norms.type.per_institution', params: [P('n', 'num', 'norms.p.n')] },
  { type: 'per_population', label: 'norms.type.per_population', params: [P('per', 'num', 'norms.p.per'), P('with_attached', 'bool', 'norms.p.withAttached'), MIN, MAX, IF_POP] },
  { type: 'fixed', label: 'norms.type.fixed', params: [P('n', 'num', 'norms.p.n'), IF_POP, P('if_building', 'bool', 'norms.p.ifBuilding')] },
  { type: 'per_equipped_room', label: 'norms.type.per_equipped_room', params: [P('equipment', 'text', 'norms.p.equipment'), MAX, P('per_population', 'num', 'norms.p.perPopulation')] },
  { type: 'per_beds', label: 'norms.type.per_beds', params: [P('profile', 'text', 'norms.p.profile'), P('per', 'num', 'norms.p.perBeds'), P('more_than', 'num', 'norms.p.moreThan'), P('n', 'num', 'norms.p.nIfMore')] },
  { type: 'per_area', label: 'norms.type.per_area', params: [P('per_m2', 'num', 'norms.p.perM2')] },
  { type: 'per_10000', label: 'norms.type.per_10000', params: [P('rate', 'num', 'norms.p.rate'), MIN] },
  { type: 'by_doctor_rate', label: 'norms.type.by_doctor_rate', params: [P('of', 'posts', 'norms.p.of')] },
  { type: 'round_the_clock', label: 'norms.type.round_the_clock', params: [P('rates', 'num', 'norms.p.rates')] },
  { type: 'manual', label: 'norms.type.manual', params: [] },
];
const KIND_KEY: Record<NormChange['kind'], Key> = { added: 'norms.change.added', removed: 'norms.change.removed', changed: 'norms.change.changed' };
const KIND_TAG: Record<NormChange['kind'], 'ok' | 'danger' | 'info'> = { added: 'ok', removed: 'danger', changed: 'info' };

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
/** Tarkib boʻyicha tenglik (kalitlar tartibi ahamiyatsiz). */
function same(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a), kb = Object.keys(b);
  return ka.length === kb.length && ka.every(k => same((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k]));
}
/** Qoralama va amaldagi versiya farqi — serverdagi norms_diff bilan bir xil tartibda (server javobi kelguncha va xato paytida koʻrsatiladi). */
function localDiff(old: Content, next: Content): NormChange[] {
  const out: NormChange[] = [];
  for (const key of ['rounding', 'team']) if (!same(old[key], next[key])) out.push({ set: null, post: key, kind: 'changed' });
  for (const name of [...new Set([...Object.keys(old.sets), ...Object.keys(next.sets)])].sort()) {
    const a = new Map((old.sets[name]?.posts ?? []).map(p => [p.post, p])), b = new Map((next.sets[name]?.posts ?? []).map(p => [p.post, p]));
    for (const k of b.keys()) if (!a.has(k)) out.push({ set: name, post: k, kind: 'added' });
    for (const k of a.keys()) if (!b.has(k)) out.push({ set: name, post: k, kind: 'removed' });
    for (const [k, p] of b) { const o = a.get(k); if (o && !same(o, p)) out.push({ set: name, post: k, kind: 'changed', from: o.rule, to: p.rule }); }
    if (old.sets[name] && next.sets[name] && old.sets[name].rounding !== next.sets[name].rounding) out.push({ set: name, post: 'rounding', kind: 'changed' });
  }
  return out;
}

function loadDraft(): Stored | null {
  try {
    const raw = recall(DRAFT_KEY);
    const d = raw ? (JSON.parse(raw) as Stored) : null;
    return d && typeof d.base === 'number' && d.content && typeof d.content.sets === 'object' ? d : null;
  } catch { return null; }
}

/** Server xatosi qayerga tegishli: toʻplam va lavozim (matndagi «…» yoki sets/<toʻplam>/posts/<tartib> yoʻli boʻyicha). */
type Placed = { text: string; set: string | null; index: number | null };
function placeErrors(errors: string[], content: Content): Placed[] {
  return errors.map(text => {
    const path = /^sets\/([^/:]+)(?:\/posts\/(\d+))?/.exec(text);
    if (path) return { text, set: path[1] ?? null, index: path[2] != null ? Number(path[2]) : null };
    const quoted = [...text.matchAll(/«([^»]*)»/g)].map(m => m[1] ?? '');
    const set = quoted[0] != null && content.sets[quoted[0]] ? quoted[0] : null;
    const index = set && quoted[1] != null ? content.sets[set]!.posts.findIndex(p => p.post === quoted[1]) : -1;
    return { text, set, index: index >= 0 ? index : null };
  });
}
function Technical({ items }: { items: Placed[] }) {
  if (!items.length) return null;
  return (
    <div className="stack stack--tight" role="alert" data-norm-error>
      <p><Status kind="danger">{t('norms.err.line')}</Status></p>
      {items.map((e, i) => <p key={i} className="small muted">{t('norms.err.technical')} <code className="mono wrap">{e.text}</code></p>)}
    </div>
  );
}

const roundingText = (name: string, r: Rounding | undefined) =>
  !r ? name : r.mode === 'threshold' ? t('norms.rounding.threshold', { name, n: fmtRate(r.threshold ?? 0) }) : t('norms.rounding.step', { name, n: fmtRate(r.step ?? 0) });

/** Son maydoni: boʻsh qiymat parametrni olib tashlaydi; harf kiritib boʻlmaydi. */
function Num({ id, label, value, onChange }: { id: string; label: string; value: number | undefined; onChange: (v: number | undefined) => void }) {
  const [text, setText] = useState(value == null ? '' : String(value).replace('.', ','));
  const parsed = text === '' ? undefined : Number(text.replace(',', '.'));
  useEffect(() => { if (value !== parsed && !(value == null && Number.isNaN(parsed))) setText(value == null ? '' : String(value).replace('.', ',')); }, [value]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <label className="field" htmlFor={id}>
      <span className="field__label">{label}</span>
      <input className="input input--rate" id={id} inputMode="decimal" autoComplete="off" value={text}
        onChange={e => {
          const v = e.target.value;
          if (!/^\d{0,7}([.,]\d{0,3})?$/.test(v)) return;
          setText(v);
          const n = v === '' ? undefined : Number(v.replace(',', '.'));
          onChange(n != null && Number.isNaN(n) ? undefined : n);
        }} />
    </label>
  );
}

function PostEditor({ p, others, roles, onChange }: { p: NormPost; others: NormPost[]; roles: { v: string; l: string }[]; onChange: (fn: (x: NormPost) => void) => void }) {
  const spec = RULES.find(r => r.type === p.rule.type);
  const setRule = (key: keyof Rule, v: unknown) => onChange(x => {
    const rule = x.rule as Record<string, unknown>;
    if (v === undefined || v === '' || v === false || (Array.isArray(v) && !v.length)) delete rule[key]; else rule[key] = v;
  });
  const setText = (key: 'basis' | 'note' | 'role', v: string) => onChange(x => { if (v) x[key] = v; else delete x[key]; });
  return (
    <div className="stack enter" data-editor>
      <div className="fields">
        <Field id="post-code" label={t('norms.f.code')} hint={t('norms.f.codeHint')} value={p.post} pattern={/^([a-z][a-z0-9_]*)?$/} mono onChange={v => onChange(x => { x.post = v; })} autoFocus={!p.post} />
        <div className="grow"><Field id="post-title-uz" label={t('norms.f.titleUz')} value={p.title.uz ?? ''} onChange={v => onChange(x => { x.title = { ...x.title, uz: v }; })} /></div>
        <div className="grow"><Field id="post-title-ru" label={t('norms.f.titleRu')} value={p.title.ru ?? ''} onChange={v => onChange(x => { x.title = { ...x.title, ru: v }; })} /></div>
      </div>
      <div className="fields">
        <Select id="post-role" label={t('norms.f.role')} value={p.role ?? ''} onChange={v => setText('role', v)}
          options={[{ v: '', l: t('norms.f.noRole') }, ...roles, ...(p.role && !roles.some(r => r.v === p.role) ? [{ v: p.role, l: p.role }] : [])]} />
        <Select id="rule-type" label={t('norms.f.ruleType')} value={p.rule.type}
          options={RULES.map(r => ({ v: r.type, l: t(r.label) }))}
          onChange={v => onChange(x => {
            // Tur almashganda eski turning parametrlari olib tashlanadi: yashirin qolgan qiymat hisobga taʼsir qilmasin.
            x.rule = { type: v };
          })} />
      </div>
      {spec && spec.params.length > 0 && (
        <div className="fields" role="group" aria-label={t('norms.f.params')}>
          {spec.params.map(q => {
            const id = `rule-${q.key}`, v = p.rule[q.key];
            if (q.kind === 'num') return <Num key={q.key} id={id} label={t(q.label)} value={typeof v === 'number' ? v : undefined} onChange={n => setRule(q.key, n)} />;
            if (q.kind === 'text') return <Field key={q.key} id={id} label={t(q.label)} value={typeof v === 'string' ? v : ''} pattern={/^[a-z0-9_]*$/} mono onChange={s => setRule(q.key, s)} />;
            if (q.kind === 'bool') return (
              <label key={q.key} className="row field--action" htmlFor={id}>
                <span className="check"><input type="checkbox" id={id} checked={v === true} onChange={e => setRule(q.key, e.target.checked)} /></span><span>{t(q.label)}</span>
              </label>
            );
            const chosen = Array.isArray(v) ? v : [];
            return (
              <fieldset key={q.key} className="field plain-fieldset">
                <legend className="field__label">{t(q.label)}</legend>
                {!others.length && <span className="field__hint">{t('norms.p.ofEmpty')}</span>}
                <span className="row">
                  {others.filter(o => o.post).map(o => (
                    <label key={o.post} className="row" htmlFor={`${id}-${o.post}`}>
                      <span className="check"><input type="checkbox" id={`${id}-${o.post}`} checked={chosen.includes(o.post)}
                        onChange={e => setRule('of', e.target.checked ? [...chosen, o.post] : chosen.filter(c => c !== o.post))} /></span>
                      <span>{loc(o.title) || o.post}</span>
                    </label>
                  ))}
                </span>
              </fieldset>
            );
          })}
        </div>
      )}
      {p.rule.type === 'per_beds' && <p className="small muted">{t('norms.p.bedsHint')}</p>}
      <div className="fields">
        <div className="grow"><Field id="post-basis" label={t('norms.f.basis')} hint={t('common.optional')} value={p.basis ?? ''} onChange={v => setText('basis', v)} /></div>
        <div className="grow"><Field id="post-note" label={t('norms.f.note')} hint={t('common.optional')} value={p.note ?? ''} onChange={v => setText('note', v)} /></div>
      </div>
    </div>
  );
}

type Sample = { population: string; attached: string; area: string; rented: boolean; equipment: Record<string, string>; beds: Record<string, string> };
const EMPTY_SAMPLE: Sample = { population: '', attached: '', area: '', rented: false, equipment: {}, beds: {} };
const INT = /^\d{0,7}$/;
function sampleParams(s: Sample) {
  const nums = (o: Record<string, string>) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== '').map(([k, v]) => [k, Number(v)]));
  return { population: Number(s.population || 0), attached_population: Number(s.attached || 0), area_m2: Number(s.area || 0), rented: s.rented, equipment: nums(s.equipment), beds: nums(s.beds) };
}

export function Norms(_: { wp: Workplace }) {
  const qc = useQueryClient();
  const toast = useToast();
  const types = useTypes();
  const norms = useQuery({ queryKey: ['norms'], queryFn: () => get<NormsOut>('/api/staff/norms') });
  const roleList = useQuery({ queryKey: ['descriptions', 'kind', 'role'], queryFn: () => get<DescriptionRow[]>('/api/descriptions?kind=role'), staleTime: Infinity });
  // Rollar roʻyxati faqat kodlarni beradi; nomi uchun har bir rol tavsifi alohida oʻqiladi.
  const roleTitles = useQueries({ queries: (roleList.data ?? []).map(r => ({ queryKey: ['descriptions', r.code, null], queryFn: () => get<DescriptionDetail>(`/api/descriptions/${encodeURIComponent(r.code)}`), staleTime: Infinity })) });
  const roles = (roleList.data ?? []).map((r, i) => {
    const title = loc((roleTitles[i]?.data?.content as { title?: { uz?: string } } | undefined)?.title);
    return { v: r.code, l: title ? `${title} (${r.code})` : r.code };
  });

  const [stored, setStored] = useState<Stored | null>(loadDraft);
  const [selected, setSelected] = useState<string | null>(null);
  const [openRow, setOpenRow] = useState<number | null>(null);
  const [newRounding, setNewRounding] = useState('');
  const [samples, setSamples] = useState<Record<string, Sample>>({});
  const [basis, setBasis] = useState('');
  const [published, setPublished] = useState<number | null>(null);
  const [rollback, setRollback] = useState<number | null>(null);
  const [reason, setReason] = useState('');

  const live = norms.data?.content;
  const draft = stored && live && !same(stored.content, live) ? stored.content : null;
  const working = draft ?? live;
  useEffect(() => { if (stored) remember(DRAFT_KEY, JSON.stringify(stored)); else forget(DRAFT_KEY); }, [stored]);

  function edit(fn: (c: Content) => void) {
    if (!live || !working) return;
    const next = clone(working);
    fn(next);
    setPublished(null);
    setStored(same(next, live) ? null : { base: stored?.base ?? live.version, content: next });
  }
  const typeCodes = useMemo(() => Object.keys(types.data ?? {}), [types.data]);
  useEffect(() => { if (!selected && working) setSelected(typeCodes.find(c => working.sets[c]) ?? typeCodes[0] ?? null); }, [selected, working, typeCodes]);

  const set: NormSet | undefined = selected ? working?.sets[selected] : undefined;
  const sample = (selected && samples[selected]) || EMPTY_SAMPLE;
  const setSample = (fn: (s: Sample) => Sample) => { if (selected) setSamples(all => ({ ...all, [selected]: fn(all[selected] ?? EMPTY_SAMPLE) })); };
  const equipment = [...new Set((set?.posts ?? []).map(p => p.rule.equipment).filter((x): x is string => !!x))];
  const profiles = [...new Set((set?.posts ?? []).filter(p => p.rule.type === 'per_beds').map(p => p.rule.profile || 'total'))];

  const request = useDebounced(working ? JSON.stringify({ content: working, sample: set && selected ? { node_type: selected, params: sampleParams(sample) } : undefined }) : '');
  const check = useQuery({ queryKey: ['norms', 'check', request], queryFn: () => post<NormCheck>('/api/staff/norms/check', JSON.parse(request)), enabled: !!request, placeholderData: prev => prev });
  const settled = !check.isPlaceholderData && !check.isFetching && !!check.data;

  const publish = useMutation({
    mutationFn: () => post<{ version: number }>('/api/staff/norms/publish', { content: working, comment: basis.trim() }),
    onSuccess: async r => { setStored(null); setBasis(''); setOpenRow(null); await qc.invalidateQueries({ queryKey: ['norms'] }); await qc.invalidateQueries({ queryKey: ['staff'] }); setPublished(r.version); },
  });
  const back = useMutation({
    mutationFn: (version: number) => post<{ version: number }>('/api/staff/norms/rollback', { version, comment: reason.trim() }),
    onSuccess: async r => { setRollback(null); setReason(''); await qc.invalidateQueries({ queryKey: ['norms'] }); await qc.invalidateQueries({ queryKey: ['staff'] }); setPublished(r.version); },
  });

  const title = <h1>{t('screen.norms')}</h1>;
  if (norms.isPending || types.isPending) return <>{title}<Skeleton rows={6} /></>;
  if (norms.isError) return <>{title}<ErrorNote error={norms.error} retry={() => void norms.refetch()} /></>;
  if (types.isError) return <>{title}<ErrorNote error={types.error} retry={() => void types.refetch()} /></>;
  if (!live || !working) return <>{title}<Skeleton rows={6} /></>;

  const typeTitle = (code: string) => loc((types.data as NodeTypes)[code]?.title) || code;
  const diff = draft ? localDiff(live, draft) : [];
  const changes = settled && !check.data.errors.length ? check.data.changes : diff;
  const placed = placeErrors(check.data?.errors ?? [], working);
  const general = placed.filter(e => e.set == null || !working.sets[e.set]);
  const nextVersion = check.data?.next_version ?? live.version + 1;
  const stale = !!draft && stored != null && stored.base !== live.version;
  const postTitle = (setName: string | null, code: string) => {
    const p = (setName && (working.sets[setName]?.posts.find(x => x.post === code) ?? live.sets[setName]?.posts.find(x => x.post === code))) || undefined;
    return p ? loc(p.title) || code : code;
  };
  const why = [
    !draft && t('norms.why.noChanges'),
    !!draft && !!check.data?.errors.length && t('norms.why.errors', { n: check.data.errors.length }),
    !!draft && check.isError && t('norms.why.checkFailed'),
    !!draft && !check.isError && !settled && t('norms.why.checking'),
    !basis.trim() && t('norms.why.basis'),
  ].filter((x): x is string => !!x);
  const roundings = Object.keys(working.rounding);
  const preview = settled ? check.data.preview : null;
  const before = new Map((preview?.before.rows ?? []).map(r => [r.post, r.rates]));
  const rate = (v: number | null | undefined) => (v == null ? '—' : fmtRate(v));

  return (
    <>{title}
      <Note kind="info" title={t('norms.note.title')} text={t('norms.note.text')} />
      {draft && (
        <div className="row row--between card enter" id="draft-line">
          <p className="strong">{t('norms.draft', { n: diff.length })}</p>
          <Confirm level="secondary" icon="undo" label={t('norms.discard')} question={t('norms.discardQuestion')} yes={t('norms.discardYes')} onYes={() => { setStored(null); setOpenRow(null); }} />
        </div>
      )}
      {stale && <Note kind="warn" title={t('norms.stale.title', { n: stored.base })} text={t('norms.stale.text')} />}

      <div className="cols cols--tree">
        <nav className="card stack" aria-label={t('norms.sets')}>
          <p className="label-caps">{t('norms.sets')}</p>
          <ul className="plain-list tree">
            {typeCodes.map(code => {
              const s = working.sets[code];
              return (
                <li key={code}>
                  <button type="button" className="tree__two" data-set={code} aria-current={code === selected ? 'true' : undefined} onClick={() => { setSelected(code); setOpenRow(null); }}>
                    <span className="grow">{typeTitle(code)}</span>
                    <span className="small muted">{s ? t('norms.set.count', { n: s.posts.length }) : t('norms.set.none')}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="stack stack--loose" id="norms-detail">
          {selected && !set && (
            <>
              <h2>{typeTitle(selected)}</h2>
              <Empty icon="scale" title={t('norms.set.emptyTitle', { type: typeTitle(selected) })} text={t('norms.set.emptyText')}>
                <div className="row row--top">
                  <Select id="set-rounding" label={t('norms.rounding')} value={newRounding || roundings[0] || ''} onChange={setNewRounding} options={roundings.map(r => ({ v: r, l: roundingText(r, working.rounding[r]) }))} />
                  <div className="field--action"><Btn level="secondary" icon="plus" id="set-add" onClick={() => edit(c => { c.sets[selected] = { rounding: newRounding || roundings[0] || '', posts: [] }; })}>{t('norms.set.add')}</Btn></div>
                </div>
              </Empty>
            </>
          )}
          {selected && set && (
            <>
              <div className="row row--between">
                <h2>{typeTitle(selected)}</h2>
                <Select id="set-rounding" label={t('norms.rounding')} value={set.rounding} onChange={v => edit(c => { c.sets[selected]!.rounding = v; })}
                  options={[...roundings, ...(roundings.includes(set.rounding) ? [] : [set.rounding])].map(r => ({ v: r, l: roundingText(r, working.rounding[r]) }))} />
              </div>
              <Technical items={placed.filter(e => e.set === selected && e.index == null)} />
              {!set.posts.length
                ? <Empty icon="users" title={t('norms.posts.emptyTitle')} text={t('norms.posts.emptyText')} />
                : <div className="scroll-x"><table className="table" id="norms-table">
                    <thead><tr><th>{t('norms.f.code')}</th><th>{t('staff.col.post')}</th><th>{t('staff.col.norm')}</th><th>{t('norms.f.role')}</th><th /></tr></thead>
                    <tbody>{set.posts.map((p, i) => {
                      const errs = placed.filter(e => e.set === selected && e.index === i);
                      return (
                        <Fragment key={i}>
                          <tr data-post={p.post} data-selected={openRow === i ? 'true' : undefined}>
                            <td><code className="mono">{p.post || '—'}</code></td>
                            <td>{loc(p.title) || '—'}{p.title.ru ? <span className="small muted"> · {p.title.ru}</span> : null}</td>
                            <td className="muted">{normText(p.rule)}</td>
                            <td className="muted small">{roles.find(r => r.v === p.role)?.l ?? p.role ?? t('norms.f.noRole')}</td>
                            <td className="n nowrap">
                              {errs.length > 0 && openRow !== i && <Status kind="danger">{t('norms.err.tag')}</Status>}
                              <Btn level="text" icon="edit" onClick={() => setOpenRow(openRow === i ? null : i)}>{openRow === i ? t('norms.row.close') : t('norms.row.edit')}</Btn>
                              <Btn level="text" icon="close" onClick={() => {
                                // Olib tashlash nashrgacha qaytariladi: xabar ichida «Bekor qilish».
                                const removed = clone(p);
                                edit(c => { c.sets[selected]!.posts.splice(i, 1); });
                                setOpenRow(null);
                                toast(t('norms.row.removed', { post: loc(p.title) || p.post }), () => setStored(cur => {
                                  const base = clone(cur?.content ?? live);
                                  if (!base.sets[selected]) return cur;
                                  base.sets[selected].posts.splice(Math.min(i, base.sets[selected].posts.length), 0, removed);
                                  return same(base, live) ? null : { base: cur?.base ?? live.version, content: base };
                                }));
                              }}>{t('norms.row.remove')}</Btn>
                            </td>
                          </tr>
                          {openRow === i && (
                            <tr><td colSpan={5}>
                              <PostEditor p={p} others={set.posts.filter((_, j) => j !== i)} roles={roles} onChange={fn => edit(c => { const x = c.sets[selected]?.posts[i]; if (x) fn(x); })} />
                              <Technical items={errs} />
                            </td></tr>
                          )}
                        </Fragment>
                      );
                    })}</tbody>
                  </table></div>}
              <div className="row"><Btn level="secondary" icon="plus" id="post-add" onClick={() => { edit(c => { c.sets[selected]!.posts.push({ post: '', title: { uz: '', ru: '' }, rule: { type: 'per_institution', n: 1 } }); }); setOpenRow(set.posts.length); }}>{t('norms.row.add')}</Btn></div>

              <section className="card stack" aria-label={t('norms.sample.title')}>
                <div className="stack stack--tight"><h2>{t('norms.sample.title')}</h2><p className="muted">{t('norms.sample.lead')}</p></div>
                <div className="fields">
                  <Field id="sample-population" label={t('staff.pop')} value={sample.population} pattern={INT} inputMode="numeric" onChange={v => setSample(s => ({ ...s, population: v }))} />
                  <Field id="sample-attached" label={t('norms.sample.attached')} value={sample.attached} pattern={INT} inputMode="numeric" onChange={v => setSample(s => ({ ...s, attached: v }))} />
                  <Field id="sample-area" label={t('norms.sample.area')} value={sample.area} pattern={INT} inputMode="numeric" onChange={v => setSample(s => ({ ...s, area: v }))} />
                  {equipment.map(e => <Field key={e} id={`sample-equipment-${e}`} label={t('norms.sample.equipment', { what: e })} value={sample.equipment[e] ?? ''} pattern={INT} inputMode="numeric" onChange={v => setSample(s => ({ ...s, equipment: { ...s.equipment, [e]: v } }))} />)}
                  {profiles.map(b => <Field key={b} id={`sample-beds-${b}`} label={t('norms.sample.beds', { what: b })} value={sample.beds[b] ?? ''} pattern={INT} inputMode="numeric" onChange={v => setSample(s => ({ ...s, beds: { ...s.beds, [b]: v } }))} />)}
                  <label className="row field--action" htmlFor="sample-rented">
                    <span className="check"><input type="checkbox" id="sample-rented" checked={sample.rented} onChange={e => setSample(s => ({ ...s, rented: e.target.checked }))} /></span><span>{t('norms.sample.rented')}</span>
                  </label>
                </div>
                {check.isError ? <ErrorNote error={check.error} retry={() => void check.refetch()} />
                  : !check.data ? <Skeleton rows={2} />
                  : check.data.errors.length ? <p className="muted">{t('norms.sample.blocked')}</p>
                  : !preview ? <Skeleton rows={2} />
                  : <div className="scroll-x"><table className="table" id="preview">
                      <thead><tr><th>{t('staff.col.post')}</th><th className="n">{t('norms.sample.before')}</th><th className="n">{t('norms.sample.after')}</th></tr></thead>
                      <tbody>{preview.after.rows.map(r => {
                        const was = preview.before.supported && before.has(r.post) ? before.get(r.post) : undefined;
                        const changed = was !== r.rates;
                        return (
                          <tr key={r.post} data-post={r.post} data-changed={changed ? 'true' : undefined}>
                            <td>{loc(r.title) || r.post}</td>
                            <td className="n muted">{was === undefined ? t('norms.sample.absent') : rate(was)}</td>
                            <td className="n">{changed ? <mark className="changed"><b>{rate(r.rates)}</b></mark> : rate(r.rates)}</td>
                          </tr>
                        );
                      })}</tbody>
                    </table></div>}
              </section>
            </>
          )}
        </div>
      </div>

      <section className="card stack" aria-label={t('norms.publish.title')}>
        <h2>{t('norms.publish.title')}</h2>
        <Technical items={general} />
        {draft && placed.length > general.length && <p className="muted">{t('norms.err.elsewhere', { n: placed.length - general.length })}
          {' '}{[...new Set(placed.filter(e => e.set && working.sets[e.set]).map(e => typeTitle(e.set!)))].join(', ')}</p>}
        {!draft ? <p className="muted">{t('norms.changes.none')}</p> : (
          <ul className="plain-list stack stack--tight" id="norms-changes">
            {changes.map((c, i) => (
              <li key={i} className="row">
                <Tag kind={KIND_TAG[c.kind]}>{t(KIND_KEY[c.kind])}</Tag>
                <span>{c.set == null ? t(c.post === 'team' ? 'norms.change.team' : 'norms.change.rounding')
                  : c.post === 'rounding' && c.kind === 'changed' && !c.from ? `${typeTitle(c.set)}: ${t('norms.change.setRounding')}`
                  : `${typeTitle(c.set)}: ${postTitle(c.set, c.post)}`}</span>
                {c.from && c.to && !same(c.from, c.to) && <span className="small muted">{normText(c.from)} → {normText(c.to)}</span>}
              </li>
            ))}
          </ul>
        )}
        <Field id="norms-basis" label={t('norms.publish.basis')} hint={t('norms.publish.basisHint')} value={basis} onChange={setBasis} />
        {publish.isError && <Note kind="danger" title={errorText(publish.error)} />}
        <div className="row row--top">
          <Btn level="primary" id="primary" icon="check" busy={publish.isPending} why={why} whyLead={t('common.because')} onClick={() => publish.mutate()}>{t('norms.publish.go', { n: nextVersion })}</Btn>
          {published != null && !draft && <Tick><span id="norms-published">{t('norms.publish.done', { n: published })}</span></Tick>}
        </div>
      </section>

      <section className="stack" aria-label={t('norms.history')}>
        <h2>{t('norms.history')}</h2>
        <ul className="plain-list stack stack--tight" id="norms-history">
          {norms.data.history.map(h => {
            const from = /^rollback:(\d+)$/.exec(h.source ?? '')?.[1];
            return (
              <li key={h.version} className="card stack" data-version={h.version}>
                <div className="row row--between">
                  <span className="row">
                    <span className="strong">{t('desc.version', { n: h.version })}</span>
                    <span className="muted small">{fmtDateTime(h.published_at)} · {h.author ? h.author.display_name || h.author.login : t('audit.system')}{from ? ` · ${t('norms.history.rollback', { n: from })}` : ''}</span>
                  </span>
                  {h.version === live.version ? <Status kind="ok">{t('desc.status.published')}</Status>
                    : rollback !== h.version && <Btn level="text" icon="undo" onClick={() => { setRollback(h.version); setReason(''); back.reset(); }}>{t('norms.history.back')}</Btn>}
                </div>
                {rollback === h.version && (
                  <div className="stack enter" role="group" aria-label={t('norms.history.back')}>
                    <p>{t('norms.history.question', { n: h.version, next: live.version + 1 })}</p>
                    <Field id="rollback-reason" label={t('norms.history.reason')} value={reason} onChange={setReason} autoFocus />
                    {back.isError && <Note kind="danger" title={errorText(back.error)} />}
                    <div className="row row--top">
                      <Btn level="danger" id="rollback-yes" busy={back.isPending} why={reason.trim() ? [] : [t('norms.history.reason')]} onClick={() => back.mutate(h.version)}>{t('norms.history.yes', { n: h.version })}</Btn>
                      <Btn level="text" onClick={() => setRollback(null)}>{t('common.back')}</Btn>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}
