import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useState } from 'react';
import { t, type Key } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDate, today } from '../../lib/format';
import type { Workplace } from '../../lib/types';
import type { Patient, VisitSummary } from '../../lib/visits';
import { Icon } from '../../ui/Icon';
import { Btn, Empty, ErrorNote, Field, Form, Note, Seg, Skeleton, Status } from '../../ui/kit';
import { useToast } from '../../ui/toast';

/* Registratura stoli: bemorni topish yoki roʻyxatga olish va qabulga yozish. Yozilgan bemor hamshira navbatiga tushadi. */

const SEX: Record<string, Key> = { f: 'patient.sex.f', m: 'patient.sex.m' };

function Book({ patient, onDone }: { patient: Patient; onDone: () => void }) {
  const toast = useToast();
  const [purpose, setPurpose] = useState('');
  const book = useMutation({
    mutationFn: () => post<VisitSummary>('/api/visits', { patient_id: patient.id, purpose: purpose.trim() }),
    onSuccess: () => { toast(t('reg.booked', { name: patient.full_name })); onDone(); },
  });
  return (
    <Form onSubmit={() => book.mutate()} className="card stack enter" label={t('reg.book')}>
      <div className="stack stack--tight"><h2>{t('reg.bookTitle', { name: patient.full_name })}</h2>
        <p className="muted">{t('patient.ageValue', { n: patient.age })} · {t(SEX[patient.sex] ?? 'patient.sex.f')} · {fmtDate(patient.birth_date)}</p></div>
      <Field id="book-purpose" label={t('queue.purpose')} hint={t('common.optional')} value={purpose} onChange={setPurpose} autoFocus />
      {book.isError && <Note kind="danger" title={errorText(book.error)} />}
      <div className="row row--top">
        <Btn level="primary" id="primary" icon="check" submit busy={book.isPending}>{t('reg.book')}</Btn>
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </Form>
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
  const [allergies, setAllergies] = useState('');
  const create = useMutation({
    mutationFn: () => post<Patient>('/api/patients', {
      full_name: name.trim(), sex, birth_date: birth, node_id: wp.node?.id ?? '', pinfl: pinfl || null,
      allergies: allergies.split(',').map(x => x.trim()).filter(Boolean),
    }),
    onSuccess: async p => {
      toast(t('reg.created', { name: p.full_name }));
      setName(''); setSex(''); setBirth(''); setPinfl(''); setAllergies('');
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
          {booking && <Book key={booking.id} patient={booking} onDone={() => setBooking(null)} />}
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
              <Field id="patient-allergies" label={t('patient.allergy')} hint={t('reg.allergiesHint')} value={allergies} onChange={setAllergies} />
              {create.isError && <Note kind="danger" title={errorText(create.error)} />}
              <Btn level={booking ? 'secondary' : 'primary'} id={booking ? 'patient-create' : 'primary'} icon="plus" submit busy={create.isPending} why={why}>{t('reg.create')}</Btn>
            </Form>
          : <Note kind="info" title={t('err.deniedTitle')} text={t('reg.noCreate')} />}
      </div>
    </>
  );
}
