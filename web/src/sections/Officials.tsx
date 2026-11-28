import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { loc, t } from '../i18n';
import { errorText, get, post } from '../lib/api';
import { fmtDate, today } from '../lib/format';
import type { Account, Assignment, Workplace } from '../lib/types';
import { Btn, Empty, ErrorNote, Field, Form, Note, Seg, Select, Skeleton, Status } from '../ui/kit';
import { TempPassword, useTree } from './shared';

/* Rahbarlar va kadrlar xizmati (TZ 5.1): Platforma administratori tuman boʻlimi boshligʻini va kadrlar xizmati
   mutaxassisini toʻgʻridan-toʻgʻri tayinlaydi. Qolgan xodimlar — ariza va rahbar tasdigʻi orqali. */

const OFFICIAL_ROLES = ['role.dept_head', 'role.hr'];
type Created = { assignment_id: string; person_id: string; account: Account | null };

export function Officials(_: { wp: Workplace }) {
  const qc = useQueryClient();
  const tree = useTree();
  const districts = (tree.data ?? []).filter(n => n.type === 'district' && n.status === 'active');
  const [nodeId, setNodeId] = useState('');
  useEffect(() => { if (!districts.some(d => d.id === nodeId) && districts[0]) setNodeId(districts[0].id); }, [districts, nodeId]);
  const [kind, setKind] = useState('head');
  const [name, setName] = useState('');
  const [ident, setIdent] = useState('');
  const [start, setStart] = useState(today());
  const [created, setCreated] = useState<(Created & { name: string }) | null>(null);

  const list = useQuery({ queryKey: ['staff', 'assignments', 'all'], queryFn: () => get<Assignment[]>('/api/staff/assignments') });
  const appoint = useMutation({
    mutationFn: () => post<Created>('/api/staff/officials', { node_id: nodeId, kind, person: { full_name: name.trim(), ident: ident.trim() }, start_date: start }),
    onSuccess: async r => { setCreated({ ...r, name: name.trim() }); setName(''); setIdent(''); await qc.invalidateQueries({ queryKey: ['staff'] }); },
  });
  const why = [!name.trim() && t('person.fullName'), ident.length !== 14 && t('person.identShort'), !start && t('asg.start')].filter((x): x is string => !!x);
  const officials = (list.data ?? []).filter(a => a.position.node_id === nodeId && OFFICIAL_ROLES.includes(a.position.role_code ?? '') && a.status !== 'rejected' && a.status !== 'ended');

  const title = <h1>{t('screen.officials')}</h1>;
  if (tree.isPending) return <>{title}<Skeleton rows={4} /></>;
  if (tree.isError) return <>{title}<ErrorNote error={tree.error} retry={() => void tree.refetch()} /></>;
  if (!districts.length) return <>{title}<Empty icon="building" title={t('officials.noDistrict.title')} text={t('officials.noDistrict.text')} /></>;

  return (
    <>{title}
      <Form onSubmit={() => { if (!why.length) appoint.mutate(); }} className="card stack" label={t('officials.form')}>
        <h2>{t('officials.form')}</h2>
        <Select id="district" label={t('officials.district')} value={nodeId} onChange={v => { setNodeId(v); setCreated(null); }} options={districts.map(d => ({ v: d.id, l: d.name }))} />
        <div className="field"><span className="field__label">{t('officials.kind')}</span>
          <Seg name="kind" label={t('officials.kind')} value={kind} onChange={setKind} options={[{ v: 'head', l: t('officials.kind.head') }, { v: 'hr', l: t('officials.kind.hr') }]} />
        </div>
        <Field id="full-name" label={t('person.fullName')} value={name} onChange={setName} />
        <div className="fields">
          <Field id="ident" label={t('person.ident')} hint={t('person.identHint')} value={ident} onChange={setIdent} inputMode="numeric" pattern={/^\d{0,14}$/} mono />
          <Field id="start" type="date" label={t('asg.start')} value={start} onChange={setStart} />
        </div>
        {appoint.isError && <Note kind="danger" title={errorText(appoint.error)} />}
        <Btn level="primary" id="primary" icon="check" submit busy={appoint.isPending} why={why}>{t('officials.submit')}</Btn>
      </Form>

      {created && (
        <Note kind="ok" title={t('officials.done', { name: created.name })} text={created.account ? t('officials.doneText', { login: created.account.login }) : t('officials.noAccount')} />
      )}

      <section className="stack" aria-label={t('officials.list')}>
        <h2>{t('officials.list')}</h2>
        {list.isPending ? <Skeleton rows={2} />
          : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
          : !officials.length ? <Empty icon="users" title={t('officials.empty.title')} text={t('officials.empty.text')} />
          : officials.map(a => (
            <div className="card stack" key={a.id} data-official={a.person.full_name}>
              <div className="row row--between"><h3>{a.person.full_name}</h3><Status kind="ok">{loc(a.position.title)}</Status></div>
              <dl className="kv">
                <dt>{t('temp.login')}</dt><dd><code className="mono" data-login>{a.account?.login ?? '—'}</code></dd>
                <dt>{t('asg.start')}</dt><dd>{fmtDate(a.start_date)}</dd>
              </dl>
              {a.account && <TempPassword accountId={a.account.id} login={a.account.login} />}
            </div>
          ))}
      </section>
    </>
  );
}
