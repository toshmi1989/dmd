import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Bank, BankRow, CnPackage } from '../../lib/constructor';
import type { Workplace } from '../../lib/types';
import { Btn, ErrorNote, Field, Note, Select, Skeleton, Status, Tag } from '../../ui/kit';

/* Savollar banki: «savol × kimga» jadvali. Belgi bosiladi — S (soʻraydi) → K (koʻradi) → boʻsh. Oʻzgarish paketga qoralama boʻlib tushadi: eʼlondan keyin savol hamma manzilda bir marta oʻzgaradi. */

type Mark = '' | 'S' | 'K';
const next = (m: Mark): Mark => (m === '' ? 'S' : m === 'S' ? 'K' : '');
const key = (r: BankRow) => `${r.form}|${r.field}`;

export function BankScreen({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const bank = useQuery({ queryKey: ['cn', 'bank'], queryFn: () => get<Bank>('/api/constructor/bank') });
  const pkgs = useQuery({ queryKey: ['cn', 'list'], queryFn: () => get<CnPackage[]>('/api/constructor/packages') });
  const [form, setForm] = useState('');
  const [q, setQ] = useState('');
  const [edits, setEdits] = useState<Record<string, { asks: string[]; sees: string[] }>>({});
  const [pkg, setPkg] = useState('');
  const [title, setTitle] = useState('');
  const [msg, setMsg] = useState('');
  const roles = useMemo(() => (bank.data?.roles ?? []).filter(r => r.used), [bank.data]);
  const rows = useMemo(() => (bank.data?.rows ?? []).filter(r => (!form || r.form === form) && (!q.trim() || loc(r.label).toLowerCase().includes(q.trim().toLowerCase()) || r.field.includes(q.trim()))).slice(0, 300), [bank.data, form, q]);
  const forms = useMemo(() => [...new Map((bank.data?.rows ?? []).map(r => [r.form, r.form_title])).entries()], [bank.data]);
  const cur = (r: BankRow) => edits[key(r)] ?? { asks: r.asks, sees: r.sees };
  const toggle = (r: BankRow, role: string) => {
    const e = cur(r), m = next(e.asks.includes(role) ? 'S' : e.sees.includes(role) ? 'K' : '');
    const asks = e.asks.filter(x => x !== role), sees = e.sees.filter(x => x !== role);
    if (m === 'S') asks.push(role); if (m === 'K') sees.push(role);
    setEdits({ ...edits, [key(r)]: { asks, sees } });
  };
  const save = useMutation({
    mutationFn: async () => {
      const id = pkg || (await post<CnPackage>('/api/constructor/packages', { title })).id;
      const changes = Object.entries(edits).map(([k, v]) => { const [f, field] = k.split('|'); return { form: f, field, ...v }; });
      return post<{ drafts: string[] }>(`/api/constructor/packages/${id}/bank`, { changes });
    },
    onSuccess: r => { setMsg(t('bank.saved', { n: r.drafts.length })); setEdits({}); void qc.invalidateQueries({ queryKey: ['cn'] }); },
  });
  if (bank.isPending) return <><h1>{t('screen.bank')}</h1><Skeleton rows={6} /></>;
  if (bank.isError) return <><h1>{t('screen.bank')}</h1><ErrorNote error={bank.error} retry={() => void bank.refetch()} /></>;
  const n = Object.keys(edits).length;
  return (
    <>
      <h1>{t('screen.bank')}</h1>
      <p className="muted">{t('bank.lead')}</p>
      <div className="row">
        <Select id="bank-form" label={t('bank.form')} value={form} onChange={setForm} options={[{ v: '', l: '—' }, ...forms.map(([c, ti]) => ({ v: c, l: `${c} · ${loc(ti)}` }))]} />
        <Field id="bank-q" label={t('bank.search')} value={q} onChange={setQ} />
      </div>
      <div className="scroll-x"><table className="table" id="bank-table"><thead><tr><th>{t('bank.title')}</th>{roles.map(r => <th key={r.code} className="small" title={r.code}>{loc(r.title)}</th>)}</tr></thead>
        <tbody>{rows.map(r => (
          <tr key={key(r)} data-q={key(r)} data-changed={edits[key(r)] ? '' : undefined}>
            <td><span className="small muted">{loc(r.form_title) || r.form}</span><br />{loc(r.label)} <code className="tech mono small">{r.field}</code>{r.orphan && <> <Status kind="warn">{t('bank.orphan')}</Status></>}</td>
            {roles.map(c => { const e = cur(r), m: Mark = e.asks.includes(c.code) ? 'S' : e.sees.includes(c.code) ? 'K' : '';
              return <td key={c.code}><button type="button" className="btn btn--text" data-cell={`${key(r)}|${c.code}`} data-mark={m} aria-label={`${loc(r.label)} — ${loc(c.title)}: ${m || '—'}`} onClick={() => toggle(r, c.code)}>{m === 'S' ? <Tag kind="accent">{t('bank.asks')}</Tag> : m === 'K' ? <Tag kind="info">{t('bank.sees')}</Tag> : <span className="muted">{t('bank.none')}</span>}</button></td>; })}
          </tr>))}</tbody></table></div>
      {bank.data.unused_roles.length > 0 && <p className="small muted">{t('bank.unusedRoles')}: {bank.data.unused_roles.join(', ')}</p>}
      <section className="card stack" aria-label={t('bank.toPackage', { title: '' })}>
        <Select id="bank-pkg" label={t('bank.pickPackage')} value={pkg} onChange={setPkg} options={[{ v: '', l: '—' }, ...(pkgs.data ?? []).filter(p => p.state === 'draft').map(p => ({ v: p.id, l: p.title }))]} />
        {!pkg && <Field id="bank-title" label={t('cn.new.title')} value={title} onChange={setTitle} />}
        {save.isError && <Note kind="danger" title={errorText(save.error)} />}
        {msg && <p role="status" className="small" data-msg>{msg}</p>}
        <div className="row"><Btn level="primary" id="bank-save" icon="check" busy={save.isPending} why={[!n && t('bank.changed'), !pkg && !title.trim() && t('cn.new.title')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => save.mutate()}>{t('bank.save', { n })}</Btn></div>
      </section>
    </>
  );
}
