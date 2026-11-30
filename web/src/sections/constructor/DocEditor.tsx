import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import { Btn, Note, Select, Field } from '../../ui/kit';
import { Sheet, type Rendered } from '../print/Sheet';
import { ConditionNode } from './RuleEditor';

/* Hujjat muharriri (ТЗ 6.2.6): blok = sarlavha / matn / yozuv / roʻyxat / imzo; matnda {almashtirishlar} va shartlar; sinov — imzolangan tashrifda. */

type Json = Record<string, unknown>;
type Text = { ru?: string; uz?: string };
type Block = { type: string; text?: Text; line?: Text; title?: Text; empty?: Text; if?: Json; source?: string; kinds?: string[] };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const KINDS = ['heading', 'text', 'record', 'list', 'signature'] as const;
const KEY = { heading: 'cn.doc.heading', text: 'cn.doc.text', record: 'cn.doc.record', list: 'cn.doc.list', signature: 'cn.doc.signature' } as const;
const VARS = '{patient.full_name} {patient.birth_date} {patient.age} {visit.date} {visit.purpose} {risk_group} {signer} {signed_at} {sha256}';

function Pair({ id, label, v, set }: { id: string; label: string; v: Text | undefined; set: (x: Text) => void }) {
  return <div className="row"><Field id={`${id}-ru`} label={`${label} (ru)`} value={v?.ru ?? ''} onChange={x => set({ ...v, ru: x })} /><Field id={`${id}-uz`} label={`${label} (uz)`} value={v?.uz ?? ''} onChange={x => set({ ...v, uz: x })} /></div>;
}

export function DocEditor({ content, onChange, pkgId }: { content: Json; onChange: (c: Json) => void; pkgId: string }) {
  const blocks = content['blocks'] as Block[];
  const locked = !!content['locked'];
  const apply = (fn: (c: Json) => void) => { const c = clone(content); fn(c); onChange(c); };
  const edit = (i: number, patch: Partial<Block>) => apply(c => { Object.assign((c['blocks'] as Block[])[i]!, patch); });
  const move = (i: number, d: number) => apply(c => { const b = c['blocks'] as Block[]; const j = i + d; if (j < 0 || j >= b.length) return; [b[i], b[j]] = [b[j]!, b[i]!]; });
  const samples = useQuery({ queryKey: ['cn', 'samples'], queryFn: () => get<{ id: string; patient: string; signed_at: string; purpose: string }[]>('/api/constructor/sample-documents') });
  const [sample, setSample] = useState('');
  const preview = useMutation({ mutationFn: () => post<Rendered>(`/api/constructor/packages/${pkgId}/documents/preview`, { code: content['code'], document_id: sample, lang: 'uz' }) });
  return (
    <div className="stack" data-doc-editor>
      {locked && <Note kind="warn" title={t('cn.doc.locked')} />}
      <p className="small muted" data-vars>{t('cn.doc.vars')}: <code className="mono">{VARS}</code></p>
      {blocks.map((b, i) => (
        <div key={i} className="card stack stack--tight" data-block={b.type}>
          <div className="row row--between"><span className="strong">{t(KEY[b.type as keyof typeof KEY] ?? 'cn.doc.text')}</span>
            <span className="row"><Btn level="text" onClick={() => move(i, -1)}>{t('cn.wp.up')}</Btn><Btn level="text" onClick={() => move(i, 1)}>{t('cn.wp.down')}</Btn><Btn level="text" onClick={() => apply(c => { (c['blocks'] as Block[]).splice(i, 1); })}>{t('cn.remove')}</Btn></span></div>
          {(b.type === 'heading' || b.type === 'text' || b.type === 'signature') && <Pair id={`db-${i}`} label={t('cn.doc.text')} v={b.text} set={x => edit(i, { text: x })} />}
          {b.type === 'list' && <>
            <Select id={`db-src-${i}`} label={t('cn.doc.source')} value={b.source ?? 'dx'} onChange={v => edit(i, { source: v })} options={['dx', 'rx', 'orders'].map(x => ({ v: x, l: x }))} />
            <Pair id={`db-title-${i}`} label={t('cn.doc.title')} v={b.title} set={x => edit(i, { title: x })} />
            <Pair id={`db-line-${i}`} label={t('cn.doc.line')} v={b.line} set={x => edit(i, { line: x })} />
            <Pair id={`db-empty-${i}`} label={t('cn.doc.empty')} v={b.empty} set={x => edit(i, { empty: x })} /></>}
          {b.if ? <div className="stack stack--tight"><div className="row row--between"><span className="label-caps">{t('cn.doc.if')}</span><Btn level="text" onClick={() => apply(c => { delete (c['blocks'] as Block[])[i]!.if; })}>{t('cn.remove')}</Btn></div>
            <ConditionNode c={('all' in b.if || 'any' in b.if) ? b.if : { all: [b.if] }} depth={0} onChange={n => edit(i, { if: n })} /></div>
            : <div className="row"><Btn level="text" icon="plus" onClick={() => edit(i, { if: { all: [{ field: 'risk_group', filled: true }] } })}>{t('cn.doc.addIf')}</Btn></div>}
        </div>))}
      <div className="row">{KINDS.map(k => <Btn key={k} level="secondary" icon="plus" data-add={k} onClick={() => apply(c => { (c['blocks'] as Block[]).push(k === 'list' ? { type: k, source: 'dx', line: { ru: '{code} {title}', uz: '{code} {title}' } } : k === 'record' || k === 'signature' ? { type: k } : { type: k, text: { ru: '', uz: '' } }); })}>{t(KEY[k])}</Btn>)}</div>
      <section className="card stack stack--tight" id="doc-preview" aria-label={t('cn.doc.preview')}><h4>{t('cn.doc.preview')}</h4><p className="small muted">{t('cn.doc.previewHint')}</p>
        {samples.data && !samples.data.length && <p className="muted small">{t('cn.doc.noSamples')}</p>}
        <Select id="dp-sample" label={t('cn.doc.sample')} value={sample} onChange={setSample} options={[{ v: '', l: '—' }, ...(samples.data ?? []).map(s => ({ v: s.id, l: `${s.patient ?? ''} · ${fmtDateTime(s.signed_at)}` }))]} />
        {preview.isError && <Note kind="danger" title={errorText(preview.error)} />}
        <div className="row"><Btn level="secondary" id="dp-run" icon="right" busy={preview.isPending} why={sample ? [] : [t('cn.doc.sample')]} whyLead={t('common.because')} onClick={() => preview.mutate()}>{t('cn.doc.run')}</Btn></div>
        {preview.data && <Sheet doc={preview.data} />}
      </section>
    </div>
  );
}
