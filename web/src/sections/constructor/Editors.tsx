import { useState } from 'react';
import { loc, t } from '../../i18n';
import { importCsv, toCsv, type DictRow } from '../../lib/csv';
import { Btn, Field, Note, Select } from '../../ui/kit';

/* Tavsif muharrirlari: shakl (savollar), maʼlumotnoma (qatorlar va parametrlar), boshqalar — JSON. Hammasi qoralamani oʻzgartiradi; saqlash va tekshirish paketda. */

type Json = Record<string, unknown>;
type Text = { ru?: string; uz?: string };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const num = (v: string): number | undefined => { const n = Number(v.replace(',', '.')); return v.trim() === '' || Number.isNaN(n) ? undefined : n; };

function TextPair({ id, label, value, onChange }: { id: string; label: string; value: Text; onChange: (v: Text) => void }) {
  return (
    <div className="stack stack--tight" data-text-pair={id}>
      <Field id={`${id}-ru`} label={`${label} (ru)`} value={value.ru ?? ''} onChange={v => onChange({ ...value, ru: v })} />
      <Field id={`${id}-uz`} label={`${label} (uz)`} value={value.uz ?? ''} onChange={v => onChange({ ...value, uz: v })} />
    </div>
  );
}

type Option = { code: string; label: Text; level?: string };
type FieldDesc = { code: string; type: string; label: Text; required?: boolean; retired?: boolean; unit?: string; min?: number; max?: number; normal?: string; options?: Option[] } & Json;
const TYPES = ['text', 'number', 'yesno', 'choice', 'multi', 'date'];

export function FormEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const fields = content['fields'] as FieldDesc[];
  const [sel, setSel] = useState(fields.find(f => f.type !== 'section')?.code ?? fields[0]?.code ?? '');
  const [nf, setNf] = useState({ code: '', type: 'text', ru: '', uz: '' });
  const [no, setNo] = useState({ code: '', ru: '', uz: '' });
  const f = fields.find(x => x.code === sel);
  const edit = (patch: Partial<FieldDesc>) => { const c = clone(content); const t0 = (c['fields'] as FieldDesc[]).find(x => x.code === sel)!; Object.assign(t0, patch); for (const k of Object.keys(patch)) if ((patch as Json)[k] === undefined) delete t0[k]; onChange(c); };
  const addField = () => { const c = clone(content); (c['fields'] as FieldDesc[]).push({ code: nf.code, type: nf.type, label: { ru: nf.ru, uz: nf.uz }, required: false, ...(nf.type === 'choice' || nf.type === 'multi' ? { options: [] } : {}) }); onChange(c); setSel(nf.code); setNf({ code: '', type: 'text', ru: '', uz: '' }); };
  const addOption = () => edit({ options: [...(f?.options ?? []), { code: no.code, label: { ru: no.ru, uz: no.uz } }] });
  return (
    <div className="cols cols--tree" data-form-editor>
      <ul className="plain-list card card--list" aria-label={t('cn.field.label')}>
        {fields.filter(x => x.type !== 'section' && x.type !== 'note').slice(0, 400).map(x => (
          <li key={x.code}><button type="button" className="list-row" aria-current={x.code === sel ? 'true' : undefined} data-field-pick={x.code} onClick={() => setSel(x.code)}><span className="grow small"><code className="mono">{x.code}</code> {loc(x.label)}</span></button></li>
        ))}
      </ul>
      <div className="stack">
        {f && f.type !== 'section' && f.type !== 'note' ? (
          <section className="card stack" data-field-edit={f.code}>
            <h3><code className="mono">{f.code}</code> · {f.type}</h3>
            <TextPair id="fe-label" label={t('cn.field.label')} value={f.label ?? {}} onChange={v => edit({ label: v })} />
            <label className="row" htmlFor="fe-retired"><input type="checkbox" id="fe-retired" checked={!!f.retired} onChange={e => edit({ retired: e.target.checked || undefined })} /><span>{t('cn.field.retired')}</span></label>
            {f.retired && <p className="small muted">{t('cn.field.retired.hint')}</p>}
            {f.type !== 'calc' && <label className="row" htmlFor="fe-req"><input type="checkbox" id="fe-req" checked={!!f.required} onChange={e => edit({ required: e.target.checked })} /><span>{t('cn.field.required')}</span></label>}
            {f.type === 'number' && <div className="row">
              <Field id="fe-unit" label={t('cn.field.unit')} value={f.unit ?? ''} onChange={v => edit({ unit: v || undefined })} />
              <Field id="fe-min" label={t('cn.field.min')} value={f.min === undefined ? '' : String(f.min)} onChange={v => edit({ min: num(v) })} inputMode="decimal" />
              <Field id="fe-max" label={t('cn.field.max')} value={f.max === undefined ? '' : String(f.max)} onChange={v => edit({ max: num(v) })} inputMode="decimal" /></div>}
            {(f.type === 'choice' || f.type === 'multi') && <div className="stack stack--tight" data-options>
              <p className="label-caps">{t('cn.field.options')}</p>
              {(f.options ?? []).map((o, i) => (
                <div key={o.code} className="stack stack--tight" data-option={o.code}><code className="mono small">{o.code}</code>
                  <TextPair id={`fe-opt-${i}`} label={t('cn.field.label')} value={o.label} onChange={v => edit({ options: (f.options ?? []).map((x, j) => (j === i ? { ...x, label: v } : x)) })} /></div>
              ))}
              <div className="row"><Field id="fe-no-code" label={t('cn.field.code')} value={no.code} onChange={v => setNo({ ...no, code: v })} mono /><Field id="fe-no-ru" label="ru" value={no.ru} onChange={v => setNo({ ...no, ru: v })} /><Field id="fe-no-uz" label="uz" value={no.uz} onChange={v => setNo({ ...no, uz: v })} />
                <Btn level="secondary" icon="plus" why={no.code && no.ru && no.uz ? [] : [t('cn.field.code')]} whyLead={t('common.because')} onClick={() => { addOption(); setNo({ code: '', ru: '', uz: '' }); }}>{t('cn.field.newOption')}</Btn></div>
              {f.type === 'choice' && <Select id="fe-normal" label={t('cn.field.normal')} value={f.normal ?? ''} onChange={v => edit({ normal: v || undefined })} options={[{ v: '', l: '—' }, ...(f.options ?? []).map(o => ({ v: o.code, l: loc(o.label) }))]} />}
            </div>}
          </section>
        ) : null}
        <section className="card stack stack--tight" data-field-new>
          <p className="label-caps">{t('cn.field.new')}</p>
          <div className="row"><Field id="nf-code" label={t('cn.field.code')} value={nf.code} onChange={v => setNf({ ...nf, code: v })} mono />
            <Select id="nf-type" label={t('cn.field.type')} value={nf.type} onChange={v => setNf({ ...nf, type: v })} options={TYPES.map(x => ({ v: x, l: x }))} /></div>
          <div className="row"><Field id="nf-ru" label="ru" value={nf.ru} onChange={v => setNf({ ...nf, ru: v })} /><Field id="nf-uz" label="uz" value={nf.uz} onChange={v => setNf({ ...nf, uz: v })} /></div>
          <Btn level="secondary" icon="plus" why={nf.code && nf.ru && nf.uz && !fields.some(x => x.code === nf.code) ? [] : [t('cn.field.code')]} whyLead={t('common.because')} onClick={addField}>{t('cn.field.new')}</Btn>
          <p className="small muted">{t('cn.field.noDelete')}</p>
        </section>
      </div>
    </div>
  );
}

type Row = Json & { code: string; title?: Text };
export function DictEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const scalars = Object.entries(content).filter(([k, v]) => !['code', 'version', 'title', 'basis'].includes(k) && ['string', 'number', 'boolean'].includes(typeof v));
  const lists = Object.entries(content).filter(([, v]) => Array.isArray(v) && v.length && typeof v[0] === 'object' && v[0] !== null && 'code' in (v[0] as object)) as [string, Row[]][];
  const [csvMsg, setCsvMsg] = useState<Record<string, string>>({});
  const exportCsv = (key: string, rows: Row[]) => { const url = URL.createObjectURL(new Blob([`\uFEFF${toCsv(rows as DictRow[])}`], { type: 'text/csv' })); const a = document.createElement('a'); a.href = url; a.download = `${String(content['code'])}.${key}.csv`; a.click(); URL.revokeObjectURL(url); };
  const importFile = async (key: string, rows: Row[], file: File | undefined) => { if (!file) return; const r = importCsv(await file.text(), rows as DictRow[]); if (r.errors.length && r.updated + r.added === 0) { setCsvMsg({ ...csvMsg, [key]: t('cn.csv.bad', { list: r.errors.join(', ') }) }); return; } const c = clone(content); c[key] = r.rows; onChange(c); setCsvMsg({ ...csvMsg, [key]: t('cn.csv.done', { u: r.updated, a: r.added }) + (r.errors.length ? ` · ${t('cn.csv.skipped', { list: r.errors.join(', ') })}` : '') }); };
  const set = (path: (string | number)[], value: unknown) => { const c = clone(content); let cur: any = c; path.slice(0, -1).forEach(p => { cur = cur[p]; }); cur[path[path.length - 1]!] = value; onChange(c); };   // eslint-disable-line @typescript-eslint/no-explicit-any
  const input = (id: string, label: string, v: unknown, put: (x: unknown) => void) => typeof v === 'boolean'
    ? <label key={id} className="row" htmlFor={id}><input type="checkbox" id={id} checked={v} onChange={e => put(e.target.checked)} /><span>{label}</span></label>
    : <Field key={id} id={id} label={label} value={String(v ?? '')} inputMode={typeof v === 'number' ? 'decimal' : undefined} onChange={x => put(typeof v === 'number' ? (num(x) ?? 0) : x)} />;
  return (
    <div className="stack" data-dict-editor>
      <TextPair id="dict-title" label={t('cn.dict.title')} value={(content['title'] as Text) ?? {}} onChange={v => set(['title'], v)} />
      {scalars.length > 0 && <section className="card stack stack--tight"><p className="label-caps">{t('cn.dict.scalars')}</p>{scalars.map(([k, v]) => input(`dict-${k}`, k, v, x => set([k], x)))}</section>}
      {lists.map(([key, rows]) => (
        <section key={key} className="stack stack--tight" aria-label={key}><p className="label-caps">{key} · {t('cn.dict.rows')}</p>
          <div className="row"><Btn level="secondary" icon="doc" data-csv-export={key} onClick={() => exportCsv(key, rows)}>{t('cn.csv.export')}</Btn><label className="btn btn--secondary" htmlFor={`csv-${key}`}>{t('cn.csv.import')}<input id={`csv-${key}`} type="file" accept=".csv,text/csv" className="visually-hidden" onChange={e => { void importFile(key, rows, e.target.files?.[0]); e.target.value = ''; }} /></label></div>
          {csvMsg[key] && <p role="status" className="small" data-csv-msg>{csvMsg[key]}</p>}
          <div className="scroll-x"><table className="table" data-dict-rows={key}><thead><tr><th>code</th><th>ru</th><th>uz</th>{Object.keys(rows[0]!).filter(k => ['number', 'boolean'].includes(typeof rows[0]![k])).map(k => <th key={k}>{k}</th>)}</tr></thead>
            <tbody>{rows.slice(0, 200).map((r, i) => (
              <tr key={r.code} data-row={r.code}><td><code className="mono">{r.code}</code></td>
                <td>{r.title ? <input className="input" aria-label={`${r.code} ru`} value={r.title.ru ?? ''} onChange={e => set([key, i, 'title'], { ...r.title, ru: e.target.value })} /> : null}</td>
                <td>{r.title ? <input className="input" aria-label={`${r.code} uz`} value={r.title.uz ?? ''} onChange={e => set([key, i, 'title'], { ...r.title, uz: e.target.value })} /> : null}</td>
                {Object.keys(rows[0]!).filter(k => ['number', 'boolean'].includes(typeof rows[0]![k])).map(k => <td key={k}>{typeof r[k] === 'boolean'
                  ? <input type="checkbox" aria-label={`${r.code} ${k}`} checked={!!r[k]} onChange={e => set([key, i, k], e.target.checked)} />
                  : <input className="input" aria-label={`${r.code} ${k}`} inputMode="decimal" value={String(r[k] ?? '')} onChange={e => set([key, i, k], num(e.target.value) ?? 0)} />}</td>)}
              </tr>))}</tbody></table></div>
        </section>
      ))}
    </div>
  );
}

export function JsonEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const [text, setText] = useState(() => JSON.stringify(content, null, 2));
  const [err, setErr] = useState('');
  return (
    <div className="stack" data-json-editor>
      <textarea className="input code" rows={24} aria-label={t('cn.json')} value={text} spellCheck={false} onChange={e => {
        setText(e.target.value);
        try { onChange(JSON.parse(e.target.value) as Json); setErr(''); } catch (x) { setErr((x as Error).message); }
      }} />
      {err && <Note kind="danger" title={t('cn.json.bad', { msg: err })} />}
    </div>
  );
}

/* Asos (ТЗ 6.4б): har bir element uchun — hujjat va band yoki muassasa qarori. Asossiz element eʼlon qilinmaydi. */
const BASIS_STATES = [['by_act', t('cn.basis.by_act')], ['institution_decision', t('cn.basis.institution_decision')], ['waiting_text', t('cn.basis.waiting_text')], ['undetermined', t('cn.basis.undetermined')], ['diverges', t('cn.basis.diverges')]] as const;
export function BasisEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const b = (content['basis'] as Json | undefined) ?? {};
  const set = (patch: Json) => { const c = clone(content); const nb: Json = { ...b, ...patch }; for (const k of Object.keys(nb)) if (nb[k] === '') delete nb[k]; c['basis'] = nb; onChange(c); };
  return (
    <section className="card stack stack--tight" data-basis-editor aria-label={t('cn.basis')}>
      <p className="label-caps">{t('cn.basis')}</p>
      <Select id="ba-state" label={t('cn.basis.state')} value={String(b['state'] ?? '')} onChange={v => set({ state: v })} options={[{ v: '', l: '—' }, ...BASIS_STATES.map(([v, l]) => ({ v, l }))]} />
      <div className="row"><Field id="ba-act" label={t('cn.basis.act')} value={String(b['act'] ?? '')} onChange={v => set({ act: v })} /><Field id="ba-ref" label={t('cn.basis.ref')} value={String(b['ref'] ?? '')} onChange={v => set({ ref: v })} /></div>
      <Field id="ba-note" label={t('cn.basis.note')} value={String(b['note'] ?? '')} onChange={v => set({ note: v })} />
    </section>
  );
}

/* Matnlar muharriri: tavsifdagi barcha ru/uz matnlar bir ro‘yxatda — tarjimon va metodist uchun. */
type TextAt = { path: (string | number)[]; value: Text };
function collect(node: unknown, path: (string | number)[], out: TextAt[]): void {
  if (Array.isArray(node)) node.forEach((v, i) => collect(v, [...path, i], out));
  else if (node && typeof node === 'object') {
    const o = node as Json, keys = Object.keys(o);
    if (keys.length && keys.every(k => k === 'ru' || k === 'uz') && keys.some(k => typeof o[k] === 'string')) { out.push({ path, value: o as Text }); return; }
    for (const k of keys) collect(o[k], [...path, k], out);
  }
}
export function TextsEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const list: TextAt[] = []; collect(content, [], list);
  const put = (at: TextAt, v: Text) => { const c = clone(content); let cur: any = c; for (const k of at.path.slice(0, -1)) cur = cur[k]; cur[at.path[at.path.length - 1]!] = v; onChange(c); };
  return (
    <div className="stack" data-texts-editor>
      <p className="muted small">{t('cn.texts.count', { n: list.length })}</p>
      {list.slice(0, 200).map(at => { const id = `tx-${at.path.join('-')}`; return <div key={id} className="stack stack--tight"><code className="mono small">{at.path.join(' › ')}</code><TextPair id={id} label="" value={at.value} onChange={v => put(at, v)} /></div>; })}
    </div>
  );
}

/* Ish oʻrni muharriri: boʻlimlar tartibi, nomi, olib tashlash va qoʻshish. */
type Sect = { code: string; title: Text; icon?: string };
export function WorkplaceEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const secs = (content['sections'] as Sect[]) ?? [];
  const [nw, setNw] = useState({ code: '', ru: '', uz: '' });
  const apply = (next: Sect[]) => { const c = clone(content); c['sections'] = next; onChange(c); };
  const move = (i: number, d: number) => { const n = [...secs]; const j = i + d; if (j < 0 || j >= n.length) return; [n[i], n[j]] = [n[j]!, n[i]!]; apply(n); };
  return (
    <div className="stack" data-workplace-editor>
      <TextPair id="wp-title" label={t('cn.dict.title')} value={(content['title'] as Text) ?? {}} onChange={v => { const c = clone(content); c['title'] = v; onChange(c); }} />
      <ul className="plain-list stack stack--tight">{secs.map((s, i) => (
        <li key={s.code} className="card stack stack--tight" data-section={s.code}>
          <div className="row row--between"><code className="mono">{s.code}</code>
            <span className="row"><Btn level="text" onClick={() => move(i, -1)}>{t('cn.wp.up')}</Btn><Btn level="text" onClick={() => move(i, 1)}>{t('cn.wp.down')}</Btn><Btn level="text" onClick={() => apply(secs.filter((_, j) => j !== i))}>{t('cn.remove')}</Btn></span></div>
          <TextPair id={`ws-${i}`} label={t('cn.field.label')} value={s.title ?? {}} onChange={v => apply(secs.map((x, j) => (j === i ? { ...x, title: v } : x)))} />
        </li>))}</ul>
      <section className="card stack stack--tight" data-section-new>
        <div className="row"><Field id="ws-new-code" label={t('cn.field.code')} value={nw.code} onChange={v => setNw({ ...nw, code: v })} mono /><Field id="ws-new-ru" label="ru" value={nw.ru} onChange={v => setNw({ ...nw, ru: v })} /><Field id="ws-new-uz" label="uz" value={nw.uz} onChange={v => setNw({ ...nw, uz: v })} /></div>
        <div className="row"><Btn level="secondary" icon="plus" id="ws-add" why={nw.code.trim() && nw.ru.trim() && nw.uz.trim() && !secs.some(s => s.code === nw.code.trim()) ? [] : [t('cn.field.code')]} whyLead={t('common.because')} onClick={() => { apply([...secs, { code: nw.code.trim(), title: { ru: nw.ru, uz: nw.uz } }]); setNw({ code: '', ru: '', uz: '' }); }}>{t('cn.wp.add')}</Btn></div>
      </section>
    </div>
  );
}

/* Marshrut muharriri (ТЗ 6.2.2): bosqichlar grafi (SVG), oʻtishlar — kim, shart, majburiy maydonlar, bildirishnoma, muddat; «zanjir» rejimi. */
type Branch = { when: { field?: string; eq?: string } & Json; to: string; urgent?: boolean };
type Trans = { from: string; to: string; who: string[]; require?: string[]; branch?: Branch[]; notify?: string[]; sla_minutes?: number };
const BOX_W = 128, BOX_H = 44, GAP_X = 72, GAP_Y = 28;

function layout(stages: string[], trs: Trans[]) {
  const depth: Record<string, number> = { [stages[0] ?? '']: 0 };
  for (let pass = 0; pass < stages.length; pass++) for (const tr of trs) for (const to of [tr.to, ...(tr.branch ?? []).map(b => b.to)]) {
    const d = depth[tr.from];
    if (d !== undefined && (depth[to] === undefined || (depth[to]! < d + 1 && d + 1 <= stages.length))) depth[to] = d + 1;
  }
  const cols: Record<number, string[]> = {};
  for (const s of stages) (cols[depth[s] ?? 0] ??= []).push(s);
  const pos: Record<string, { x: number; y: number }> = {};
  for (const [d, list] of Object.entries(cols)) list.forEach((s, i) => { pos[s] = { x: Number(d) * (BOX_W + GAP_X) + 8, y: i * (BOX_H + GAP_Y) + 8 }; });
  const w = (Math.max(0, ...Object.keys(cols).map(Number)) + 1) * (BOX_W + GAP_X), h = Math.max(1, ...Object.values(cols).map(l => l.length)) * (BOX_H + GAP_Y) + 16;
  return { pos, w, h };
}

function chainOf(sel: string, trs: Trans[]): Set<string> {
  const next = (s: string) => trs.filter(x => x.from === s).flatMap(x => [x.to, ...(x.branch ?? []).map(b => b.to)]);
  const prev = (s: string) => trs.filter(x => x.to === s || (x.branch ?? []).some(b => b.to === s)).map(x => x.from);
  const out = new Set([sel]);
  for (const step of [next, prev]) { const todo = [sel]; const seen = new Set([sel]); while (todo.length) for (const n of step(todo.pop()!)) if (!seen.has(n)) { seen.add(n); out.add(n); todo.push(n); } }
  return out;
}

export function RouteEditor({ content, onChange, roles }: { content: Json; onChange: (c: Json) => void; roles: string[] }) {
  const stages = content['stages'] as string[];
  const trs = content['transitions'] as Trans[];
  const cards = (content['cards'] as Record<string, string> | undefined) ?? {};
  const [sel, setSel] = useState(stages[0] ?? '');
  const [chain, setChain] = useState(false);
  const [ns, setNs] = useState('');
  const g = layout(stages, trs);
  const lit = chain ? chainOf(sel, trs) : null;
  const apply = (fn: (c: Json) => void) => { const c = clone(content); fn(c); onChange(c); };
  const edit = (i: number, patch: Partial<Trans>) => apply(c => { const tr = (c['transitions'] as Trans[])[i]!; Object.assign(tr, patch); for (const k of ['require', 'notify', 'branch'] as const) if (Array.isArray(tr[k]) && !tr[k]!.length) delete tr[k]; if (!tr.sla_minutes) delete tr.sla_minutes; });
  const mine = trs.map((x, i) => ({ x, i })).filter(({ x }) => x.from === sel);
  const list = (v: string) => v.split(',').map(x => x.trim()).filter(Boolean);
  return (
    <div className="stack" data-route-editor>
      <label className="row" htmlFor="rt-chain"><input type="checkbox" id="rt-chain" checked={chain} onChange={e => setChain(e.target.checked)} /><span>{t('cn.route.chain')}</span></label>
      <div className="scroll-x"><svg className="route-graph" role="img" aria-label={t('cn.route.graph')} width={g.w} height={g.h} viewBox={`0 0 ${g.w} ${g.h}`}>
        <defs><marker id="rt-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" className="route-graph__head" /></marker></defs>
        {trs.flatMap((x, i) => [[x.to, false] as const, ...(x.branch ?? []).map(b => [b.to, true] as const)].map(([to, br], k) => {
          const a = g.pos[x.from], b = g.pos[to]; if (!a || !b) return null;
          const forward = b.x > a.x, x1 = forward ? a.x + BOX_W : a.x + BOX_W / 2, y1 = forward ? a.y + BOX_H / 2 : a.y + BOX_H, x2 = forward ? b.x : b.x + BOX_W / 2, y2 = forward ? b.y + BOX_H / 2 : b.y;
          const off = (br ? 1 : 0) * 10, dim = lit && !(lit.has(x.from) && lit.has(to));
          return <path key={`${i}-${k}`} className={`route-graph__edge${br ? ' route-graph__edge--branch' : ''}${dim ? ' route-graph__edge--dim' : ''}`} d={`M${x1} ${y1 + off} C${x1 + 36} ${y1 + off} ${x2 - 36} ${y2} ${x2} ${y2}`} markerEnd="url(#rt-arrow)" data-edge={`${x.from}>${to}`} />;
        }))}
        {stages.map(s => { const p = g.pos[s]; if (!p) return null; const dim = lit && !lit.has(s);
          return <g key={s} className={`route-graph__node${s === sel ? ' route-graph__node--sel' : ''}${dim ? ' route-graph__node--dim' : ''}`} transform={`translate(${p.x} ${p.y})`} data-stage-node={s} tabIndex={0} role="button" aria-label={s} onClick={() => setSel(s)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') setSel(s); }}>
            <rect width={BOX_W} height={BOX_H} rx="8" /><text x={BOX_W / 2} y={BOX_H / 2 + 4} textAnchor="middle">{s}</text></g>; })}
      </svg></div>
      <section className="card stack stack--tight" data-stage-edit={sel} aria-label={sel}>
        <h4><code className="mono">{sel}</code></h4>
        <Field id="rt-card" label={t('cn.route.card')} value={cards[sel] ?? ''} onChange={v => apply(c => { const k = ((c['cards'] as Record<string, string> | undefined) ?? {}); if (v) k[sel] = v; else delete k[sel]; if (Object.keys(k).length) c['cards'] = k; else delete c['cards']; })} mono />
        {mine.length === 0 && <p className="muted small">{t('cn.route.noOut')}</p>}
        {mine.map(({ x, i }) => (
          <div key={i} className="card stack stack--tight" data-transition={`${x.from}>${x.to}`}>
            <div className="row row--between"><Select id={`rt-to-${i}`} label={t('cn.route.to')} value={x.to} onChange={v => edit(i, { to: v })} options={stages.map(s => ({ v: s, l: s }))} />
              <Btn level="text" onClick={() => apply(c => { (c['transitions'] as Trans[]).splice(i, 1); })}>{t('cn.remove')}</Btn></div>
            <fieldset className="stack stack--tight"><legend className="label-caps">{t('cn.route.who')}</legend>
              <div className="row">{roles.map(r => <label key={r} className="row small" htmlFor={`rt-who-${i}-${r}`}><input type="checkbox" id={`rt-who-${i}-${r}`} checked={x.who.includes(r)} onChange={e => edit(i, { who: e.target.checked ? [...x.who, r] : x.who.filter(w => w !== r) })} /><span>{r.replace('role.', '')}</span></label>)}</div></fieldset>
            <Field id={`rt-req-${i}`} label={t('cn.route.require')} value={(x.require ?? []).join(', ')} onChange={v => edit(i, { require: list(v) })} mono />
            <Field id={`rt-notify-${i}`} label={t('cn.route.notify')} value={(x.notify ?? []).join(', ')} onChange={v => edit(i, { notify: list(v) })} mono />
            <Field id={`rt-sla-${i}`} label={t('cn.route.sla')} value={x.sla_minutes ? String(x.sla_minutes) : ''} onChange={v => edit(i, { sla_minutes: num(v) })} inputMode="numeric" />
            {(x.branch ?? []).map((b, j) => (
              <div key={j} className="row small" data-branch={j}><code className="mono">{b.when.field ?? JSON.stringify(b.when)}</code><span>{b.when.eq !== undefined ? `= ${b.when.eq}` : ''}</span><span>→</span>
                <Select id={`rt-bto-${i}-${j}`} label={t('cn.route.to')} value={b.to} onChange={v => edit(i, { branch: (x.branch ?? []).map((y, k) => (k === j ? { ...y, to: v } : y)) })} options={stages.map(s => ({ v: s, l: s }))} />
                <Btn level="text" onClick={() => edit(i, { branch: (x.branch ?? []).filter((_, k) => k !== j) })}>{t('cn.remove')}</Btn></div>))}
          </div>))}
        <div className="row"><Btn level="secondary" icon="plus" id="rt-add-tr" onClick={() => apply(c => { (c['transitions'] as Trans[]).push({ from: sel, to: stages.find(s => s !== sel) ?? sel, who: [roles[0] ?? 'role.nurse'] }); })}>{t('cn.route.addTr')}</Btn></div>
      </section>
      <section className="card stack stack--tight" data-stage-new>
        <div className="row"><Field id="rt-new" label={t('cn.route.newStage')} value={ns} onChange={v => setNs(v.toLowerCase())} mono pattern={/^[a-z0-9_]*$/} />
          <Btn level="secondary" icon="plus" id="rt-add-stage" why={ns && !stages.includes(ns) ? [] : [t('cn.route.newStage')]} whyLead={t('common.because')} onClick={() => { apply(c => { const s = c['stages'] as string[]; s.splice(s.length - 1, 0, ns); }); setSel(ns); setNs(''); }}>{t('cn.route.addStage')}</Btn></div>
        <p className="small muted">{t('cn.route.endHint')}</p>
      </section>
    </div>
  );
}
