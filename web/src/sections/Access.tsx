import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { ApiError, errorText, get, post, put } from '../lib/api';
import { loc } from '../i18n';
import type { Text } from '../lib/forms';
import { Btn, Confirm, ErrorNote, Note, Skeleton, Status, Tag } from '../ui/kit';
import { useToast } from '../ui/toast';

/* Kirish sozlamalari (faqat administrator): kirish turlari, rollarning kirish xususiyatlari va namuna maʼlumotlar.
   Hammasi bazada saqlanadi va shu yerdan oʻzgaradi — muhit oʻzgaruvchisi talab qilinmaydi. */

type RoleRow = { code: string; title: Text; requires_password: boolean; requires_2fa: boolean; service: boolean };
type AccessOut = { test_login: boolean; patient_cabinet: boolean; roles: RoleRow[]; always_password: string };
type DemoOut = { topped_up?: string[]; region: string; districts: string[]; roles: number; patients: number; visits_open: number; visits_signed: number; test_login_enabled_now: boolean };

export function Access() {
  const qc = useQueryClient();
  const toast = useToast();
  const access = useQuery({ queryKey: ['access'], queryFn: () => get<AccessOut>('/api/access') });
  const [demo, setDemo] = useState<DemoOut | null>(null);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['access'] }); void qc.invalidateQueries({ queryKey: ['auth', 'test-roles'] }); };

  const testLogin = useMutation({
    mutationFn: (enabled: boolean) => put('/api/access/test-login', { enabled }),
    onSuccess: (_o, enabled) => { toast(t(enabled ? 'access.tl.onToast' : 'access.tl.offToast')); refresh(); },
  });
  const cabinet = useMutation({
    mutationFn: (enabled: boolean) => put('/api/access/patient-cabinet', { enabled }),
    onSuccess: (_o, enabled) => { toast(t(enabled ? 'access.pc.onToast' : 'access.pc.offToast')); refresh(); },
  });
  const role = useMutation({
    mutationFn: (v: { code: string; field: 'requires_password' | 'requires_2fa'; value: boolean }) => put(`/api/access/roles/${encodeURIComponent(v.code)}`, { [v.field]: v.value }),
    onSuccess: () => { toast(t('access.roles.saved')); refresh(); },
  });
  const load = useMutation({
    mutationFn: () => post<DemoOut>('/api/demo/load'),
    onSuccess: out => { setDemo(out); void qc.invalidateQueries(); },
  });

  if (access.isPending) return <><h1>{t('access.title')}</h1><Skeleton rows={4} /></>;
  if (access.isError) return <><h1>{t('access.title')}</h1><ErrorNote error={access.error} retry={() => void access.refetch()} /></>;
  const a = access.data;

  return (
    <div className="stack stack--loose" id="access">
      <h1>{t('access.title')}</h1>

      <section className="card stack" aria-labelledby="h-pc" data-switch="patient_cabinet">
        <div className="row row--between"><h2 id="h-pc">{t('access.pc.title')}</h2>
          {a.patient_cabinet ? <Status kind="warn">{t('access.tl.on')}</Status> : <Status kind="ok">{t('access.tl.off')}</Status>}</div>
        <p>{t('access.pc.text')}</p>
        {cabinet.isError && <Note kind="danger" title={errorText(cabinet.error)} />}
        <div className="row">
          {a.patient_cabinet
            ? <Btn level="secondary" id="pc-off" icon="lock" busy={cabinet.isPending} onClick={() => cabinet.mutate(false)}>{t('access.pc.turnOff')}</Btn>
            : <Btn level="primary" id="pc-on" icon="user" busy={cabinet.isPending} onClick={() => cabinet.mutate(true)}>{t('access.pc.turnOn')}</Btn>}
          {a.patient_cabinet && <a className="btn btn--text" id="pc-link" href="#/m">{t('access.pc.open')}</a>}
        </div>
      </section>
      <section className="card stack" aria-labelledby="h-tl" data-switch="test_login">
        <div className="row row--between">
          <h2 id="h-tl">{t('access.tl.title')}</h2>
          {a.test_login ? <Status kind="warn">{t('access.tl.on')}</Status> : <Status kind="ok">{t('access.tl.off')}</Status>}
        </div>
        <p>{t('access.tl.text')}</p>
        {a.test_login
          ? <Note kind="warn" title={t('access.tl.warnTitle')} text={t('access.tl.warnText')} />
          : <p className="muted">{t('access.tl.offText')}</p>}
        {testLogin.isError && <Note kind="danger" title={errorText(testLogin.error)} />}
        <div className="row">
          {a.test_login
            ? <Btn level="secondary" id="tl-off" icon="lock" busy={testLogin.isPending} onClick={() => testLogin.mutate(false)}>{t('access.tl.turnOff')}</Btn>
            : <Confirm level="primary" id="tl-on" icon="user" label={t('access.tl.turnOn')} question={t('access.tl.ask')} yes={t('access.tl.yes')} busy={testLogin.isPending} onYes={() => testLogin.mutate(true)} />}
        </div>
      </section>

      <section className="card stack" aria-labelledby="h-roles" data-switch="roles">
        <h2 id="h-roles">{t('access.roles.title')}</h2>
        <p className="muted">{t('access.roles.text')}</p>
        {role.isError && <Note kind="danger" title={errorText(role.error)} />}
        <div className="scroll-x">
          <table className="table" id="access-roles">
            <thead><tr><th>{t('access.roles.role')}</th><th>{t('access.roles.password')}</th><th>{t('access.roles.twofa')}</th></tr></thead>
            <tbody>
              {a.roles.map(r => {
                const locked = r.code === a.always_password;
                return (
                  <tr key={r.code} data-role={r.code}>
                    <td><span className="strong">{loc(r.title)}</span> <span className="muted small">{r.code}</span>{r.service && <> <Tag>{t('access.roles.service')}</Tag></>}</td>
                    <td>
                      <label className="row"><span className="check"><input type="checkbox" aria-label={`${loc(r.title)}: ${t('access.roles.password')}`} checked={r.requires_password} disabled={locked || role.isPending}
                        onChange={e => role.mutate({ code: r.code, field: 'requires_password', value: e.target.checked })} /></span>
                        {locked && <span className="small muted">{t('access.roles.always')}</span>}</label>
                    </td>
                    <td>
                      <label className="row"><span className="check"><input type="checkbox" aria-label={`${loc(r.title)}: ${t('access.roles.twofa')}`} checked={r.requires_2fa} disabled={role.isPending}
                        onChange={e => role.mutate({ code: r.code, field: 'requires_2fa', value: e.target.checked })} /></span></label>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="small muted">{t('access.roles.note')}</p>
      </section>

      <section className="card stack" aria-labelledby="h-demo" data-switch="demo">
        <h2 id="h-demo">{t('access.demo.title')}</h2>
        <p>{t('access.demo.text')}</p>
        <ul className="stack stack--tight">
          <li>{t('access.demo.item1')}</li><li>{t('access.demo.item2')}</li><li>{t('access.demo.item3')}</li><li>{t('access.demo.item4')}</li>
        </ul>
        {load.isError && (load.error instanceof ApiError && load.error.code === 'demo.exists'
          ? <Note kind="info" title={t('access.demo.exists')} text={t('access.demo.existsText')} />
          : <Note kind="danger" title={errorText(load.error)} />)}
        {demo?.topped_up && (
          <Note kind="ok" title={demo.topped_up.length ? t('access.demo.toppedUp', { n: demo.topped_up.length }) : t('access.demo.upToDate')}>
            {demo.topped_up.length > 0 && <ul className="plain-list small" data-topped-up>{demo.topped_up.map(x => <li key={x}>{x}</li>)}</ul>}
          </Note>)}
        {demo && !demo.topped_up && (
          <Note kind="ok" title={t('access.demo.done', { patients: demo.patients, roles: demo.roles })} text={t('access.demo.doneText', { open: demo.visits_open, signed: demo.visits_signed })}>
            {demo.test_login_enabled_now && <p>{t('access.demo.loginOn')}</p>}
          </Note>
        )}
        <div className="row"><Btn level="primary" id="demo-load" icon="plus" busy={load.isPending} onClick={() => load.mutate()}>{load.isPending ? t('access.demo.loading') : t('access.demo.load')}</Btn></div>
      </section>
    </div>
  );
}
