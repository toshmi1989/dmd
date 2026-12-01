import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { t, type Key } from '../i18n';
import { get } from '../lib/api';
import type { CnPackageFull } from '../lib/constructor';
import { recall, remember } from '../lib/storage';
import type { Assignment, OrgNode, Workplace } from '../lib/types';
import { Icon, type IconName } from '../ui/Icon';
import { Btn, Status } from '../ui/kit';

/* Administrator bosh sahifasi: dasturchi boʻlmagan odam uchun — «nimadan boshlash» qadamlari, «nima qilmoqchisiz» tugmalari va «eʼtibor talab qiladi» roʻyxati. */

const CLINICS = ['clinic1', 'clinic2', 'branch'];
const opt = <T,>(url: string) => () => get<T>(url).catch(() => null);

type Step = { key: Key; text: Key; done: boolean | null; to: string; action: Key };
type Task = { icon: IconName; title: Key; text: Key; to: string };

const TASKS: Task[] = [
  { icon: 'plus', title: 'home.task.clinic', text: 'home.task.clinicText', to: 'structure' },
  { icon: 'users', title: 'home.task.head', text: 'home.task.headText', to: 'officials' },
  { icon: 'edit', title: 'home.task.sections', text: 'home.task.sectionsText', to: 'constructor:pages' },
  { icon: 'list', title: 'home.task.questions', text: 'home.task.questionsText', to: 'constructor' },
  { icon: 'check', title: 'home.task.who', text: 'home.task.whoText', to: 'constructor:bank' },
  { icon: 'doc', title: 'home.task.reports', text: 'home.task.reportsText', to: 'indicators' },
  { icon: 'lock', title: 'home.task.access', text: 'home.task.accessText', to: 'access' },
  { icon: 'clock', title: 'home.task.audit', text: 'home.task.auditText', to: 'audit' },
];

export function AdminHome({ wp }: { wp: Workplace }) {
  void wp;
  const navigate = useNavigate();
  // «constructor:bank» — konstruktorning kerakli yorligʻi bilan ochiladi.
  const go = (to: string) => { const [code, tab] = to.split(':'); if (tab) remember('cn.tab', tab); navigate(`/s/${code}`); };
  const tree = useQuery({ queryKey: ['home', 'tree'], queryFn: opt<OrgNode[]>('/api/org/tree') });
  const staff = useQuery({ queryKey: ['home', 'assign'], queryFn: opt<Assignment[]>('/api/staff/assignments') });
  const access = useQuery({ queryKey: ['home', 'access'], queryFn: opt<{ test_login: boolean; patient_cabinet: boolean }>('/api/access') });
  const working = recall('cn.working');
  const pkg = useQuery({ queryKey: ['home', 'pkg', working], queryFn: opt<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
  const attach = useQuery({ queryKey: ['home', 'attach'], queryFn: opt<unknown[]>('/api/patients/attachments/queue?state=pending') });
  const integ = useQuery({ queryKey: ['home', 'integ'], queryFn: opt<{ adapters: { title: string; dead: number; queued: number; online: boolean }[] }>('/api/integrations') });
  const conflicts = useQuery({ queryKey: ['home', 'conflicts'], queryFn: opt<unknown[]>('/api/overrides/conflicts') });

  const nodes = (tree.data ?? []).filter(n => n.status !== 'archived');
  const districts = nodes.filter(n => n.type === 'district').length;
  const clinics = nodes.filter(n => CLINICS.includes(n.type));
  const withPop = clinics.filter(n => typeof n.params['population'] === 'number' && (n.params['population'] as number) > 0).length;
  const officials = (staff.data ?? []).filter(a => ['role.dept_head', 'role.hr'].includes(a.position.role_code ?? '') && a.status === 'approved').length;
  const loaded = tree.isFetched && staff.isFetched && access.isFetched;
  const steps: Step[] = [
    { key: 'home.step.regions', text: 'home.step.regionsText', done: loaded ? districts > 0 : null, to: 'structure', action: 'home.go.structure' },
    { key: 'home.step.clinics', text: 'home.step.clinicsText', done: loaded ? clinics.length > 0 && withPop === clinics.length : null, to: 'structure', action: 'home.go.structure' },
    { key: 'home.step.heads', text: 'home.step.headsText', done: loaded ? officials > 0 : null, to: 'officials', action: 'home.go.officials' },
    { key: 'home.step.screens', text: 'home.step.screensText', done: null, to: 'constructor', action: 'home.go.constructor' },
    { key: 'home.step.live', text: 'home.step.liveText', done: loaded && access.data ? !access.data.test_login && !access.data.patient_cabinet : null, to: 'access', action: 'home.go.access' },
  ];
  const attention: { text: string; to: string; kind: 'warn' | 'danger' | 'info' }[] = [];
  if (pkg.data && pkg.data.state === 'draft' && pkg.data.drafts.length) attention.push({ text: t('home.att.package', { n: pkg.data.drafts.length }), to: 'constructor', kind: 'warn' });
  if (attach.data?.length) attention.push({ text: t('home.att.attach', { n: attach.data.length }), to: 'attachments', kind: 'info' });
  for (const a of integ.data?.adapters ?? []) {
    if (a.dead) attention.push({ text: t('home.att.dead', { name: a.title, n: a.dead }), to: 'integrations', kind: 'danger' });
    if (!a.online) attention.push({ text: t('home.att.offline', { name: a.title }), to: 'integrations', kind: 'warn' });
  }
  if (conflicts.data?.length) attention.push({ text: t('home.att.conflicts', { n: conflicts.data.length }), to: 'constructor:overrides', kind: 'warn' });
  if (access.data?.test_login) attention.push({ text: t('home.att.testLogin'), to: 'access', kind: 'warn' });

  return (
    <div className="stack stack--loose" id="admin-home">
      <h1>{t('home.title')}</h1>
      <p className="muted">{t('home.lead')}</p>

      <section className="stack" aria-labelledby="h-steps"><h2 id="h-steps">{t('home.steps')}</h2>
        <ol className="plain-list stack stack--tight" id="home-steps">{steps.map((s, i) => (
          <li key={s.key} className="card row row--between" data-step={s.key} data-done={s.done === null ? 'na' : s.done ? 'yes' : 'no'}>
            <span className="row"><span className="step-no">{s.done ? <Icon name="check" /> : i + 1}</span>
              <span className="stack stack--tight"><span className="strong">{t(s.key)}</span><span className="small muted">{t(s.text)}</span></span></span>
            <span className="row">{s.done === true && <Status kind="ok">{t('home.done')}</Status>}{s.done === false && <Status kind="warn">{t('home.todo')}</Status>}
              <Btn level={s.done === false ? 'secondary' : 'text'} icon="right" onClick={() => go(s.to)}>{t(s.action)}</Btn></span>
          </li>))}</ol>
      </section>

      <section className="stack" aria-labelledby="h-tasks"><h2 id="h-tasks">{t('home.tasks')}</h2>
        <div className="tiles" id="home-tasks">{TASKS.map(x => (
          <button key={x.title} type="button" className="tile" data-task={x.title} onClick={() => go(x.to)}>
            <Icon name={x.icon} /><span className="strong">{t(x.title)}</span><span className="small muted">{t(x.text)}</span></button>))}</div>
      </section>

      <section className="stack" aria-labelledby="h-att"><h2 id="h-att">{t('home.attention')}</h2>
        {attention.length === 0 ? <p className="muted" id="home-calm">{t('home.calm')}</p>
          : <ul className="plain-list stack stack--tight" id="home-attention">{attention.map((a, i) => (
            <li key={i} className="card row row--between"><Status kind={a.kind}>{a.text}</Status><Btn level="text" icon="right" onClick={() => go(a.to)}>{t('home.open')}</Btn></li>))}</ul>}
      </section>
    </div>
  );
}
