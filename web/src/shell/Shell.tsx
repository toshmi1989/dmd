import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { NavLink, Navigate, useNavigate, useParams } from 'react-router-dom';
import { useRolePicker } from '../auth/RolePicker';
import { useAuth } from '../auth/AuthContext';
import { loc, t, type Key } from '../i18n';
import { recall, remember } from '../lib/storage';
import type { Me, Section, Workplace } from '../lib/types';
import { Appointments } from '../sections/Appointments';
import { Audit } from '../sections/Audit';
import { Descriptions } from '../sections/Descriptions';
import { Later } from '../sections/Later';
import { Norms } from '../sections/Norms';
import { Officials } from '../sections/Officials';
import { Persons } from '../sections/Persons';
import { Fd, Specialist } from '../sections/lab/Fd';
import { ActsScreen } from '../sections/constructor/Acts';
import { BankScreen } from '../sections/constructor/Bank';
import { Constructor } from '../sections/constructor/Constructor';
import { LinksScreen } from '../sections/constructor/Links';
import { CarePatient, CareWork, OutreachScreen } from '../sections/care/Care';
import { District } from '../sections/care/District';
import { AdminHome } from '../sections/AdminHome';
import { Attachments } from '../sections/Attachments';
import { Integrations } from '../sections/Integrations';
import { Overrides } from '../sections/constructor/Overrides';
import { NetworkScreen } from '../sections/network/Network';
import { Indicators } from '../sections/reports/Indicators';
import { PilotBanners, RemarkButton } from '../sections/pilot/Feedback';
import { PilotScreen } from '../sections/pilot/Pilot';
import { Lab } from '../sections/lab/Lab';
import { HnReqsScreen, PhMovesScreen, PhReqsScreen, PhRxScreen, PhStockScreen, RequestsScreen } from '../sections/pharmacy/Pharmacy';
import { Courier, Incoming, Qc } from '../sections/lab/Logistics';
import { Results } from '../sections/lab/Results';
import { Registry } from '../sections/visit/Registry';
import { Visits } from '../sections/visit/Visits';
import { Structure } from '../sections/Structure';
import { Vacancies } from '../sections/Vacancies';
import { BasisTip } from '../ui/BasisTip';
import { Icon, isIcon } from '../ui/Icon';
import { get } from '../lib/api';
import type { Notice } from '../lib/constructor';
import { Btn, Empty, Note, Select } from '../ui/kit';
import { Access } from '../sections/Access';
import { VoiceSettings } from '../sections/VoiceSettings';

/* B. Qobiq: chapda — ish joyining boʻlimlari (ish joyi lavozim roli bilan belgilanadi), oʻngda — boʻlim ekrani.
   Mijoz faqat ish joyida sanalgan boʻlimlarni koʻrsatadi; ruxsatni baribir server tekshiradi. */

const SECTIONS: Record<string, { wide?: boolean; view: (p: { wp: Workplace }) => JSX.Element }> = {
  structure: { wide: true, view: Structure },
  officials: { view: Officials },
  persons: { wide: true, view: Persons },
  vacancies: { wide: true, view: Vacancies },
  appointments: { view: Appointments },
  audit: { wide: true, view: Audit },
  descriptions: { wide: true, view: Descriptions },
  constructor: { wide: true, view: Constructor },   // konstruktor: paketlar, qoralamalar, eʼlon, qaytarish
  bank: { wide: true, view: BankScreen },           // savollar banki: «savol × kimga»
  referrals: { wide: true, view: ({ wp }) => <NetworkScreen wp={wp} box="out" /> },   // chiquvchi yoʻllanmalar
  net_in: { wide: true, view: ({ wp }) => <NetworkScreen wp={wp} box="in" /> },        // kiruvchi yoʻllanmalar
  admin_home: { wide: true, view: AdminHome },     // administrator bosh sahifasi: qadamlar, vazifalar, eʼtibor
  district: { wide: true, view: District },          // mening uchastkam: biriktirilgan aholi, reja, koʻrsatkichlar
  care_work: { wide: true, view: CareWork },         // ish roʻyxati: patronaj, dispanser, emlash
  care_patient: { wide: true, view: CarePatient },   // bemor kuzatuv kartasi
  outreach: { wide: true, view: OutreachScreen },    // sayyor xizmat
  attachments: { wide: true, view: Attachments },   // biriktirish arizalari
  integrations: { wide: true, view: Integrations }, // integratsiyalar: navbat, adapterlar
  voice: { view: VoiceSettings },                   // ovozli yordamchi va Telegram boti sozlamalari
  overrides: { wide: true, view: Overrides },       // muassasa sozlamalari: tarmoq → tur → muassasa
  indicators: { wide: true, view: Indicators },     // koʻrsatkichlar va hisobotlar
  pilot: { wide: true, view: PilotScreen },         // pilot: mezonlar, izohlar, sozlama
  acts: { wide: true, view: ActsScreen },           // hujjatlar reyestri va qamrov
  links: { wide: true, view: LinksScreen },         // bogʻlanishlar paneli
  norms: { wide: true, view: Norms },
  access: { view: Access },
  queue: { wide: true, view: Visits },      // hamshira: navbat va shifokorgacha koʻrik
  visit: { wide: true, view: Visits },
  lab: { wide: true, view: Lab },
  ph_rx: { wide: true, view: PhRxScreen },
  ph_stock: { wide: true, view: PhStockScreen },
  ph_reqs: { wide: true, view: PhReqsScreen },
  ph_moves: { wide: true, view: PhMovesScreen },
  hn_reqs: { wide: true, view: HnReqsScreen },
  requests: { wide: true, view: RequestsScreen },
  incoming: { wide: true, view: Incoming },   // markaziy laboratoriya: kelgan namunalarni qabul qilish
  qc: { wide: true, view: Qc },               // kundalik ichki nazorat va voz kechishlar hisoboti
  courier: { wide: true, view: Courier },     // kuryer: namunalarni tashish           // laborant: tahlillar navbati va natijalar
  specialist: { wide: true, view: Specialist },   // mutaxassis: yoʻllangan bemorlar va xulosa
  fd: { wide: true, view: Fd },             // funksional diagnostika: bayonnomalar
  results: { wide: true, view: Results },   // shifokor: kelgan natijalarni koʻrib chiqish      // shifokor: navbat, kartalar tarixi va koʻrik
};

const WP_KEY = 'dmd.workplace';
const GROUP: Record<string, Key> = { start: 'nav.group.start', org: 'nav.group.org', work: 'nav.group.work', access: 'nav.group.access', ops: 'nav.group.ops', expert: 'nav.group.expert' };

/* Menyu guruhlari: boʻlimda «group» boʻlsa — sarlavha ostida; guruhsizlari — avvalgidek roʻyxat. «Mutaxassislar uchun» guruhi yigʻilgan holda. */
function groupsOf(sections: Section[]): { code: string; items: Section[] }[] {
  const out: { code: string; items: Section[] }[] = [];
  for (const s of sections) {
    const g = s.group ?? '';
    const last = out.find(x => x.code === g);
    if (last) last.items.push(s); else out.push({ code: g, items: [s] });
  }
  return out;
}

/* Texnik kodlar (rol.nurse, form.…) oddiy foydalanuvchiga keraksiz: yashirin, mutaxassis xohlasa yoqadi. */
const TECH_KEY = 'dmd.tech';
function TechToggle() {
  const [on, setOn] = useState(() => recall(TECH_KEY) === 'on');
  useEffect(() => { document.documentElement.dataset['tech'] = on ? 'on' : 'off'; }, [on]);
  return <label className="row small" htmlFor="tech-toggle"><input type="checkbox" id="tech-toggle" checked={on} onChange={e => { setOn(e.target.checked); remember(TECH_KEY, e.target.checked ? 'on' : 'off'); }} /><span>{t('nav.tech')}</span></label>;
}

/* Sahifa asosi: boʻlim (wp.kod#boʻlim), ish joyi va rol — qaysi birida asos bor, oʻshalar. */
const pageBasis = (wp: Workplace, code: string): string[] => [`${wp.workplace?.code}#${code}`, wp.workplace?.code ?? '', wp.role];

export function Shell({ me }: { me: Me }) {
  const { logout } = useAuth();
  const notices = useQuery({ queryKey: ['cn', 'notices'], queryFn: () => get<Notice[]>('/api/constructor/notices'), refetchInterval: 30_000, retry: false });
  const { code } = useParams();
  const navigate = useNavigate();
  const switchable = !!useRolePicker().data;      // sinov rejimi: rolni tezda almashtirish
  const usable = me.workplaces.filter(w => w.workplace);
  const [grant, setGrant] = useState<string>(() => {
    const saved = recall(`${WP_KEY}.${me.account.id}`);
    return usable.find(w => w.grant_id === saved)?.grant_id ?? usable[0]?.grant_id ?? '';
  });
  const wp = usable.find(w => w.grant_id === grant) ?? usable[0];
  const sections = wp?.workplace?.sections ?? [];
  const current = sections.find(s => s.code === code);
  useEffect(() => { document.title = current ? `${loc(current.title)} — ${t('app.name')}` : t('app.name'); }, [current]);

  const first = sections[0];
  if (wp && first && !current) return <Navigate to={`/s/${first.code}`} replace />;
  const known = current ? SECTIONS[current.code] : undefined;
  const View = known?.view;

  return (
    <div className="shell">
      <aside className="side">
        <div className="brand"><span className="brand__mark"><Icon name="heart" /></span><span>{t('app.name')}</span></div>
        {wp && <div className="stack stack--tight side__wp">
          {usable.length > 1
            ? <Select id="workplace" label={t('shell.workplace')} value={wp.grant_id} onChange={v => { setGrant(v); remember(`${WP_KEY}.${me.account.id}`, v); }}
                options={usable.map(w => ({ v: w.grant_id, l: [loc(w.workplace?.title), w.node?.name].filter(Boolean).join(' — ') }))} />
            : <><p className="label-caps">{t('shell.workplace')}</p><p className="strong row" id="workplace-title">{loc(wp.workplace?.title)}<BasisTip start codes={[wp.workplace?.code ?? '', wp.role]} /></p></>}
        </div>}
        <nav className="side__nav" aria-label={t('nav.label')}>
          {groupsOf(sections).map(g => {
            const links = g.items.map(s => <NavLink key={s.code} to={`/s/${s.code}`} title={loc(s.hint) || undefined}><Icon name={isIcon(s.icon) ? s.icon : 'doc'} /><span>{loc(s.title)}</span></NavLink>);
            if (!g.code) return <div key="_" className="side__group">{links}</div>;
            if (g.code === 'expert') return (
              <details key={g.code} className="side__group side__group--expert" open={g.items.some(s => s.code === current?.code)}>
                <summary className="label-caps">{t(GROUP[g.code] ?? 'nav.group.other')}</summary>{links}</details>);
            return <div key={g.code} className="side__group" data-group={g.code}><p className="label-caps side__group-title">{t(GROUP[g.code] ?? 'nav.group.other')}</p>{links}</div>;
          })}
        </nav>
        <div className="side__user">
          <p className="strong" id="user-name">{me.account.display_name}</p>
          {wp && <p className="small muted">{loc(wp.role_title)}{wp.node ? ` · ${wp.node.name}` : ''}</p>}
          {switchable && <Btn level="secondary" icon="refresh" id="switch-role" onClick={() => navigate('/roles')}>{t('roles.switch')}</Btn>}
          <RemarkButton wp={wp} where={current?.code ?? ''} />
          {wp?.permissions.some(p => p === 'registry.manage') && <TechToggle />}
          <Btn level="text" icon="lock" id="logout" onClick={() => void logout()}>{t('common.logout')}</Btn>
        </div>
      </aside>
      <main className="main">
        <PilotBanners />
        {notices.data?.map(n => <Note key={n.id} kind="warn" title={t('cn.notice', { title: n.title, n: n.minutes })} />)}
        <div className={`page${known?.wide || current?.code === 'home' ? ' page--wide' : ''} screen-enter`} key={`${wp?.grant_id}:${current?.code}`}>
          {!wp || !first
            ? <><h1>{t('shell.noWorkplaceTitle')}</h1><Empty icon="lock" title={t('shell.noWorkplaceTitle')} text={t('shell.noWorkplaceText')} /></>
            // «home» — umumiy ish joyining bosh sahifasi; qabulga yozish huquqi bor xodim uchun bu registratura stoli.
            : current && <>{current.code !== 'admin_home' && (current.hint
                ? <p className="page-hint" data-hint={current.code}><Icon name="info" sm />{loc(current.hint)}<BasisTip start codes={pageBasis(wp, current.code)} /></p>
                : <p className="page-hint page-hint--bare"><BasisTip start codes={pageBasis(wp, current.code)} /></p>)}{View ? <View wp={wp} /> : current.code === 'home' && wp.permissions.includes('visits.create') ? <Registry wp={wp} /> : <Later title={loc(current.title)} />}</>}
        </div>
      </main>
    </div>
  );
}
