import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { t, type Key } from '../../i18n';
import { errorText, get, put } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import type { Criterion, PilotConfig, PilotReport, Remark } from '../../lib/pilot';
import type { Workplace } from '../../lib/types';
import { Sheet, type Rendered } from '../print/Sheet';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Skeleton, Status } from '../../ui/kit';

/* Pilot boshqaruvi (ТЗ 14.2): muvaffaqiyat mezonlari, oʻlchovlar, izohlar jurnali, sozlama. */

const CRIT: Record<Criterion['code'], Key> = { share: 'pilot.c.share', no_loss: 'pilot.c.no_loss', nurse_time: 'pilot.c.nurse_time', doctor_time: 'pilot.c.doctor_time', critical_closed: 'pilot.c.critical_closed', transfer: 'pilot.c.transfer' };
const STATE: Record<Criterion['state'], { kind: 'ok' | 'danger' | 'warn'; key: Key }> = { ok: { kind: 'ok', key: 'pilot.state.ok' }, fail: { kind: 'danger', key: 'pilot.state.fail' }, no_data: { kind: 'warn', key: 'pilot.state.no_data' } };
const pct = (x: number | null) => (x === null ? '—' : `${Math.round(x * 100)}%`);

function Report() {
  const [days, setDays] = useState('14');
  const [sheet, setSheet] = useState<Rendered | null>(null);
  const rep = useQuery({ queryKey: ['pilot', 'report', days], queryFn: () => get<PilotReport>(`/api/pilot/report?days=${days}`) });
  if (rep.isPending) return <Skeleton rows={5} />;
  if (rep.isError) return <ErrorNote error={rep.error} retry={() => void rep.refetch()} />;
  const r = rep.data;
  const sheetOf = (): Rendered => ({ code: 'pilot.report', title: t('pilot.print.title'), blocks: [
    { type: 'text', text: `${t('pilot.period')}: ${t('pilot.days', { n: Number(days) })} · ${r.success ? t('pilot.success') : t('pilot.notyet')}` },
    { type: 'section', title: t('pilot.criterion'), lines: r.criteria.map(c => `${t(CRIT[c.code])}: ${c.code === 'share' ? pct(c.value) : c.value ?? '—'} / ${c.code === 'share' ? pct(c.goal) : c.goal ?? '—'} — ${t(STATE[c.state].key)}`) },
    { type: 'section', title: t('pilot.m.remarks'), lines: [`${t('pilot.m.visits')}: ${r.visits.signed} / ${r.visits.total}`, `${t('pilot.m.auto')}: ${pct(r.auto_share)}`, `${t('pilot.m.users')}: ${r.active_users}`, `${t('pilot.m.remarks')}: ${r.remarks.total} (${t('pilot.m.open')}: ${r.remarks.open})`, `${t('pilot.m.sat')}: ${r.satisfaction.avg ?? '—'} (${r.satisfaction.n})`, `${t('pilot.m.transfer')}: ${r.transfer.avg_s ?? '—'} (${r.transfer.n})`] },
    ...(Object.keys(r.stages).length ? [{ type: 'section' as const, title: t('pilot.stage'), lines: Object.entries(r.stages).map(([s, v]) => `${s}: ${v.median_min} (n=${v.n})`) }] : [])] });
  return (
    <div className="stack" id="pilot-report" data-success={r.success ? 'true' : 'false'}>
      <Seg name="pilot-days" label={t('pilot.period')} value={days} onChange={setDays} options={[{ v: '7', l: t('pilot.days', { n: 7 }) }, { v: '14', l: t('pilot.days', { n: 14 }) }, { v: '30', l: t('pilot.days', { n: 30 }) }]} />
      <Note kind={r.success ? 'ok' : 'info'} title={r.success ? t('pilot.success') : t('pilot.notyet')} />
      <table className="table" id="pilot-criteria"><thead><tr><th>{t('pilot.criterion')}</th><th>{t('pilot.value')}</th><th>{t('pilot.goal')}</th><th /></tr></thead>
        <tbody>{r.criteria.map(c => (
          <tr key={c.code} data-criterion={c.code} data-state={c.state}><td>{t(CRIT[c.code])}</td><td className="n">{c.code === 'share' ? pct(c.value) : c.value ?? '—'}</td><td className="n">{c.code === 'share' ? pct(c.goal) : c.goal ?? '—'}</td>
            <td><Status kind={STATE[c.state].kind}>{t(STATE[c.state].key)}</Status></td></tr>))}</tbody></table>
      <dl className="kv" id="pilot-metrics">
        <div className="kv__pair"><dt>{t('pilot.m.visits')}</dt><dd>{r.visits.signed} / {r.visits.total}</dd></div>
        <div className="kv__pair"><dt>{t('pilot.m.auto')}</dt><dd>{pct(r.auto_share)}</dd></div>
        <div className="kv__pair"><dt>{t('pilot.m.users')}</dt><dd>{r.active_users}</dd></div>
        <div className="kv__pair"><dt>{t('pilot.m.remarks')}</dt><dd>{r.remarks.total} · {t('pilot.m.perUser')}: {r.remarks.per_user ?? '—'} · {t('pilot.m.open')}: {r.remarks.open}</dd></div>
        <div className="kv__pair"><dt>{t('pilot.m.sat')}</dt><dd>{r.satisfaction.avg ?? '—'} ({r.satisfaction.n})</dd></div>
        <div className="kv__pair"><dt>{t('pilot.m.transfer')}</dt><dd>{r.transfer.avg_s ?? '—'} ({r.transfer.n})</dd></div>
      </dl>
      <div className="row no-print"><Btn level="secondary" icon="print" id="pilot-print" onClick={() => setSheet(sheetOf())}>{t('pilot.print')}</Btn></div>
      {sheet && <Sheet doc={sheet} onClose={() => setSheet(null)} />}
      {Object.keys(r.stages).length > 0 && <table className="table" id="pilot-stages"><thead><tr><th>{t('pilot.stage')}</th><th>{t('pilot.median')}</th><th>n</th></tr></thead>
        <tbody>{Object.entries(r.stages).map(([s, v]) => <tr key={s} data-stage={s}><td><code className="mono">{s}</code></td><td className="n">{v.median_min}</td><td className="n">{v.n}</td></tr>)}</tbody></table>}
    </div>
  );
}

function RemarkRow({ r }: { r: Remark }) {
  const qc = useQueryClient();
  const [res, setRes] = useState(r.resolution);
  const set = useMutation({ mutationFn: (status: string) => put(`/api/pilot/remarks/${r.id}`, { status, resolution: res }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['pilot'] }) });
  return (
    <article className="card stack stack--tight" data-remark={r.id} data-status={r.status}>
      <div className="row row--between"><span><Status kind={r.severity === 'critical' ? 'danger' : r.severity === 'major' ? 'warn' : 'info'}>{t(`pilot.severity.${r.severity}` as Key)}</Status> <span className="small muted">{t(`pilot.kind.${r.kind}` as Key)} · {fmtDateTime(r.created_at)}{r.where ? ` · ${r.where}` : ''}</span></span><Status kind={r.status === 'closed' ? 'ok' : 'warn'}>{t(`pilot.status.${r.status}` as Key)}</Status></div>
      <p>{r.text}</p>
      {r.data_loss && <p className="small"><Status kind="danger">{t('pilot.loss')}</Status></p>}
      {r.status !== 'closed' && <>
        <Field id={`res-${r.id}`} label={t('pilot.resolution')} value={res} onChange={setRes} />
        {set.isError && <Note kind="danger" title={errorText(set.error)} />}
        <div className="row"><Btn level="secondary" data-act="in_work" busy={set.isPending} onClick={() => set.mutate('in_work')}>{t('pilot.status.in_work')}</Btn><Btn level="primary" data-act="close" icon="check" busy={set.isPending} why={res.trim() ? [] : [t('pilot.resolution')]} whyLead={t('common.because')} onClick={() => set.mutate('closed')}>{t('pilot.close')}</Btn></div></>}
      {r.status === 'closed' && <p className="small muted">{r.resolution}</p>}
    </article>
  );
}

function Remarks() {
  const [status, setStatus] = useState('');
  const list = useQuery({ queryKey: ['pilot', 'remarks', status], queryFn: () => get<Remark[]>(`/api/pilot/remarks${status ? `?status=${status}` : ''}`) });
  return (
    <div className="stack" id="pilot-remarks">
      <Seg name="pilot-status" label={t('pilot.status')} value={status} onChange={setStatus} options={[{ v: '', l: t('links.all') }, { v: 'new', l: t('pilot.status.new') }, { v: 'in_work', l: t('pilot.status.in_work') }, { v: 'closed', l: t('pilot.status.closed') }]} />
      {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <Empty icon="doc" title={t('pilot.remarks')} text={t('pilot.remarks.empty')} /> : list.data.map(r => <RemarkRow key={r.id} r={r} />)}
    </div>
  );
}

function Setup() {
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ['pilot', 'config'], queryFn: () => get<PilotConfig>('/api/pilot/config') });
  const [f, setF] = useState({ node_id: '', started_on: '', nurse: '', doctor: '', limit: '60', freeze: '' });
  useEffect(() => { const c = cfg.data; if (c) setF({ node_id: c.node_id ?? '', started_on: c.started_on ?? '', nurse: c.baseline_nurse_min?.toString() ?? '', doctor: c.baseline_doctor_min?.toString() ?? '', limit: String(c.transfer_limit_s), freeze: c.freeze_until ?? '' }); }, [cfg.data]);
  const num = (v: string) => (v.trim() === '' ? null : Number(v.replace(',', '.')));
  const save = useMutation({ mutationFn: () => put('/api/pilot/config', { node_id: f.node_id || null, started_on: f.started_on || null, baseline_nurse_min: num(f.nurse), baseline_doctor_min: num(f.doctor), transfer_limit_s: Number(f.limit) || 60, freeze_until: f.freeze || null }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['pilot'] }) });
  if (cfg.isPending) return <Skeleton rows={4} />;
  if (cfg.isError) return <ErrorNote error={cfg.error} retry={() => void cfg.refetch()} />;
  return (
    <section className="card stack" id="pilot-setup" aria-label={t('pilot.setup')}>
      <Field id="ps-node" label={t('pilot.node')} value={f.node_id} onChange={v => setF({ ...f, node_id: v })} mono />
      <div className="row"><Field id="ps-start" type="date" label={t('pilot.start')} value={f.started_on} onChange={v => setF({ ...f, started_on: v })} /><Field id="ps-freeze" type="date" label={t('pilot.freezeUntil')} value={f.freeze} onChange={v => setF({ ...f, freeze: v })} /></div>
      <div className="row"><Field id="ps-nurse" label={t('pilot.base.nurse')} value={f.nurse} onChange={v => setF({ ...f, nurse: v })} inputMode="decimal" /><Field id="ps-doctor" label={t('pilot.base.doctor')} value={f.doctor} onChange={v => setF({ ...f, doctor: v })} inputMode="decimal" /><Field id="ps-limit" label={t('pilot.limit')} value={f.limit} onChange={v => setF({ ...f, limit: v })} inputMode="numeric" /></div>
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {save.isSuccess && <p role="status" className="small">{t('pilot.saved')}</p>}
      <div className="row"><Btn level="primary" id="ps-save" icon="check" busy={save.isPending} onClick={() => save.mutate()}>{t('pilot.save')}</Btn></div>
    </section>
  );
}

export function PilotScreen({ wp }: { wp: Workplace }) {
  void wp;
  const [tab, setTab] = useState('report');
  return (
    <>
      <h1>{t('screen.pilot')}</h1>
      <p className="muted">{t('pilot.lead')}</p>
      <Seg name="pilot-tab" label={t('screen.pilot')} value={tab} onChange={setTab} options={[{ v: 'report', l: t('pilot.tab.report') }, { v: 'remarks', l: t('pilot.tab.remarks') }, { v: 'setup', l: t('pilot.tab.setup') }]} />
      {tab === 'report' ? <Report /> : tab === 'remarks' ? <Remarks /> : <Setup />}
    </>
  );
}
