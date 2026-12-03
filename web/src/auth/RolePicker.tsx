import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { ApiError, get, post } from '../lib/api';
import { loc } from '../i18n';
import type { Key } from '../i18n/uz';
import type { Text } from '../lib/forms';
import { remember } from '../lib/storage';
import { Icon, type IconName } from '../ui/Icon';
import { Confirm, Note, Skeleton, Tag } from '../ui/kit';
import { QUEUE_POLL_SECONDS } from '../lib/visits';
import { useAuth } from './AuthContext';
import { BasisTip } from '../ui/BasisTip';

/* Sinov rejimida kirish: rolni tanlash (parolsiz). Rollar viloyat → tuman → muassasa boʻyicha guruhlangan.
   Server buni faqat DMD_TEST_LOGIN=1 boʻlganda beradi; aks holda 404 va oddiy login/parol shakli koʻrinadi.
   Administrator (requires_password) roʻyxatda yoʻq — u faqat login va parol bilan kiradi. */

export type PickerItem = { grant_id: string; account_id: string; person: string; role_code: string; role_title: Text; path: { id: string; name: string; type: string }[] };

/** null — rejim oʻchiq (404); undefined — hali yuklanmoqda. */
export function useRolePicker() {
  return useQuery({
    queryKey: ['auth', 'test-roles'],
    queryFn: async (): Promise<PickerItem[] | null> => {
      if (!(await get<{ test_login: boolean }>('/api/auth/mode')).test_login) return null;
      try { return (await get<{ items: PickerItem[] }>('/api/auth/test-roles')).items; }
      catch (e) { if (e instanceof ApiError && e.status === 404) return null; throw e; }
    },
    staleTime: 15_000,
    retry: false,
  });
}

export const WP_KEY = 'dmd.workplace';

type PathNode = PickerItem['path'][number];
const TYPE_LABEL: Record<string, Key> = { hospital: 'roles.type.hospital', clinic2: 'roles.type.clinic2', clinic1: 'roles.type.clinic1', branch: 'roles.type.branch', department: 'roles.type.department', team: 'roles.type.team', room: 'roles.type.room' };
const group = <K extends string | null>(items: PickerItem[], key: (i: PickerItem) => K): Map<K, PickerItem[]> => {
  const m = new Map<K, PickerItem[]>();
  for (const it of items) { const k = key(it); m.set(k, [...(m.get(k) ?? []), it]); }
  return m;
};
const byRole = (a: PickerItem, b: PickerItem) => loc(a.role_title).localeCompare(loc(b.role_title), 'uz') || a.person.localeCompare(b.person, 'uz');

/* Lavozim turlari: kartada rollar shu turlar boʻyicha guruhlanadi, yuqorida — tur boʻyicha filtr. Diagnostika kabinetlari (EKG/ExoKG, UTT,
   rentgen) va laboratoriya — alohida guruh. Roʻyxatda yoʻq yangi rol — «boshqalar». */
type Cat = 'doctor' | 'nurse' | 'diag' | 'service' | 'admin' | 'other';
const CATS: { c: Cat; label: Key; icon: IconName }[] = [
  { c: 'doctor', label: 'roles.cat.doctor', icon: 'heart' }, { c: 'nurse', label: 'roles.cat.nurse', icon: 'users' }, { c: 'diag', label: 'roles.cat.diag', icon: 'flask' },
  { c: 'service', label: 'roles.cat.service', icon: 'list' }, { c: 'admin', label: 'roles.cat.admin', icon: 'building' }, { c: 'other', label: 'roles.cat.other', icon: 'user' },
];
const ROLE_CAT: Record<string, Cat> = {
  'role.family_doctor': 'doctor', 'role.specialist': 'doctor', 'role.hospital_doctor': 'doctor', 'role.day_hospital_doctor': 'doctor',
  'role.nurse': 'nurse', 'role.patronage_nurse': 'nurse', 'role.head_nurse': 'nurse',
  'role.fd_doctor': 'diag', 'role.us_doctor': 'diag', 'role.radiologist': 'diag', 'role.lab': 'diag', 'role.lab_head': 'diag',
  'role.registry': 'service', 'role.pharmacist': 'service', 'role.courier': 'service', 'role.hr': 'service',
  'role.clinic_head': 'admin', 'role.dept_head': 'admin', 'role.inst_admin': 'admin', 'role.methodist': 'admin', 'role.auditor': 'admin', 'role.platform_admin': 'admin',
};
const catOf = (it: PickerItem): Cat => ROLE_CAT[it.role_code] ?? 'other';

/* Demo-navbat: qaysi rolni bemor kutmoqda (karta miltillaydi). Server faqat sinov rejimida beradi; xato boʻlsa — miltillash yoʻq, xolos. */
type Waiting = Record<string, number>;
function useWaiting() {
  return useQuery({ queryKey: ['demo', 'waiting'], queryFn: async () => (await get<{ items: Waiting }>('/api/demo/waiting')).items, refetchInterval: QUEUE_POLL_SECONDS * 1000 / 3, retry: false });
}

/** Barcha demo harakatlarni tiklash: demo-bemorlar (PINFL «8» bilan) va ularning tashriflari oʻchiriladi, registraturada navbat qaytadan. */
function DemoReset() {
  const qc = useQueryClient();
  const reset = useMutation({ mutationFn: () => post<{ removed: number; patients: number; clinics: number }>('/api/demo/reset'),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['demo', 'waiting'] }); } });
  return (
    <div className="stack stack--tight" id="demo-reset">
      <div className="row row--between rp-demo">
        <p className="small muted grow">{t('roles.demo.hint')}</p>
        <Confirm id="demo-reset-btn" level="secondary" icon="refresh" label={t('roles.demo.reset')} question={t('roles.demo.question')} yes={t('roles.demo.yes')} busy={reset.isPending} onYes={() => reset.mutate()} />
      </div>
      {reset.isSuccess && <Note kind="ok" title={t('roles.demo.done', { n: reset.data.patients, c: reset.data.clinics })} />}
      {reset.isError && <Note kind="danger" title={t('roles.error')} text={reset.error instanceof ApiError ? reset.error.code : undefined} />}
    </div>
  );
}

/** Bitta muassasa (yoki tuman boshqaruvi) kartasi: tepada nomi va turi, ostida rollar — har biri alohida qator: lavozim va xodim. */
function PlaceCard({ title, type, items, pick, busy, currentAccount, waiting }: { title: string; type?: string; items: PickerItem[]; pick: (it: PickerItem) => void; busy: string | null; currentAccount?: string; waiting: Waiting }) {
  return (
    <section className="card stack stack--tight rp-card" data-place={title} aria-label={title}>
      <header className="row row--between rp-card__head">
        <h4 className="rp-card__title">{title}</h4>
        {type && TYPE_LABEL[type] ? <Tag>{t(TYPE_LABEL[type]!)}</Tag> : null}
      </header>
      {CATS.map(({ c, label, icon }) => {
        const list = items.filter(it => catOf(it) === c);
        if (!list.length) return null;
        return (
      <div key={c} className="stack stack--tight rp-cat" data-cat={c}>
      <p className="rp-cat__title"><Icon name={icon} sm />{t(label)}</p>
      <ul className="plain-list rp-roles">
        {[...list].sort(byRole).map(it => {
          // Chuqurroq tugun (brigada, kabinet) boʻlsa — nomi kichik yozuvda.
          const deeper = it.path.slice(3).map(p => p.name).join(' › ');
          return (
            <li key={it.grant_id}>
              <button type="button" className="rp-role" data-cat={catOf(it)} data-account={it.account_id} aria-current={currentAccount === it.account_id ? 'true' : undefined} aria-busy={busy === it.grant_id || undefined}
                data-waiting={waiting[it.grant_id] ? waiting[it.grant_id] : undefined} onClick={() => pick(it)}>
                <Icon name="user" sm />
                <span className="rp-role__text"><span className="rp-role__title">{loc(it.role_title)}</span><span className="rp-role__person">{it.person}{deeper ? ` · ${deeper}` : ''}</span></span>
                {waiting[it.grant_id] ? <span className="rp-wait" role="status">{t('roles.waiting', { n: waiting[it.grant_id]! })}</span> : null}
                <Icon name="right" sm />
              </button>
              <BasisTip codes={[it.role_code]} />
            </li>
          );
        })}
      </ul>
      </div>);
      })}
    </section>
  );
}

/** Rollar daraxti: viloyat → tuman → muassasalar (kartalar). Qidiruv xodim, lavozim yoki joy nomi boʻyicha. */
export function RoleList({ items, onPicked, currentAccount }: { items: PickerItem[]; onPicked: () => void; currentAccount?: string }) {
  const { refresh } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [q, setQ] = useState('');
  const [cat, setCat] = useState<Cat | 'all' | 'waiting'>('all');
  const waiting = useWaiting().data ?? {};
  const waitingCount = items.filter(it => waiting[it.grant_id]).length;
  async function pick(it: PickerItem) {
    if (busy) return;
    setBusy(it.grant_id); setError(null);
    try {
      await post('/api/auth/test-login', { account_id: it.account_id });
      remember(`${WP_KEY}.${it.account_id}`, it.grant_id);      // koʻp rolli xodim: aynan tanlangan rol ochiladi
      await refresh();
      onPicked();
    } catch (e) { setError(e); } finally { setBusy(null); }
  }
  if (!items.length) return <Note kind="info" title={t('roles.empty.title')} text={t('roles.empty.text')} />;
  const needle = q.trim().toLowerCase();
  const shown = items.filter(it => (cat === 'all' || (cat === 'waiting' ? !!waiting[it.grant_id] : catOf(it) === cat)) && (!needle || [it.person, loc(it.role_title), ...it.path.map(p => p.name)].join(' ').toLowerCase().includes(needle)));
  const present = CATS.filter(x => items.some(it => catOf(it) === x.c));
  const platform = shown.filter(it => it.path.length === 0);
  const regions = group(shown.filter(it => it.path.length > 0), it => it.path[0]!.id);
  const nameOf = (list: PickerItem[], depth: number): PathNode => list[0]!.path[depth]!;

  return (
    <div className="stack stack--loose rp" id="role-list">
      <label className="field" htmlFor="role-search">
        <span className="sr">{t('roles.search')}</span>
        <input className="input" id="role-search" type="search" autoComplete="off" placeholder={t('roles.search')} value={q} onChange={e => setQ(e.target.value)} />
      </label>
      <DemoReset />
      <div className="row rp-filter" role="group" aria-label={t('roles.filter')}>
        <button type="button" className="chip" aria-pressed={cat === 'all'} data-rp-cat="all" onClick={() => setCat('all')}>{t('roles.cat.all')} · {items.length}</button>
        {present.map(x => <button key={x.c} type="button" className="chip" aria-pressed={cat === x.c} data-rp-cat={x.c} onClick={() => setCat(x.c)}><Icon name={x.icon} sm />{t(x.label)} · {items.filter(it => catOf(it) === x.c).length}</button>)}
        {waitingCount > 0 && <button type="button" className="chip" aria-pressed={cat === 'waiting'} data-rp-cat="waiting" onClick={() => setCat('waiting')}><Icon name="clock" sm />{t('roles.cat.waiting')} · {waitingCount}</button>}
      </div>
      {error ? <Note kind="danger" title={t('roles.error')} text={error instanceof ApiError ? error.code : undefined} /> : null}
      {!shown.length && <p className="muted" data-roles-none>{t('roles.none')}</p>}
      {platform.length > 0 && (
        <section className="stack stack--tight" aria-label={t('roles.platform')}>
          <h2 className="rp-region">{t('roles.platform')}</h2>
          <div className="rp-grid"><PlaceCard title={t('roles.platformRoles')} items={platform} pick={it => void pick(it)} busy={busy} currentAccount={currentAccount} waiting={waiting} /></div>
        </section>
      )}
      {[...regions.entries()].map(([rid, rlist]) => (
        <section key={rid} className="stack stack--tight" data-region={nameOf(rlist, 0).name}>
          <h2 className="rp-region">{nameOf(rlist, 0).name}</h2>
          {[...group(rlist, it => it.path[1]?.id ?? '').entries()].map(([did, dlist]) => {
            const district = dlist[0]!.path[1];
            const own = dlist.filter(it => it.path.length <= (district ? 2 : 1));
            const places = group(dlist.filter(it => it.path.length > (district ? 2 : 1)), it => it.path[2]?.id ?? '');
            return (
              <div key={did} className="stack stack--tight rp-district" data-district={district?.name ?? ''}>
                {district && <h3 className="rp-district__title">{district.name}<span className="muted small"> · {t('roles.count', { n: dlist.length })}</span></h3>}
                <div className="rp-grid">
                  {own.length > 0 && <PlaceCard title={district ? t('roles.management') : nameOf(rlist, 0).name} items={own} pick={it => void pick(it)} busy={busy} currentAccount={currentAccount} waiting={waiting} />}
                  {[...places.entries()].map(([pid, plist]) => <PlaceCard key={pid} title={nameOf(plist, 2).name} type={nameOf(plist, 2).type} items={plist} pick={it => void pick(it)} busy={busy} currentAccount={currentAccount} waiting={waiting} />)}
                </div>
              </div>
            );
          })}
        </section>
      ))}
    </div>
  );
}

export function RolePickerSkeleton() { return <Skeleton rows={4} />; }
