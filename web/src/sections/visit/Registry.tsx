import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useMemo, useState } from 'react';
import { t, type Key } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Values } from '../../lib/conditions';
import { run as runForm, type FormDesc } from '../../lib/forms';
import { fmtDate, today } from '../../lib/format';
import type { Workplace } from '../../lib/types';
import type { Patient, VisitSummary } from '../../lib/visits';
import { Icon } from '../../ui/Icon';
import { FormView } from './FormView';
import { Btn, Empty, ErrorNote, Field, Form, Note, Seg, Skeleton, Status, Tag } from '../../ui/kit';
import { locAny } from '../../i18n';
import { useToast } from '../../ui/toast';

/* Registratura stoli: bemorni topish yoki roʻyxatga olish va qabulga yozish. Yozilgan bemor hamshira navbatiga tushadi. */

const SEX: Record<string, Key> = { f: 'patient.sex.f', m: 'patient.sex.m' };

type Slot = { time: string; free: boolean };
type Booking = { id: string; patient: { id: string; full_name: string; age: number }; date: string; time: string; source: 'online' | 'registry'; state: 'waiting' | 'taken' | 'cancelled' | 'no_show'; urgent: boolean; can_send: boolean };
const BOOKING_STATE: Record<Booking['state'], Key> = { waiting: 'reg.booking.state.waiting', taken: 'reg.booking.state.taken', cancelled: 'reg.booking.state.cancelled', no_show: 'reg.booking.state.no_show' };

/** Bemor arizasi (form.patient.application) — onlayn yozilishni sinash uchun: bemor kabineti keyingi bosqichda. */
export function Application({ answers, setAnswers, patient }: { answers: Values; setAnswers: (v: Values) => void; patient: Patient }) {
  const form = useQuery({ queryKey: ['descriptions', 'form.patient.application'], queryFn: () => get<{ content: FormDesc }>('/api/descriptions/form.patient.application'), staleTime: Infinity });
  const run = useMemo(() => (form.data ? runForm(form.data.content, answers, patient as unknown as Values, null) : null), [form.data, answers, patient]);
  if (form.isError) return <ErrorNote error={form.error} retry={() => void form.refetch()} />;
  if (!form.data || !run) return <Skeleton rows={3} />;
  return (
    <div className="stack" data-application>
      <FormView item={{ code: 'form.patient.application', form: form.data.content }} answers={answers} run={run}
        set={(_, field, value) => setAnswers(Object.fromEntries(Object.entries({ ...answers, [field]: value }).filter(([, v]) => v !== undefined)) as Values)} />
      {run.results.map((r, i) => <Note key={i} kind="danger" title={locAny(r.text)} />)}
    </div>
  );
}

function Book({ patient, nodeId, onDone }: { patient: Patient; nodeId: string; onDone: () => void }) {
  const toast = useToast();
  const qc = useQueryClient();
  const [purpose, setPurpose] = useState('');
  const [track, setTrack] = useState('');      // ixtiyoriy: hamshira baribir tasdiqlaydi yoki oʻzgartiradi
  const [when, setWhen] = useState<'now' | 'later'>('now');
  const [date, setDate] = useState(today());
  const [time, setTime] = useState('');
  const [online, setOnline] = useState(false);
  const [app, setApp] = useState<Values>({});
  const slots = useQuery({ queryKey: ['bookings', 'slots', nodeId, date], enabled: when === 'later' && !!date, queryFn: () => get<Slot[]>(`/api/bookings/slots?date=${date}&node_id=${nodeId}`) });
  const book = useMutation<unknown>({
    mutationFn: () => when === 'now'
      ? post<VisitSummary>('/api/visits', { patient_id: patient.id, purpose: purpose.trim(), track: track || null })
      : post<Booking>('/api/bookings', { patient_id: patient.id, date, time, source: online ? 'online' : 'registry', application: online ? app : { problem: purpose.trim() } }),
    onSuccess: () => {
      toast(when === 'now' ? t('reg.booked', { name: patient.full_name }) : t('reg.bookedLater', { name: patient.full_name, date: fmtDate(date), time }));
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      onDone();
    },
  });
  const why = [when === 'later' && !time && t('reg.slot')].filter((x): x is string => !!x);
  return (
    <Form onSubmit={() => { if (!why.length) book.mutate(); }} className="card stack enter" label={t('reg.book')}>
      <div className="stack stack--tight"><h2>{t('reg.bookTitle', { name: patient.full_name })}</h2>
        <p className="muted">{t('patient.ageValue', { n: patient.age })} · {t(SEX[patient.sex] ?? 'patient.sex.f')} · {fmtDate(patient.birth_date)}</p></div>
      <div className="field"><span className="field__label">{t('reg.when')}</span>
        <Seg name="book-when" label={t('reg.when')} value={when} onChange={v => { setWhen(v as 'now' | 'later'); setTime(''); }} options={[{ v: 'now', l: t('reg.when.now') }, { v: 'later', l: t('reg.when.later') }]} /></div>
      {when === 'later' && (
        <div className="stack" data-booking-time>
          <Field id="book-date" type="date" label={t('reg.date')} value={date} onChange={v => { setDate(v); setTime(''); }} />
          <div className="field"><span className="field__label">{t('reg.slot')}</span>
            {slots.isPending ? <Skeleton rows={1} /> : slots.isError ? <ErrorNote error={slots.error} retry={() => void slots.refetch()} />
              : !slots.data.length ? <p className="muted">{t('reg.slots.none')}</p>
              : <Seg name="book-slot" label={t('reg.slot')} value={time} onChange={setTime} options={slots.data.filter(s => s.free).map(s => ({ v: s.time, l: s.time }))} />}
          </div>
          <label className="row" htmlFor="book-online"><input type="checkbox" id="book-online" checked={online} onChange={e => setOnline(e.target.checked)} /><span>{t('reg.online')}</span></label>
          {online && <><p className="small muted">{t('reg.onlineHint')}</p><Application answers={app} setAnswers={setApp} patient={patient} /></>}
        </div>
      )}
      {!(when === 'later' && online) && <Field id="book-purpose" label={t('queue.purpose')} hint={t('common.optional')} value={purpose} onChange={setPurpose} autoFocus />}
      {when === 'now' && (
        <div className="field"><span className="field__label">{t('track.title')} <span className="muted small">· {t('common.optional')}</span></span>
          <Seg name="book-track" label={t('track.title')} value={track} onChange={setTrack}
            options={[{ v: '', l: t('track.unknown') }, { v: 'acute', l: t('track.acute') }, { v: 'chronic', l: t('track.chronic') }, { v: 'prevent', l: t('track.prevent') }]} /></div>
      )}
      {book.isError && <Note kind="danger" title={errorText(book.error)} />}
      <div className="row row--top">
        <Btn level="primary" id="primary" icon="check" submit busy={book.isPending} why={why} whyLead={t('common.because')}>{t('reg.book')}</Btn>
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </Form>
  );
}

type TodayItem = { id: string; state: string; urgent: boolean; purpose: string; patient: { id: string; full_name: string; age: number }; booking: { time: string; source: string } | null };
const STAGE: Record<string, Key> = { registry: 'reg.stage.registry', nurse: 'reg.stage.nurse', doctor: 'reg.stage.doctor', emergency: 'reg.stage.emergency', done: 'reg.stage.done', no_show: 'reg.stage.no_show' };

/** Bugungi qabul: har bir bemor hozir qayerda; hamshiraga yetmagan bemor «Kelmadi» deb belgilanadi (qabul yopiladi). */
function Today() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['visits', 'today'], queryFn: () => get<TodayItem[]>('/api/visits/today'), refetchInterval: 15000 });
  const noShow = useMutation({ mutationFn: (id: string) => post<unknown>(`/api/visits/${id}/no-show`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['visits'] }); } });
  return (
    <section className="stack" aria-labelledby="h-today" id="today">
      <h2 id="h-today">{t('reg.today')}</h2>
      {list.isPending ? <Skeleton rows={2} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <p className="muted">{t('reg.today.empty')}</p>
        : <ul className="plain-list card card--list">
            {list.data.map(x => (
              <li key={x.id} className="list-row" data-visit={x.id} data-state={x.state}>
                <span className="grow stack stack--tight">
                  <span className="row"><span className="strong">{x.patient.full_name}</span>{x.urgent && <Status kind="danger">{t('queue.urgent')}</Status>}
                    <Status kind={x.state === 'done' ? 'ok' : x.state === 'no_show' ? 'warn' : x.state === 'emergency' ? 'danger' : 'info'}>{t(STAGE[x.state] ?? 'reg.stage.registry')}</Status></span>
                  {x.purpose && <span className="small muted">{t('queue.purpose')}: {x.purpose}</span>}
                </span>
                {x.state === 'nurse' && <Btn level="text" busy={noShow.isPending} onClick={() => noShow.mutate(x.id)}>{t('reg.noShowVisit')}</Btn>}
              </li>
            ))}
          </ul>}
      {noShow.isError && <Note kind="danger" title={errorText(noShow.error)} />}
    </section>
  );
}

/** Bugungi yozuvlar: onlayn yozilganlarni registratura faqat koʻradi; registratura orqali yozilganlarni hamshiraga yuboradi. */
function Bookings() {
  const qc = useQueryClient();
  const toast = useToast();
  const day = useQuery({ queryKey: ['bookings', 'day'], queryFn: () => get<{ items: Booking[]; later: number }>('/api/bookings/day?all=1'), refetchInterval: 15000 });
  const act = useMutation({
    mutationFn: ({ id, what }: { id: string; what: 'send' | 'cancel' | 'no-show' }) => post<unknown>(`/api/bookings/${id}/${what}`, what === 'cancel' ? { by: 'registry' } : undefined),
    onSuccess: (_, v) => { toast(t(v.what === 'send' ? 'reg.booked' : v.what === 'cancel' ? 'reg.booking.state.cancelled' : 'reg.booking.state.no_show', { name: '' })); void qc.invalidateQueries({ queryKey: ['bookings'] }); },
  });
  const items = day.data?.items ?? [];
  return (
    <section className="stack" aria-labelledby="h-bookings" id="bookings">
      <h2 id="h-bookings">{t('reg.bookings')}</h2>
      {day.isPending ? <Skeleton rows={2} /> : day.isError ? <ErrorNote error={day.error} retry={() => void day.refetch()} />
        : !items.length ? <p className="muted">{t('reg.bookings.empty')}</p>
        : <ul className="plain-list card card--list">
            {items.map(b => (
              <li key={b.id} className="list-row" data-booking={b.id} data-state={b.state}>
                <span className="strong mono">{b.time}</span>
                <span className="grow stack stack--tight">
                  <span className="row"><span className="strong">{b.patient.full_name}</span>
                    <Tag kind={b.source === 'online' ? 'info' : undefined} icon={b.source === 'online' ? 'calendar' : 'user'}>{t(b.source === 'online' ? 'reg.booking.online' : 'reg.booking.registry')}</Tag>
                    {b.urgent && <Status kind="danger">{t('queue.urgent')}</Status>}
                    <Status kind={b.state === 'taken' ? 'ok' : b.state === 'waiting' ? 'info' : 'warn'}>{t(BOOKING_STATE[b.state])}</Status></span>
                  {b.source === 'online' && b.state === 'waiting' && <span className="small muted">{t('reg.booking.onlineNote')}</span>}
                </span>
                {b.state === 'waiting' && <span className="row">
                  {b.can_send && <Btn level="secondary" icon="right" busy={act.isPending} onClick={() => act.mutate({ id: b.id, what: 'send' })}>{t('reg.send')}</Btn>}
                  <Btn level="text" busy={act.isPending} onClick={() => act.mutate({ id: b.id, what: 'no-show' })}>{t('reg.noShow')}</Btn>
                  <Btn level="text" busy={act.isPending} onClick={() => act.mutate({ id: b.id, what: 'cancel' })}>{t('reg.cancel')}</Btn>
                </span>}
              </li>
            ))}
          </ul>}
      {!!day.data?.later && <p className="small muted" data-later>{t('reg.bookings.later', { n: day.data.later })}</p>}
      {act.isError && <Note kind="danger" title={errorText(act.error)} />}
    </section>
  );
}

export function Registry({ wp }: { wp: Workplace }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [q, setQ] = useState('');
  const query = useDeferredValue(q.trim());
  const list = useQuery({ queryKey: ['patients', query], queryFn: () => get<{ items: Patient[]; more: boolean }>(`/api/patients?q=${encodeURIComponent(query)}`), placeholderData: p => p });
  const [booking, setBooking] = useState<Patient | null>(null);
  const [name, setName] = useState('');
  const [sex, setSex] = useState('');
  const [birth, setBirth] = useState('');
  const [pinfl, setPinfl] = useState('');
  const [phone, setPhone] = useState('');
  const [allergies, setAllergies] = useState('');
  const create = useMutation({
    mutationFn: () => post<Patient>('/api/patients', {
      full_name: name.trim(), sex, birth_date: birth, node_id: wp.node?.id ?? '', pinfl: pinfl || null, phone,
      allergies: allergies.split(',').map(x => x.trim()).filter(Boolean),
    }),
    onSuccess: async p => {
      toast(t('reg.created', { name: p.full_name }));
      setName(''); setSex(''); setBirth(''); setPinfl(''); setPhone(''); setAllergies('');
      await qc.invalidateQueries({ queryKey: ['patients'] });
      setBooking(p);
    },
  });
  const why = [!name.trim() && t('person.fullName'), !sex && t('patient.sex'), !birth && t('reg.birth'), birth > today() && t('reg.birthFuture'), pinfl.length > 0 && pinfl.length !== 14 && t('person.identShort')].filter((x): x is string => !!x);
  const canCreate = wp.permissions.includes('patients.manage') && !!wp.node;

  return (
    <><h1>{t('screen.registry')}</h1>
      <div className="cols">
        <section className="stack" aria-label={t('reg.patients')}>
          {booking && <Book key={booking.id} patient={booking} nodeId={wp.node?.id ?? booking.node_id} onDone={() => setBooking(null)} />}
          {wp.permissions.includes('bookings.manage') && <Bookings />}
          <Today />
          <div className="search search--full">
            <Icon name="search" />
            <input className="input" id="patient-search" type="search" aria-label={t('reg.search')} placeholder={t('reg.search')} value={q} onChange={e => setQ(e.target.value)} />
          </div>
          {list.isPending ? <Skeleton rows={4} />
            : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
            : !list.data.items.length
              ? (query ? <Empty icon="search" title={t('reg.notFound.title', { q: query })} text={t('reg.notFound.text')} />
                : <Empty icon="users" title={t('reg.empty.title')} text={t('reg.empty.text')} />)
              : <ul className="plain-list card card--list" id="patients">
                  {list.data.items.map(p => (
                    <li key={p.id} className="list-row" data-patient={p.full_name}>
                      <span className="grow stack stack--tight">
                        <span className="row"><span className="strong">{p.full_name}</span>{p.allergies.length > 0 && <Status kind="danger">{p.allergies.join(', ')}</Status>}</span>
                        <span className="small muted">{t('patient.ageValue', { n: p.age })} · {t(SEX[p.sex] ?? 'patient.sex.f')} · {fmtDate(p.birth_date)}</span>
                      </span>
                      <Btn level="secondary" icon="plus" onClick={() => setBooking(p)}>{t('reg.book')}</Btn>
                    </li>
                  ))}
                </ul>}
          {list.data?.more && <p className="small muted">{t('person.limit')}</p>}
        </section>
        {canCreate
          ? <Form onSubmit={() => { if (!why.length) create.mutate(); }} className="card stack" label={t('reg.new')}>
              <h2>{t('reg.new')}</h2>
              <Field id="patient-name" label={t('person.fullName')} value={name} onChange={setName} />
              <div className="field"><span className="field__label">{t('patient.sex')}</span>
                <Seg name="patient-sex" label={t('patient.sex')} value={sex} onChange={setSex} options={[{ v: 'f', l: t('patient.sex.f') }, { v: 'm', l: t('patient.sex.m') }]} /></div>
              <Field id="patient-birth" type="date" label={t('reg.birth')} value={birth} onChange={setBirth} />
              <Field id="patient-pinfl" label={t('person.ident')} hint={`${t('person.identHint')} · ${t('common.optional')}`} value={pinfl} onChange={setPinfl} inputMode="numeric" pattern={/^\d{0,14}$/} mono />
              <Field id="patient-phone" type="tel" label={t('patient.phone')} hint={`${t('patient.phoneHint')} · ${t('common.optional')}`} value={phone} onChange={setPhone} inputMode="tel" pattern={/^[+\d\s()-]{0,20}$/} mono />
              <Field id="patient-allergies" label={t('patient.allergy')} hint={t('reg.allergiesHint')} value={allergies} onChange={setAllergies} />
              {create.isError && <Note kind="danger" title={errorText(create.error)} />}
              <Btn level={booking ? 'secondary' : 'primary'} id={booking ? 'patient-create' : 'primary'} icon="plus" submit busy={create.isPending} why={why}>{t('reg.create')}</Btn>
            </Form>
          : <Note kind="info" title={t('err.deniedTitle')} text={t('reg.noCreate')} />}
      </div>
    </>
  );
}
