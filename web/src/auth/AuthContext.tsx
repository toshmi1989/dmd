import { useQueryClient } from '@tanstack/react-query';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ApiError, get, loginCount, post, setUnauthorizedHandler, settled } from '../lib/api';
import type { LoginOut, Me } from '../lib/types';

/* Kim kirgan va sessiya qaysi holatda. Ruxsatlarni server hal qiladi; bu yerda faqat ekranni tanlash uchun holat.
   Sessiya ish paytida tugasa (401), ish maydoni xotiradan olib tashlanmaydi: kirish oynasi uning ustida ochiladi,
   shu xodim qayta kirgach, tugallanmagan kiritish joyida turadi. */

export type Enroll = { secret: string; uri: string };
export type AuthState =
  | { phase: 'loading' }
  | { phase: 'error'; error: unknown }
  | { phase: 'anon' }
  | { phase: 'pending'; me: Me }
  | { phase: 'ready'; me: Me; expired: boolean };

type Auth = {
  state: AuthState;
  enroll: Enroll | null;
  /** Kirishda terilgan parol — faqat xotirada, vaqtinchalik parolni almashtirish qadamida qayta soʻramaslik uchun. */
  typedPassword: string;
  refresh: () => Promise<void>;
  afterLogin: (out: LoginOut, password: string) => Promise<void>;
  logout: () => Promise<void>;
};
const Ctx = createContext<Auth | null>(null);
export function useAuth(): Auth {
  const a = useContext(Ctx);
  if (!a) throw new Error('AuthProvider yoʻq');
  return a;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [state, setState] = useState<AuthState>({ phase: 'loading' });
  const [enroll, setEnroll] = useState<Enroll | null>(null);
  const typed = useRef('');
  const current = useRef<AuthState>(state);
  current.current = state;

  const refresh = useCallback(async () => {
    try {
      const me = await get<Me>('/api/auth/me');
      const prev = current.current;
      if (prev.phase === 'ready' && prev.me.account.id !== me.account.id) qc.clear();   // boshqa xodim kirdi — oldingi maʼlumot koʻrinmasin
      if (me.pending) {
        // Ulash qadamida sahifa yangilansa ham maxfiy kalit serverdan qayta olinadi — qayta kirish shart emas.
        if (me.pending === 'enroll_2fa' && me.totp_secret) setEnroll({ secret: me.totp_secret, uri: me.totp_uri ?? '' });
        setState({ phase: 'pending', me });
      }
      else {
        typed.current = '';
        setEnroll(null);
        setState({ phase: 'ready', me, expired: false });
        void qc.invalidateQueries();
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        if (current.current.phase !== 'ready') setState({ phase: 'anon' });
      } else setState({ phase: 'error', error: e });
    }
  }, [qc]);

  const afterLogin = useCallback(async (out: LoginOut, password: string) => {
    typed.current = password;
    if (out.status === 'enroll_2fa' && out.totp_secret) setEnroll({ secret: out.totp_secret, uri: out.totp_uri ?? '' });
    await refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    // Avval yoʻldagi soʻrovlar tugaydi (yangilari boshlangan boʻlsa — ular ham), keyin sessiya yopiladi.
    // Kutish chegaralangan: osilib qolgan soʻrov chiqishni toʻxtatib turmaydi. Kutish paytida yangi kirish boʻlsa — eski sessiya
    // serverda allaqachon almashgan: kechikkan «chiqish» yangi sessiyani yopmasin.
    const before = loginCount();
    await qc.cancelQueries();
    const limit = new Promise<void>(done => setTimeout(done, 2000));
    await Promise.race([(async () => { for (let i = 0; i < 5; i++) await settled(); })(), limit]);
    if (loginCount() !== before) return;
    try { await post('/api/auth/logout'); } catch { /* sessiya allaqachon tugagan boʻlishi mumkin */ }
    typed.current = '';
    setEnroll(null);
    qc.clear();
    setState({ phase: 'anon' });
  }, [qc]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      const s = current.current;
      if (s.phase === 'ready') { if (!s.expired) setState({ ...s, expired: true }); }
      else if (s.phase === 'pending') setState({ phase: 'anon' });
    });
    void refresh();
    return () => setUnauthorizedHandler(() => {});
  }, [refresh]);

  const value = useMemo<Auth>(() => ({ state, enroll, typedPassword: typed.current, refresh, afterLogin, logout }), [state, enroll, refresh, afterLogin, logout]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
