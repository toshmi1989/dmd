import { useEffect, useRef, useState } from 'react';
import { t } from '../i18n';
import { ApiError, errorCode, errorText, post } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import type { LoginOut } from '../lib/types';
import { Icon } from '../ui/Icon';
import { Btn, Field, Form, Note } from '../ui/kit';
import { useAuth } from './AuthContext';
import { RoleList, RolePickerSkeleton, useRolePicker } from './RolePicker';

/* A. Kirish: login va parol → (kerak boʻlsa) ikkinchi omilni ulash → (kerak boʻlsa) vaqtinchalik parolni almashtirish.
   Har qadamda bitta asosiy tugma. */

function Frame({ title, lead, children, wide }: { title: string; lead?: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className="shell shell--plain">
      <main className="main">
        <div className={`page auth${wide ? ' auth--wide' : ''} screen-enter`}>
          <div className="brand"><span className="brand__mark"><Icon name="heart" /></span><span>{t('app.name')}</span></div>
          <div className="card stack stack--loose">
            <div className="stack stack--tight"><h1>{title}</h1>{lead && <p className="muted">{lead}</p>}</div>
            {children}
          </div>
        </div>
      </main>
    </div>
  );
}

function ErrorLine({ error }: { error: unknown }) {
  if (!error) return null;
  const until = error instanceof ApiError && error.code === 'auth.locked' && typeof error.details['until'] === 'string' ? error.details['until'] : null;
  return <Note kind="danger" title={errorText(error)} text={until ? t('login.lockedUntil', { time: fmtDateTime(until) }) : undefined} />;
}

function Credentials({ expired, resumeEnroll, onBack }: { expired: boolean; resumeEnroll: boolean; onBack?: () => void }) {
  const { afterLogin } = useAuth();
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(false);
  const [code, setCode] = useState('');
  const [needCode, setNeedCode] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const codeRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (needCode) codeRef.current?.querySelector('input')?.focus(); }, [needCode]);

  const why = [!login.trim() && t('login.login'), !password && t('login.password'), needCode && code.length < 6 && t('login.code')].filter((x): x is string => !!x);
  async function submit() {
    if (why.length || busy) return;
    setBusy(true); setError(null);
    try {
      const out = await post<LoginOut>('/api/auth/login', { login: login.trim(), password, remember, ...(needCode ? { code } : {}) });
      await afterLogin(out, password);
    } catch (e) {
      if (errorCode(e) === 'auth.totp_required') setNeedCode(true);
      else { setError(e); if (errorCode(e) === 'auth.totp_invalid') setCode(''); }
    } finally { setBusy(false); }
  }
  return (
    <Frame title={t('login.title')} lead={t('login.lead')}>
      {expired && <Note kind="info" title={t('login.expiredTitle')} text={t('login.expiredText')} />}
      {resumeEnroll && <Note kind="info" title={t('login.resumeEnrollTitle')} text={t('login.resumeEnrollText')} />}
      <Form onSubmit={submit} label={t('login.title')}>
        <Field id="login" name="username" label={t('login.login')} value={login} onChange={setLogin} autoComplete="username" autoFocus />
        <Field id="password" name="password" type="password" label={t('login.password')} value={password} onChange={setPassword} autoComplete="current-password" />
        {needCode && <div className="enter" ref={codeRef}>
          <Field id="code" label={t('login.code')} hint={t('login.codeHint')} value={code} onChange={setCode} inputMode="numeric" pattern={/^\d{0,6}$/} autoComplete="one-time-code" mono />
        </div>}
        <label className="row" htmlFor="remember">
          <span className="check"><input type="checkbox" id="remember" checked={remember} onChange={e => setRemember(e.target.checked)} /></span>
          <span>{t('login.remember')}</span>
        </label>
        <ErrorLine error={error} />
        <Btn level="primary" id="auth-primary" submit block busy={busy} why={why}>{t('login.submit')}</Btn>
        {onBack && <Btn level="text" id="back-to-roles" onClick={onBack}>{t('roles.back')}</Btn>}
      </Form>
    </Frame>
  );
}

function Enroll() {
  const { enroll, refresh, logout } = useAuth();
  const [code, setCode] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const why = code.length < 6 ? [t('login.code')] : [];
  async function submit() {
    if (why.length || busy) return;
    setBusy(true); setError(null);
    try { await post('/api/auth/2fa/confirm', { code }); await refresh(); }
    catch (e) { setError(e); setCode(''); }
    finally { setBusy(false); }
  }
  return (
    <Frame title={t('enroll.title')} lead={t('enroll.lead')}>
      <ol className="stack stack--tight steps">
        <li>{t('enroll.step1')}</li>
        <li>{t('enroll.step2')}
          <dl className="kv secret">
            <dt>{t('enroll.secret')}</dt><dd><code id="totp-secret" className="mono wrap">{enroll?.secret}</code></dd>
            <dt>{t('enroll.uri')}</dt><dd><code id="totp-uri" className="mono wrap">{enroll?.uri}</code></dd>
          </dl>
        </li>
        <li>{t('enroll.step3')}</li>
      </ol>
      <Form onSubmit={submit} label={t('enroll.title')}>
        <Field id="code" label={t('login.code')} value={code} onChange={setCode} inputMode="numeric" pattern={/^\d{0,6}$/} autoComplete="one-time-code" autoFocus mono />
        <ErrorLine error={error} />
        <Btn level="primary" id="auth-primary" submit block busy={busy} why={why}>{t('enroll.submit')}</Btn>
        <Btn level="text" onClick={() => void logout()}>{t('login.other')}</Btn>
      </Form>
    </Frame>
  );
}

function ChangePassword() {
  const { typedPassword, refresh, logout } = useAuth();
  const [old, setOld] = useState(typedPassword);
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const missing = [!old && t('pwd.old'), !next && t('pwd.new'), !again && t('pwd.again')].filter((x): x is string => !!x);
  const mismatch = !missing.length && next !== again;
  async function submit() {
    if (missing.length || mismatch || busy) return;
    setBusy(true); setError(null);
    try { await post('/api/auth/password', { old, new: next }); await refresh(); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  }
  return (
    <Frame title={t('pwd.title')} lead={t('pwd.lead')}>
      <Form onSubmit={submit} label={t('pwd.title')}>
        <Field id="old" type="password" label={t('pwd.old')} value={old} onChange={setOld} autoComplete="current-password" autoFocus={!old} />
        <Field id="new" type="password" label={t('pwd.new')} hint={t('pwd.hint')} value={next} onChange={setNext} autoComplete="new-password" autoFocus={!!old} />
        <Field id="again" type="password" label={t('pwd.again')} value={again} onChange={setAgain} autoComplete="new-password" />
        <ErrorLine error={error} />
        <Btn level="primary" id="auth-primary" submit block busy={busy} why={mismatch ? [t('pwd.mismatch')] : missing} whyLead={mismatch ? t('common.because') : undefined}>{t('pwd.submit')}</Btn>
        <Btn level="text" onClick={() => void logout()}>{t('login.other')}</Btn>
      </Form>
    </Frame>
  );
}

/** Sinov rejimi: rolni tanlash; administrator uchun login va parol — pastda, yigʻiq. */
function RolesOrCredentials({ expired, resumeEnroll }: { expired: boolean; resumeEnroll: boolean }) {
  const picker = useRolePicker();
  const [admin, setAdmin] = useState(false);
  if (picker.isPending) return <Frame title={t('roles.title')} wide><RolePickerSkeleton /></Frame>;
  if (!picker.data) return <Credentials expired={expired} resumeEnroll={resumeEnroll} />;     // rejim oʻchiq — oddiy kirish
  if (admin) return <Credentials expired={expired} resumeEnroll={resumeEnroll} onBack={() => setAdmin(false)} />;
  return (
    <Frame title={t('roles.title')} lead={t('roles.lead')} wide>
      <RoleList items={picker.data} onPicked={() => undefined} />
      <Btn level="text" id="as-admin" icon="lock" onClick={() => setAdmin(true)}>{t('roles.admin')}</Btn>
    </Frame>
  );
}

export function LoginPage() {
  const { state, enroll } = useAuth();
  if (state.phase === 'pending' && state.me.pending === 'change_password') return <ChangePassword />;
  if (state.phase === 'pending' && state.me.pending === 'enroll_2fa' && enroll) return <Enroll />;
  return <RolesOrCredentials expired={state.phase === 'ready' && state.expired} resumeEnroll={state.phase === 'pending' && state.me.pending === 'enroll_2fa'} />;
}
