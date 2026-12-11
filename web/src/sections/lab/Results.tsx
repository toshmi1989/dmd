import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { loc, locAny, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import { ORDER_POLL_SECONDS, type OrderDetail } from '../../lib/orders';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Note, Skeleton, Status } from '../../ui/kit';
import { Icon } from '../../ui/Icon';
import type { PhRx } from '../../lib/pharmacy';
import type { Key } from '../../i18n';
import { FlagTag, refText } from './Lab';

/* Shifokor: kelgan natijalar. Bemor natijani shifokor koʻrib chiqqandan keyingina koʻradi (3-bosqich mezoni). */

function Result({ o }: { o: OrderDetail }) {
  const qc = useQueryClient();
  const review = useMutation({ mutationFn: () => post<OrderDetail>(`/api/orders/${o.id}/review`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['orders'] }); } });
  return (
    <article className="card stack" data-result={o.code} data-patient={o.patient.full_name} data-state={o.state}>
      <div className="row row--between">
        <h3>{o.patient.full_name} · {o.titles.map(x => loc(x)).join(', ')}</h3>
        <Status kind={o.reviewed ? 'ok' : 'warn'}>{o.reviewed ? t('res.seen') : t('res.waiting')}</Status>
      </div>
      {o.protocol && (
        <div className="stack stack--tight" data-protocol={o.protocol.code}>
          {o.urgent && <Status kind="danger">{t('fd.urgent')}</Status>}
          <dl className="kv"><div className="kv__pair"><dt>{t('res.protocol')}</dt><dd>{o.protocol.conclusion}</dd></div>{o.protocol.rec && <div className="kv__pair"><dt>{t('res.rec')}</dt><dd>{o.protocol.rec}</dd></div>}{o.protocol.next && <div className="kv__pair"><dt>{t('res.next')}</dt><dd>{o.protocol.next}</dd></div>}</dl>
          <p className="small muted">{o.protocol.code} · {o.protocol.doctor}</p>
        </div>
      )}
      {o.tests.map(tt => (
        <table key={tt.code} className="table" data-result-table={tt.code}><caption className="small muted">{locAny(tt.title)}</caption>
          <thead><tr><th>{t('lab.col.param')}</th><th>{t('lab.col.value')}</th><th>{t('lab.col.ref')}</th><th>{t('lab.col.flag')}</th></tr></thead>
          <tbody>{tt.params.map(p => (
            <tr key={p.code}><td>{locAny(p.title)}</td><td>{p.value === 'TG' ? t('lab.calc.tg') : p.value === null ? '' : `${String(p.value).replace('.', ',')} ${p.unit}`}</td><td className="small muted">{refText(p)}</td><td><FlagTag flag={p.flag} /></td></tr>
          ))}</tbody></table>
      ))}
      {o.valid_until && <p className="small muted">{t('lab.validUntil', { date: fmtDateTime(o.valid_until) })}</p>}
      {review.isError && <Note kind="danger" title={errorText(review.error)} />}
      {!o.reviewed && <div className="row"><Btn level="primary" icon="check" busy={review.isPending} onClick={() => review.mutate()}>{t('res.review')}</Btn></div>}
    </article>
  );
}

/** Qabul ichida: shu bemorning hali koʻrib chiqilmagan natijalari — shifokor boshqa boʻlimga oʻtmasdan koʻradi va «Koʻrib chiqdim» bosadi. */
export function PatientResults({ patientId }: { patientId: string }) {
  const q = useQuery({ queryKey: ['orders', 'patient', patientId], queryFn: () => get<OrderDetail[]>(`/api/orders?patient_id=${encodeURIComponent(patientId)}`), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  const fresh = (q.data ?? []).filter(o => o.confirmed && !o.reviewed);
  if (!fresh.length) return null;
  return (
    <section className="stack" id="visit-results" aria-labelledby="h-visit-res">
      <h2 id="h-visit-res" className="row"><Icon name="flask" />{t('res.inVisit', { n: fresh.length })}</h2>
      {fresh.map(o => <Result key={o.id} o={o} />)}
    </section>
  );
}

const RX: Record<string, Key> = { issued: 'ph.rx.state.issued', partial: 'ph.rx.state.partial', dispensed: 'ph.rx.state.dispensed' };

/** Shifokorga: retseptlar holati — «berilgan» yoki «qisman berilgan» (dorixona ishi). */
function Prescriptions() {
  const q = useQuery({ queryKey: ['ph', 'prescriptions'], queryFn: () => get<PhRx[]>('/api/pharmacy/prescriptions'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  return (
    <section className="stack" id="rx-status" aria-labelledby="h-rx">
      <h2 id="h-rx">{t('rx.status')}</h2>
      {!q.data?.length ? <p className="muted">{t('rx.status.empty')}</p>
        : <ul className="plain-list card card--list">{q.data.map(r => (
            <li key={r.id} className="list-row" data-rx={r.drug} data-state={r.state}><span className="grow stack stack--tight"><span className="strong">{r.patient.full_name}</span><span className="small" lang="la">{r.line}</span></span>
              <Status kind={r.state === 'dispensed' ? 'ok' : r.state === 'partial' ? 'warn' : 'info'}>{t(RX[r.state] ?? 'ph.rx.state.issued')}</Status></li>))}</ul>}
    </section>
  );
}

export function Results({ wp }: { wp: Workplace }) {
  void wp;
  const q = useQuery({ queryKey: ['orders', 'inbox'], queryFn: () => get<OrderDetail[]>('/api/orders/inbox'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  return (
    <>
      <h1>{t('screen.results')}</h1>
      <p className="muted">{t('res.hint')}</p>
      <section className="stack" id="results">
        <h2>{t('res.title')}</h2>
        {q.isPending ? <Skeleton rows={3} /> : q.isError ? <ErrorNote error={q.error} retry={() => void q.refetch()} />
          : !q.data.length ? <Empty icon="flask" title={t('res.empty.title')} text={t('res.empty.text')} />
          : q.data.map(o => <Result key={o.id} o={o} />)}
      </section>
      <Prescriptions />
    </>
  );
}
