import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, locAny, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import { ORDER_POLL_SECONDS, type PendingSample, type QcRecord, type TransferSheet } from '../../lib/orders';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Skeleton, Status, Tag } from '../../ui/kit';

/* Namunalar yoʻli (buyruq № 197): kuryer namunani punktdan oladi (yoʻl varaqasi: harorat, shoshilinchlik, vaqt), markaziy laboratoriya qabul qiladi,
   kundalik ichki sifat nazorati yozuvi — natijani tasdiqlash sharti. */

const num = (v: string): number | null => { const n = Number(v.replace(',', '.')); return v.trim() === '' || Number.isNaN(n) ? null : n; };

export function Courier({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const pending = useQuery({ queryKey: ['logistics', 'pending'], queryFn: () => get<PendingSample[]>('/api/logistics/pending'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  const sheets = useQuery({ queryKey: ['logistics', 'transfers'], queryFn: () => get<TransferSheet[]>('/api/logistics/transfers'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [temp, setTemp] = useState('');
  const [urgent, setUrgent] = useState(false);
  const take = useMutation({
    mutationFn: () => post<TransferSheet>('/api/logistics/transfers', { order_ids: [...chosen], temp_c: num(temp), urgent }),
    onSuccess: () => { setChosen(new Set()); setTemp(''); setUrgent(false); void qc.invalidateQueries({ queryKey: ['logistics'] }); },
  });
  const toggle = (id: string, on: boolean) => setChosen(prev => { const n = new Set(prev); if (on) n.add(id); else n.delete(id); return n; });
  const why = [!chosen.size && t('courier.pending'), num(temp) === null && t('courier.temp')].filter((x): x is string => !!x);
  return (
    <>
      <h1>{t('screen.courier')}</h1>
      <div className="cols">
        <section className="stack" aria-labelledby="h-pending">
          <h2 id="h-pending">{t('courier.pending')}</h2>
          {pending.isPending ? <Skeleton rows={3} /> : pending.isError ? <ErrorNote error={pending.error} retry={() => void pending.refetch()} />
            : !pending.data.length ? <Empty icon="link" title={t('courier.none')} text={t('lab.empty.text')} />
            : <ul className="plain-list card card--list" id="courier-pending">
                {pending.data.map(o => (
                  <li key={o.id} className="list-row" data-barcode={o.barcode ?? undefined} data-patient={o.patient.full_name}>
                    <span className="check"><input type="checkbox" id={`pick-${o.id}`} checked={chosen.has(o.id)} onChange={e => toggle(o.id, e.target.checked)} /></span>
                    <label htmlFor={`pick-${o.id}`} className="grow stack stack--tight">
                      <span className="strong mono">{o.barcode}</span>
                      <span className="small muted">{o.titles.map(x => loc(x)).join(', ')} · {t('courier.age', { n: o.age_minutes })}</span>
                    </label>
                    {o.urgent && <Status kind="danger">{t('courier.urgent')}</Status>}
                    {o.needs_centrifuge && <Tag kind="warn" icon="alert">{t('courier.needCentrifuge')}</Tag>}
                  </li>
                ))}
              </ul>}
          <div className="card stack">
            <Field id="courier-temp" label={t('courier.temp')} value={temp} onChange={setTemp} inputMode="decimal" />
            <label className="row" htmlFor="courier-urgent"><input type="checkbox" id="courier-urgent" checked={urgent} onChange={e => setUrgent(e.target.checked)} /><span>{t('courier.urgent')}</span></label>
            {take.isError && <Note kind="danger" title={errorText(take.error)} />}
            <div className="row"><Btn level="primary" id="primary" icon="check" busy={take.isPending} why={why} whyLead={t('common.because')} onClick={() => take.mutate()}>{t('courier.take', { n: chosen.size })}</Btn></div>
          </div>
        </section>
        <section className="stack" aria-labelledby="h-sheets">
          <h2 id="h-sheets">{t('courier.history')}</h2>
          {sheets.data?.map(s => (
            <article key={s.id} className="card stack stack--tight" data-sheet={s.id}>
              <div className="row"><Status kind={s.received_at ? 'ok' : 'info'}>{s.received_at ? t('lab.state.received') : t('lab.state.sent')}</Status>{s.urgent && <Status kind="danger">{t('courier.urgent')}</Status>}
                {!s.temp_sent_ok && <Tag kind="warn" icon="alert">{t('courier.tempBad')}</Tag>}</div>
              <p className="small muted">{fmtDateTime(s.created_at)} · {s.temp_sent} °C · {s.orders.map(o => o.barcode).join(', ')}</p>
            </article>
          ))}
        </section>
      </div>
    </>
  );
}

export function Incoming({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['lab', 'incoming'], queryFn: () => get<TransferSheet[]>('/api/lab/incoming'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  const [temps, setTemps] = useState<Record<string, string>>({});
  const receive = useMutation({
    mutationFn: (id: string) => post<TransferSheet>(`/api/lab/transfers/${id}/receive`, { temp_c: num(temps[id] ?? '') }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['lab'] }); },
  });
  return (
    <>
      <h1>{t('screen.incoming')}</h1>
      <section className="stack" id="incoming">
        {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
          : !list.data.length ? <Empty icon="link" title={t('incoming.none')} text={t('lab.empty.text')} />
          : list.data.map(s => (
            <article key={s.id} className="card stack" data-sheet={s.id}>
              <div className="row">{s.urgent && <Status kind="danger">{t('courier.urgent')}</Status>}<span className="small muted">{t('incoming.tempSent', { t: s.temp_sent })}{!s.temp_sent_ok ? ` · ${t('courier.tempBad')}` : ''}</span></div>
              <ul className="plain-list stack stack--tight">{s.orders.map(o => (
                <li key={o.id} className="row" data-barcode={o.barcode ?? undefined}><span className="strong mono">{o.barcode}</span><span className="small muted">{o.titles.map(x => loc(x)).join(', ')}</span>
                  {o.too_old && <Tag kind="warn" icon="alert">{t('incoming.old')}</Tag>}</li>
              ))}</ul>
              <Field id={`recv-temp-${s.id}`} label={t('incoming.temp')} value={temps[s.id] ?? ''} onChange={v => setTemps(p => ({ ...p, [s.id]: v }))} inputMode="decimal" />
              {receive.isError && <Note kind="danger" title={errorText(receive.error)} />}
              <div className="row"><Btn level="primary" icon="check" busy={receive.isPending} why={num(temps[s.id] ?? '') === null ? [t('incoming.temp')] : []} whyLead={t('common.because')} onClick={() => receive.mutate(s.id)}>{t('incoming.receive')}</Btn></div>
            </article>
          ))}
      </section>
    </>
  );
}

export function Qc({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const data = useQuery({ queryKey: ['lab', 'qc'], queryFn: () => get<{ records: QcRecord[]; done_today: string[] }>('/api/lab/qc') });
  const month = new Date().toISOString().slice(0, 7);
  const report = useQuery({ queryKey: ['lab', 'rejections', month], queryFn: () => get<{ criterion: string; title: { ru?: string; uz?: string }; n: number }[]>(`/api/lab/rejections?month=${month}`) });
  const [kind, setKind] = useState('daily');
  const [ok, setOk] = useState('yes');
  const [note, setNote] = useState('');
  const add = useMutation({ mutationFn: () => post('/api/lab/qc', { kind, ok: ok === 'yes', note }), onSuccess: () => { setNote(''); void qc.invalidateQueries({ queryKey: ['lab', 'qc'] }); } });
  const done = (data.data?.done_today.length ?? 0) > 0;
  return (
    <>
      <h1>{t('screen.qc')}</h1>
      <div className="cols">
        <section className="stack" aria-labelledby="h-qc">
          <h2 id="h-qc">{t('qc.today')}</h2>
          {data.isPending ? <Skeleton rows={2} /> : data.isError ? <ErrorNote error={data.error} retry={() => void data.refetch()} />
            : <Note kind={done ? 'ok' : 'warn'} title={done ? t('qc.todayDone') : t('qc.todayMissing')} />}
          <ul className="plain-list card card--list" id="qc-records">
            {data.data?.records.map(r => (
              <li key={r.id} className="list-row" data-qc={r.kind}><span className="strong">{t(r.kind === 'daily' ? 'qc.daily' : 'qc.calibration')}</span>
                <Status kind={r.ok ? 'ok' : 'danger'}>{t(r.ok ? 'qc.ok' : 'qc.fail')}</Status><span className="small muted grow">{r.day} {r.note}</span></li>
            ))}
          </ul>
        </section>
        <section className="stack">
          <div className="card stack">
            <h2>{t('qc.add')}</h2>
            <div className="field"><span className="field__label">{t('qc.kind')}</span><Seg name="qc-kind" label={t('qc.kind')} value={kind} onChange={setKind} options={[{ v: 'daily', l: t('qc.daily') }, { v: 'calibration', l: t('qc.calibration') }]} /></div>
            <div className="field"><span className="field__label">{t('qc.ok')}</span><Seg name="qc-ok" label={t('qc.ok')} value={ok} onChange={setOk} options={[{ v: 'yes', l: t('qc.ok') }, { v: 'no', l: t('qc.fail') }]} /></div>
            <Field id="qc-note" label={t('qc.note')} value={note} onChange={setNote} />
            {add.isError && <Note kind="danger" title={errorText(add.error)} />}
            <div className="row"><Btn level="primary" id="primary" icon="check" busy={add.isPending} onClick={() => add.mutate()}>{t('qc.add')}</Btn></div>
          </div>
          <div className="card stack stack--tight">
            <h2>{t('qc.rejections')} · {month}</h2>
            {!report.data?.length ? <p className="muted">{t('qc.rejections.none')}</p>
              : <ul className="plain-list">{report.data.map(r => <li key={r.criterion} className="list-row" data-criterion={r.criterion}><span className="grow">{locAny(r.title)}</span><span className="strong">{r.n}</span></li>)}</ul>}
          </div>
        </section>
      </div>
    </>
  );
}
