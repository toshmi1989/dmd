import { useState } from 'react';
import { loc, t } from '../../i18n';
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
