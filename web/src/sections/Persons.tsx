import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useState } from 'react';
import { t } from '../i18n';
import { errorText, get, post } from '../lib/api';
import type { Person, Workplace } from '../lib/types';
import { Icon } from '../ui/Icon';
import { Btn, Empty, ErrorNote, Field, Form, Note, Skeleton } from '../ui/kit';
import { useToast } from '../ui/toast';

/* Xodimlar (kadrlar xizmati): roʻyxat va qidiruv, yangi xodim kartasi. Karta — tayinlash arizasidan oldingi qadam. */

export const usePersons = (q: string) => useQuery({ queryKey: ['staff', 'persons', q], queryFn: () => get<{ items: Person[]; more: boolean }>(`/api/staff/persons?q=${encodeURIComponent(q)}`).then(r => r.items), placeholderData: prev => prev });

export function Persons(_: { wp: Workplace }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [q, setQ] = useState('');
  const query = useDeferredValue(q.trim());
  const list = usePersons(query);
  const [name, setName] = useState('');
  const [ident, setIdent] = useState('');
  const [specialty, setSpecialty] = useState('');
  const [category, setCategory] = useState('');
  const create = useMutation({
    mutationFn: () => post<{ id: string; full_name: string }>('/api/staff/persons', { full_name: name.trim(), ident: ident.trim(), specialty: specialty.trim() || null, category: category.trim() || null }),
    onSuccess: async p => { toast(t('person.created', { name: p.full_name })); setName(''); setIdent(''); setSpecialty(''); setCategory(''); await qc.invalidateQueries({ queryKey: ['staff', 'persons'] }); },
  });
  const why = [!name.trim() && t('person.fullName'), ident.length !== 14 && t('person.identShort')].filter((x): x is string => !!x);

  return (
    <><h1>{t('screen.persons')}</h1>
      <div className="cols">
        <section className="stack" aria-label={t('person.list')}>
          <div className="search search--full">
            <Icon name="search" />
            <input className="input" id="person-search" type="search" aria-label={t('person.search')} placeholder={t('person.search')} value={q} onChange={e => setQ(e.target.value)} />
          </div>
          {list.isPending ? <Skeleton rows={4} />
            : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
            : !list.data.length
              ? (query
                ? <Empty icon="search" title={t('person.notFound.title', { q: query })} text={t('person.notFound.text')} />
                : <Empty icon="users" title={t('person.empty.title')} text={t('person.empty.text')} />)
              : <div className="scroll-x"><table className="table" id="persons-table">
                  <thead><tr><th>{t('person.fullName')}</th><th>{t('person.specialty')}</th><th>{t('person.category')}</th></tr></thead>
                  <tbody>{list.data.map(p => <tr key={p.id}><td>{p.full_name}</td><td className="muted">{p.specialty || '—'}</td><td className="muted">{p.category || '—'}</td></tr>)}</tbody>
                </table></div>}
          {list.data?.length === 50 && <p className="small muted">{t('person.limit')}</p>}
        </section>
        <Form onSubmit={() => { if (!why.length) create.mutate(); }} className="card stack" label={t('person.new')}>
          <h2>{t('person.new')}</h2>
          <Field id="person-name" label={t('person.fullName')} value={name} onChange={setName} />
          <Field id="person-ident" label={t('person.ident')} hint={t('person.identHint')} value={ident} onChange={setIdent} inputMode="numeric" pattern={/^\d{0,14}$/} mono />
          <Field id="person-specialty" label={t('person.specialty')} hint={t('common.optional')} value={specialty} onChange={setSpecialty} />
          <Field id="person-category" label={t('person.category')} hint={t('common.optional')} value={category} onChange={setCategory} />
          {create.isError && <Note kind="danger" title={errorText(create.error)} />}
          <Btn level="primary" id="primary" icon="plus" submit busy={create.isPending} why={why}>{t('person.create')}</Btn>
        </Form>
      </div>
    </>
  );
}
