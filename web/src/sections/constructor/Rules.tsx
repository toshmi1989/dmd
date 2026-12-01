import { useQuery } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { locAny, t, type Key } from '../../i18n';
import { get } from '../../lib/api';
import { evaluate, type Cond, type Values } from '../../lib/conditions';
import type { CnPackageFull } from '../../lib/constructor';
import type { FormDesc, Text } from '../../lib/forms';
import type { DescriptionRow } from '../../lib/types';
import { Icon } from '../../ui/Icon';
import { Btn, Field, Note, Select, Skeleton, Status, Tag } from '../../ui/kit';
import { CondEdit, condText, fieldSources, patientSources, type CondSource } from './CondEdit';
import { makeCode, PublishBar, Texts, useContents, useEdit } from './Pages';

/* Konstruktor — «Tavsiya qoidalari»: shifokorga nima taklif qilinadi (tashxis, dori va dozasi, tekshiruv, yoʻllanma, oʻqitish) va nima uchun.
   Har bir qoida oddiy soʻzlar bilan oʻqiladi: «Agar … → taklif: … · asos: protokol, 45-bet». Bosilsa — oʻng tomonda tahrirlash:
   shart (istalgan savol javobi, tashxislar, joriy dorilar, tahlil natijalari, bemor), taklif, sabab matni, manba sahifasi, holati.
   Qoidaning misollari shu yerda darhol tekshiriladi; eʼlon oldidan server ham tekshiradi. Kodlar oʻzi tuziladi. */

type Json = Record<string, unknown>;
type Item = { kind: 'dx' | 'rx' | 'lab' | 'fd' | 'referral' | 'education'; code: string; dose?: string; freq?: number; days?: number; mode?: string };
type Rule = { code: string; version: number; title?: Text; when: Cond; then: Json[]; explain?: Text; refs?: { src: string; page?: number }[]; basis?: { state?: string; note?: string; act?: string; ref?: string }; tests?: { given: Values; patient?: Values; expect: boolean }[]; grounds?: unknown[] };
type Dict = { items: Json[]; sources?: Json[]; groups?: Json[] };

const GROUPS: { k: string; l: Key; kinds: string[] }[] = [
  { k: 'rx', l: 'rl.g.rx', kinds: ['rx'] }, { k: 'dx', l: 'rl.g.dx', kinds: ['dx'] }, { k: 'orders', l: 'rl.g.orders', kinds: ['lab', 'fd', 'referral'] },
  { k: 'edu', l: 'rl.g.edu', kinds: ['education'] }, { k: 'other', l: 'rl.g.other', kinds: [] },
];
const KIND: Record<Item['kind'], Key> = { dx: 'rl.k.dx', rx: 'rl.k.rx', lab: 'rl.k.lab', fd: 'rl.k.fd', referral: 'rl.k.referral', education: 'rl.k.education' };
const STATES: { v: string; l: Key }[] = [{ v: 'by_act', l: 'cn.basis.by_act' }, { v: 'institution_decision', l: 'cn.basis.institution_decision' }, { v: 'undetermined', l: 'cn.basis.undetermined' }];
const MODES: { v: string; l: Key }[] = [{ v: 'start', l: 'rx.mode.start' }, { v: 'add', l: 'rx.mode.add' }, { v: 'continue', l: 'rx.mode.continue' }];

/** Qoidaning «then» qismidan takliflar roʻyxati (tashxis, dori, tekshiruv, yoʻllanma, oʻqitish mavzusi). */
function itemsOf(r: Rule): Item[] {
  const out: Item[] = [];
  for (const act of r.then ?? []) {
    for (const s of (act['suggest'] as Json[] | undefined) ?? []) {
      const [k, v] = Object.entries(s)[0] ?? [];
      if (k === 'rx' && v && typeof v === 'object') { const x = v as Json; out.push({ kind: 'rx', code: String(x['code']), dose: x['dose'] as string, freq: x['freq'] as number, days: x['days'] as number, mode: (x['mode'] as string) ?? 'start' }); }
      else if (k) out.push({ kind: (['dx', 'lab', 'fd', 'referral'].includes(k) ? k : 'lab') as Item['kind'], code: String(v) });
    }
    for (const e of (act['education'] as string[] | undefined) ?? []) out.push({ kind: 'education', code: e });
  }
  return out;
}

/** Takliflarni qoidaning «then» qismiga qaytarish; boshqa harakatlar (ogohlantirish, «tavsiya etilmaydi») saqlanadi. */
function thenOf(items: Item[], old: Json[]): Json[] {
  const rest = old.map(a => { const x = { ...a }; delete x['suggest']; delete x['education']; return x; }).filter(a => Object.keys(a).length);
  const suggest = items.filter(i => i.kind !== 'education').map(i => i.kind === 'rx'
    ? { rx: { code: i.code, ...(i.dose ? { dose: i.dose } : {}), ...(i.freq !== undefined ? { freq: i.freq } : {}), ...(i.days !== undefined ? { days: i.days } : {}), ...(i.mode && i.mode !== 'start' ? { mode: i.mode } : {}) } }
    : { [i.kind]: i.code });
  const edu = items.filter(i => i.kind === 'education').map(i => i.code);
  return [...(suggest.length ? [{ suggest }] : []), ...(edu.length ? [{ education: edu }] : []), ...rest];
}

const warnOf = (r: Rule): Text | undefined => r.then?.find(a => a['warn'])?.['warn'] as Text | undefined;

function useDict(code: string) {
  return useQuery({ queryKey: ['cn', 'desc', code], queryFn: () => get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(code)}`).then(r => r.content), staleTime: 300_000 }).data as Dict | undefined;
}

export function Rules({ working, ensure, openHistory }: { working: string | null; ensure: () => Promise<string>; openHistory: () => void }) {
  const rows = useQuery({ queryKey: ['cn', 'rows', 'rule'], queryFn: () => get<(DescriptionRow & { title?: Text })[]>('/api/descriptions?kind=rule') });
  const formRows = useQuery({ queryKey: ['cn', 'rows', 'form'], queryFn: () => get<(DescriptionRow & { title?: Text })[]>('/api/descriptions?kind=form'), staleTime: 300_000 });
  const pkg = useQuery({ queryKey: ['cn', 'pkg', working], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
  const newCodes = (pkg.data?.state === 'draft' ? pkg.data.drafts : []).map(d => d.code).filter(c => c.startsWith('rule.') && !(rows.data ?? []).some(r => r.code === c));
  const codes = [...(rows.data ?? []).map(r => r.code), ...newCodes];
  const contents = useContents(codes, working);
  const forms = useContents((formRows.data ?? []).map(r => r.code), working);
  const { run, busy, err } = useEdit(ensure);
  const [sel, setSel] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [group, setGroup] = useState('all');
  const icd = useDict('dict.icd10'), inn = useDict('dict.inn'), orders = useDict('dict.orders'), spec = useDict('dict.specialists'), edu = useDict('dict.education'), lab = useDict('dict.lab.catalog'), protos = useDict('dict.protocols');
  const changes = pkg.data?.state === 'draft' ? pkg.data.drafts.length : 0;

  const names = useMemo(() => {
    const m = new Map<string, string>();
    for (const i of icd?.items ?? []) m.set(`dx:${i['code']}`, `${i['code']} ${locAny(i['title'] as Text)}`);
    for (const i of inn?.items ?? []) m.set(`rx:${i['code']}`, `${i['latin']} (${locAny(i['title'] as Text)})`);
    for (const i of orders?.items ?? []) { m.set(`lab:${i['code']}`, locAny(i['title'] as Text)); m.set(`fd:${i['code']}`, locAny(i['title'] as Text)); }
    for (const i of spec?.items ?? []) m.set(`referral:${i['code']}`, locAny(i['title'] as Text));
    for (const i of edu?.items ?? []) m.set(`education:${i['code']}`, locAny(i['title'] as Text));
    return m;
  }, [icd, inn, orders, spec, edu]);
  const itemName = (i: Item) => (names.get(`${i.kind}:${i.code}`) ?? i.code) + (i.kind === 'rx' && i.dose ? ` ${i.dose}` : '');

  /* Shart manbalari: barcha savolnomalar savollari, TVI, bemor, tashxislar, joriy dorilar, tahlil natijalari. */
  const sources = useMemo<CondSource[]>(() => {
    const out: CondSource[] = [];
    out.push({ src: 'field', key: 'ctx.dx', label: t('rl.src.dx'), type: 'codes' }, { src: 'field', key: 'ctx.dx_visit', label: t('rl.src.dxVisit'), type: 'codes' },
      { src: 'patient', key: 'chronic', label: t('rl.src.chronic'), type: 'codes' }, ...patientSources(), { src: 'calc', key: 'bmi', label: t('rl.src.bmi'), type: 'number' }, { src: 'calc', key: 'pack_years', label: t('rl.src.packYears'), type: 'number' });
    for (const g of inn?.groups ?? []) out.push({ src: 'field', key: `ctx.rx_group.${g['code']}`, label: t('rl.src.rxGroup', { group: locAny(g['title'] as Text) }), type: 'number' });
    out.push({ src: 'field', key: 'ctx.rx', label: t('rl.src.rx'), type: 'multi', options: (inn?.items ?? []).map(i => ({ v: String(i['code']), l: String(i['latin']) })) });
    for (const r of formRows.data ?? []) {
      const f = forms[r.code] as unknown as FormDesc | undefined;
      if (f) out.push(...fieldSources(f.fields, `${r.code}.`, locAny(f.title)));
    }
    for (const test of lab?.items ?? []) for (const p of (test['params'] as Json[] | undefined) ?? []) {
      const name = `${locAny(test['title'] as Text)} → ${locAny(p['title'] as Text)}`;
      out.push({ src: 'field', key: `lab.${test['code']}.${p['code']}`, label: t('rl.src.lab', { name }), type: 'number' },
        { src: 'field', key: `lab.${test['code']}.${p['code']}.days`, label: t('rl.src.labDays', { name }), type: 'number' });
    }
    return out;
  }, [inn, lab, forms, formRows.data]);

  if (rows.isPending) return <Skeleton rows={6} />;
  const rules = codes.map(c => contents[c] as Rule | undefined).filter((r): r is Rule => !!r);
  const groupOf = (r: Rule) => { const ks = itemsOf(r).map(i => i.kind); return GROUPS.find(g => g.kinds.some(k => ks.includes(k as Item['kind'])))?.k ?? 'other'; };
  const query = q.trim().toLowerCase();
  const shown = rules.filter(r => (group === 'all' || groupOf(r) === group)
    && (!query || [locAny(r.title), locAny(r.explain), ...itemsOf(r).map(itemName)].join(' ').toLowerCase().includes(query)));
  const current = sel === 'new' ? null : rules.find(r => r.code === sel);

  return (
    <div className="stack" id="rules">
      <PublishBar working={working} changes={changes} openHistory={openHistory} />
      {err && <Note kind="danger" title={err} />}
      <p className="muted">{t('rl.lead')}</p>
      <div className="row">
        <span className="search grow"><Icon name="search" /><input className="input" id="rl-search" type="search" placeholder={t('rl.search')} aria-label={t('rl.search')} value={q} onChange={e => setQ(e.target.value)} /></span>
        <Btn level="primary" icon="plus" id="rl-new" onClick={() => setSel('new')}>{t('rl.new')}</Btn>
      </div>
      <div className="row" role="tablist" aria-label={t('rl.groups')}>
        {[{ k: 'all', l: 'rl.g.all' as Key }, ...GROUPS].map(g => <button key={g.k} type="button" className="chip" aria-pressed={group === g.k} data-rl-group={g.k} onClick={() => setGroup(g.k)}>{t(g.l)} · {g.k === 'all' ? rules.length : rules.filter(r => groupOf(r) === g.k).length}</button>)}
      </div>
      <div className="pg">
        <ul className="plain-list stack stack--tight" id="rl-list">
          {shown.map(r => {
            const items = itemsOf(r);
            return (
              <li key={r.code}>
                <div role="button" tabIndex={0} className="pick card stack stack--tight rl-card" aria-pressed={sel === r.code} data-rule={r.code}
                  onClick={() => setSel(r.code)} onKeyDown={e => { if (e.key === 'Enter') setSel(r.code); }}>
                  <span className="row row--between"><span className="strong">{locAny(r.title) || r.code}</span>
                    <span className="row">{r.refs?.length ? <Tag kind="info" icon="doc">{t('rl.byProtocol')}</Tag> : <Tag>{t('why.generalShort')}</Tag>}
                      {(pkg.data?.state === 'draft' && pkg.data.drafts.some(d => d.code === r.code)) && <Status kind="warn">{t('map.changed')}</Status>}</span></span>
                  <span className="small"><span className="muted">{t('rl.if')}</span> {condText(r.when, sources) || '—'}</span>
                  {items.length > 0 && <span className="small"><span className="muted">{t('rl.then')}</span> {items.map(i => `${t(KIND[i.kind])}: ${itemName(i)}`).join('; ')}</span>}
                  {warnOf(r) && <span className="small"><span className="muted">{t('rl.warn')}</span> {locAny(warnOf(r))}</span>}
                </div>
              </li>);
          })}
          {!shown.length && <li className="muted">{t('rl.none')}</li>}
        </ul>
        <aside className="pg-edit card stack" id="rl-edit" aria-label={t('pg.edit')}>
          {sel === 'new'
            ? <RuleEdit key="new" rule={null} sources={sources} names={names} itemName={itemName} dicts={{ icd, inn, orders, spec, edu, protos }} run={run} busy={busy} taken={codes} onCreated={c => setSel(c)} />
            : current
              ? <RuleEdit key={`${current.code}:${current.version}:${JSON.stringify(current).length}`} rule={current} sources={sources} names={names} itemName={itemName} dicts={{ icd, inn, orders, spec, edu, protos }} run={run} busy={busy} taken={codes} onCreated={c => setSel(c)} />
              : <div className="stack stack--tight"><p className="strong">{t('pg.edit')}</p><p className="muted">{t('rl.pick')}</p></div>}
        </aside>
      </div>
    </div>
  );
}

type Dicts = { icd?: Dict; inn?: Dict; orders?: Dict; spec?: Dict; edu?: Dict; protos?: Dict };

function AddItem({ dicts, onAdd }: { dicts: Dicts; onAdd: (i: Item) => void }) {
  const [kind, setKind] = useState<Item['kind']>('rx');
  const [code, setCode] = useState('');
  const [q, setQ] = useState('');
  const drug = (dicts.inn?.items ?? []).find(i => i['code'] === code);
  const [dose, setDose] = useState('');
  const [freq, setFreq] = useState('1');
  const [days, setDays] = useState('0');
  const [mode, setMode] = useState('start');
  const list: { v: string; l: string }[] = kind === 'dx'
    ? (dicts.icd?.items ?? []).filter(i => !q || `${i['code']} ${locAny(i['title'] as Text)}`.toLowerCase().includes(q.toLowerCase())).slice(0, 60).map(i => ({ v: String(i['code']), l: `${i['code']} ${locAny(i['title'] as Text)}` }))
    : kind === 'rx' ? (dicts.inn?.items ?? []).map(i => ({ v: String(i['code']), l: `${i['latin']} (${locAny(i['title'] as Text)})` }))
    : kind === 'referral' ? (dicts.spec?.items ?? []).map(i => ({ v: String(i['code']), l: locAny(i['title'] as Text) }))
    : kind === 'education' ? (dicts.edu?.items ?? []).map(i => ({ v: String(i['code']), l: locAny(i['title'] as Text) }))
    : (dicts.orders?.items ?? []).filter(i => i['group'] === kind).map(i => ({ v: String(i['code']), l: locAny(i['title'] as Text) }));
  const pickDrug = (c: string) => { setCode(c); const d = (dicts.inn?.items ?? []).find(i => i['code'] === c); setDose(((d?.['doses'] as string[] | undefined) ?? [])[0] ?? ''); setFreq(String(d?.['freq_per_day'] ?? 1)); setDays(String(d?.['days'] ?? 0)); };
  return (
    <div className="stack stack--tight pg-option" id="rl-add-item">
      <Select id="rl-item-kind" label={t('rl.item.kind')} value={kind} onChange={v => { setKind(v as Item['kind']); setCode(''); }} options={(Object.keys(KIND) as Item['kind'][]).map(k => ({ v: k, l: t(KIND[k]) }))} />
      {kind === 'dx' && <Field id="rl-item-q" label={t('rl.item.find')} value={q} onChange={setQ} />}
      <Select id="rl-item-code" label={t('rl.item.what')} value={code} onChange={v => (kind === 'rx' ? pickDrug(v) : setCode(v))} options={[{ v: '', l: '—' }, ...list]} />
      {kind === 'rx' && drug && <>
        <Select id="rl-item-dose" label={t('rx.dose')} value={dose} onChange={setDose} options={((drug['doses'] as string[]) ?? []).map(d => ({ v: d, l: d }))} />
        <div className="row">
          <Field id="rl-item-freq" label={t('rl.item.freq')} value={freq} inputMode="numeric" pattern={/^\d?$/} onChange={setFreq} />
          <Field id="rl-item-days" label={t('rl.item.days')} value={days} inputMode="numeric" pattern={/^\d{0,3}$/} onChange={setDays} />
        </div>
        <Select id="rl-item-mode" label={t('rl.item.mode')} value={mode} onChange={setMode} options={MODES.map(m => ({ v: m.v, l: t(m.l) }))} />
      </>}
      <div className="row"><Btn level="secondary" icon="plus" id="rl-item-add" why={code ? [] : [t('rl.item.what')]} whyLead={t('common.because')}
        onClick={() => { onAdd(kind === 'rx' ? { kind, code, dose, freq: Number(freq || 0), days: Number(days || 0), mode } : { kind, code }); setCode(''); setQ(''); }}>{t('rl.item.add')}</Btn></div>
    </div>
  );
}

function RuleEdit({ rule, sources, itemName, dicts, run, busy, taken, onCreated }: {
  rule: Rule | null; sources: CondSource[]; names: Map<string, string>; itemName: (i: Item) => string; dicts: Dicts;
  run: (code: string, fn: (c: Json) => void, create?: Json) => Promise<unknown>; busy: boolean; taken: string[]; onCreated: (code: string) => void;
}) {
  const [title, setTitle] = useState<Text>(rule?.title ?? {});
  const [when, setWhen] = useState<Cond | undefined>(rule?.when);
  const [items, setItems] = useState<Item[]>(rule ? itemsOf(rule) : []);
  const [explain, setExplain] = useState<Text>(rule?.explain ?? {});
  const [refs, setRefs] = useState(rule?.refs ?? []);
  const [state, setState] = useState(rule?.basis?.state ?? 'institution_decision');
  const [note, setNote] = useState(rule?.basis?.note ?? (rule ? '' : t('pg.basisNote')));
  const [act, setAct] = useState(rule?.basis?.act ?? '');
  const [ref, setRef] = useState(rule?.basis?.ref ?? '');
  const [tests, setTests] = useState(rule?.tests ?? []);
  const [warn, setWarn] = useState<Text>(rule ? (warnOf(rule) ?? {}) : {});
  const sourcesList = (dicts.protos?.sources ?? []) as Json[];
  const results = tests.map(x => { try { return when ? evaluate(when, x.given, x.patient ?? null) === x.expect : false; } catch { return false; } });
  const failing = results.filter(ok => !ok).length;
  const basisWhy = state === 'institution_decision' && !note.trim() ? t('rl.why.note') : state === 'by_act' && !act.trim() && !ref.trim() ? t('rl.why.act') : '';
  const ready = !!when && (items.length > 0 || !!(warn.uz ?? '').trim()) && !!(title.uz ?? '').trim() && !basisWhy;
  const save = () => {
    const apply = (c: Json) => {
      c['title'] = title; c['when'] = when; c['then'] = thenOf(items, ((c['then'] as Json[] | undefined) ?? []).map(a => { const x = { ...a }; delete x['warn']; return x; }));
      if ((warn.uz ?? '').trim()) (c['then'] as Json[]).push({ warn });
      if ((explain.uz ?? '').trim()) c['explain'] = explain; else delete c['explain'];
      if (refs.length) c['refs'] = refs.filter(r => r.src); else delete c['refs'];
      c['basis'] = { ...((c['basis'] as Json | undefined) ?? {}), state, note, ...(act.trim() ? { act } : {}), ...(ref.trim() ? { ref } : {}) };
      c['tests'] = tests;
    };
    if (rule) void run(rule.code, apply);
    else {
      const code = `rule.tv.${makeCode(title.uz ?? '', taken.map(c => c.split('.').slice(2).join('.')))}`;
      const create: Json = { code, version: 1, when: {}, then: [] };
      void run(code, apply, create).then(() => onCreated(code));
    }
  };
  return (
    <div className="stack" data-rl-edit={rule?.code ?? 'new'}>
      <div className="stack stack--tight"><span className="label-caps">{t(rule ? 'rl.edit' : 'rl.new')}</span><h2>{locAny(title) || t('rl.new')}</h2></div>
      <Texts id="rl-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <CondEdit value={when} sources={sources} onChange={setWhen} required title={t('rl.whenTitle')} />
      <fieldset className="stack stack--tight pg-condset" id="rl-items">
        <legend className="label-caps">{t('rl.thenTitle')}</legend>
        {!items.length && <p className="small muted">{t('rl.noItems')}</p>}
        {items.map((i, k) => (
          <div key={`${i.kind}${i.code}${k}`} className="row row--between" data-rl-item={`${i.kind}:${i.code}`}>
            <span className="stack stack--tight"><span className="small muted">{t(KIND[i.kind])}{i.kind === 'rx' && i.mode ? ` · ${t(MODES.find(m => m.v === i.mode)?.l ?? 'rx.mode.start')}` : ''}</span>
              <span>{itemName(i)}{i.kind === 'rx' ? ` · ${i.freq ? t('rx.freq', { n: i.freq }) : t('rx.freq.asNeeded')} · ${i.days ? t('rx.days', { n: i.days }) : t('rx.days.long')}` : ''}</span></span>
            <Btn level="text" icon="close" onClick={() => setItems(items.filter((_, x) => x !== k))}>{t('pg.remove')}</Btn>
          </div>))}
        <AddItem dicts={dicts} onAdd={i => setItems([...items.filter(x => !(x.kind === i.kind && x.code === i.code)), i])} />
      </fieldset>
      <Texts id="rl-explain" label={t('rl.explain')} value={explain} onChange={setExplain} />
      <p className="small muted">{t('rl.explainHint')}</p>
      <Texts id="rl-warn" label={t('rl.warnText')} value={warn} onChange={setWarn} />
      <fieldset className="stack stack--tight pg-condset" id="rl-refs">
        <legend className="label-caps">{t('rl.refs')}</legend>
        {refs.map((r, k) => (
          <div key={k} className="row" data-rl-ref={k}>
            <Select id={`rl-ref-${k}-src`} label={t('rl.ref.doc')} value={r.src} onChange={v => setRefs(refs.map((x, i) => (i === k ? { ...x, src: v } : x)))} options={[{ v: '', l: '—' }, ...sourcesList.map(s => ({ v: String(s['code']), l: locAny(s['title'] as Text) }))]} />
            <Field id={`rl-ref-${k}-page`} label={t('rl.ref.page')} value={r.page ? String(r.page) : ''} inputMode="numeric" pattern={/^\d{0,4}$/} onChange={v => setRefs(refs.map((x, i) => (i === k ? { ...x, page: v ? Number(v) : undefined } : x)))} />
            <Btn level="text" icon="close" onClick={() => setRefs(refs.filter((_, i) => i !== k))}>{t('pg.remove')}</Btn>
          </div>))}
        {!refs.length && <p className="small muted">{t('rl.noRefs')}</p>}
        <div className="row"><Btn level="secondary" icon="plus" id="rl-ref-add" onClick={() => setRefs([...refs, { src: String(sourcesList[0]?.['code'] ?? ''), page: undefined }])}>{t('rl.ref.add')}</Btn></div>
      </fieldset>
      <Select id="rl-state" label={t('rl.state')} value={state} onChange={setState} options={STATES.map(s => ({ v: s.v, l: t(s.l) }))} />
      {state === 'by_act' && <><Field id="rl-act" label={t('cn.basis.act')} value={act} onChange={setAct} /><Field id="rl-ref" label={t('cn.basis.ref')} value={ref} onChange={setRef} /></>}
      <Field id="rl-note" label={t('cn.basis.note')} hint={state === 'institution_decision' ? t('rl.noteHint') : undefined} value={note} onChange={setNote} />
      {tests.length > 0 && (
        <fieldset className="stack stack--tight pg-condset" id="rl-tests">
          <legend className="label-caps">{t('rl.tests', { n: tests.length })}</legend>
          <p className="small muted">{t('rl.testsLead')}</p>
          {tests.map((x, k) => (
            <div key={k} className="row row--between" data-rl-test={k} data-ok={results[k] ? 'yes' : 'no'}>
              <span className="small"><Status kind={results[k] ? 'ok' : 'danger'}>{results[k] ? t('rl.test.ok') : t('rl.test.fail')}</Status> {t(x.expect ? 'rl.test.fires' : 'rl.test.silent')}: {Object.entries(x.given).map(([k2, v]) => `${sources.find(s => s.key === k2)?.label ?? k2} = ${JSON.stringify(v)}`).concat(Object.entries(x.patient ?? {}).map(([k2, v]) => `${k2} = ${JSON.stringify(v)}`)).join('; ')}</span>
              <Btn level="text" icon="close" onClick={() => setTests(tests.filter((_, i) => i !== k))}>{t('pg.remove')}</Btn>
            </div>))}
          {failing > 0 && <Note kind="warn" title={t('rl.testsFail', { n: failing })} />}
        </fieldset>)}
      <div className="row"><Btn level="primary" id="rl-save" icon="check" busy={busy} why={ready ? [] : [basisWhy || t('rl.notReady')]} whyLead={t('common.because')} onClick={save}>{t('pg.save')}</Btn></div>
      {rule && <p className="small muted tech mono">{rule.code}</p>}
      {state !== 'by_act' && <p className="small muted">{t('rl.draftNote')}</p>}
    </div>
  );
}

export const ruleHelpers = { itemsOf, thenOf };
