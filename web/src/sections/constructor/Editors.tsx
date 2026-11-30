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
type FieldDesc = { code: string; type: string; label: Text; required?: boolean; unit?: string; min?: number; max?: number; normal?: string; options?: Option[] } & Json;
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
