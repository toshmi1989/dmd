import { t, tMaybe } from '../i18n';

/* Server bilan aloqa. Sessiya — HttpOnly cookie «sid»; oʻzgartiruvchi soʻrov xizmat sarlavhasini olib boradi.
   Xato javobi {code, message, details}: message rus tilida, shuning uchun ekranga hech qachon chiqmaydi —
   matn mijozda code boʻyicha tanlanadi. */

export class ApiError extends Error {
  constructor(public status: number, public code: string, public details: Record<string, unknown> = {}) {
    super(code);
  }
}

type Listener = () => void;
let onUnauthorized: Listener = () => {};
export const setUnauthorizedHandler = (fn: Listener) => { onUnauthorized = fn; };

/* Yoʻldagi soʻrovlar hisobi: chiqishdan oldin ular tugashi kutiladi — aks holda sessiya yopilgach yetib kelgan
   soʻrov 401 oladi va foydalanuvchiga «sessiya tugadi» deb koʻrinadi. */
let active = 0;
const waiters: (() => void)[] = [];
export const settled = (): Promise<void> => (active ? new Promise(done => waiters.push(done)) : Promise.resolve());
/* Kirishlar hisoblagichi: chiqish yoʻldagi soʻrovlarni kutib turganda yangi kirish boʻlsa (masalan, rol tanlash orqali),
   kechikkan «chiqish» yangi sessiyani yopmasligi kerak. */
let logins = 0;
export const loginCount = () => logins;
const LOGIN_URL = /^\/api\/auth\/(login|test-login|totp|2fa|password)/;

export const GET_TIMEOUT_MS = 30_000;

export async function api<T>(method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE', url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { accept: 'application/json' };
  if (method !== 'GET') headers['x-requested-with'] = 'dmd';
  if (body !== undefined) headers['content-type'] = 'application/json';
  let r: Response;
  active++;
  /* Oʻqish soʻrovi abadiy kutmaydi: server javob bermasa, ekran «yuklanmoqda» holatida qotib qolmasdan xato va «Qayta urinish»ni koʻrsatadi.
     Oʻzgartiruvchi soʻrov uzilmaydi — server uni baribir bajarishi mumkin. */
  const ctl = method === 'GET' ? new AbortController() : null;
  const timer = ctl ? setTimeout(() => ctl.abort(), GET_TIMEOUT_MS) : undefined;
  try {
    r = await fetch(url, { method, headers, credentials: 'same-origin', body: body === undefined ? undefined : JSON.stringify(body), signal: ctl?.signal });
  } catch {
    if (ctl?.signal.aborted) throw new ApiError(0, 'net.timeout');
    throw new ApiError(0, 'net.offline');
  } finally {
    clearTimeout(timer);
    active--;
    if (!active) for (const done of waiters.splice(0)) done();
  }
  if (r.ok && method === 'POST' && LOGIN_URL.test(url)) logins++;
  if (r.ok) return (r.status === 204 ? null : await r.json()) as T;
  let code = `http.${r.status}`, details: Record<string, unknown> = {};
  try {
    const j = (await r.json()) as { code?: unknown; details?: unknown };
    if (typeof j.code === 'string') code = j.code;
    if (j.details && typeof j.details === 'object') details = j.details as Record<string, unknown>;
  } catch { /* javob JSON emas — holat kodi yetarli */ }
  // Kirish soʻrovining 401 javobi — notoʻgʻri parol, sessiya tugashi emas.
  if (r.status === 401 && url !== '/api/auth/login') onUnauthorized();
  throw new ApiError(r.status, code, details);
}

export const get = <T>(url: string) => api<T>('GET', url);
export const post = <T>(url: string, body: unknown = {}) => api<T>('POST', url, body);
export const put = <T>(url: string, body: unknown) => api<T>('PUT', url, body);
export const del = <T>(url: string) => api<T>('DELETE', url);
export const patch = <T>(url: string, body: unknown) => api<T>('PATCH', url, body);

export const errorCode = (e: unknown): string => (e instanceof ApiError ? e.code : 'client.unexpected');

/** Xato matni: kod boʻyicha oʻzbekcha; nomaʼlum kod — umumiy matn va kodning oʻzi. */
export function errorText(e: unknown): string {
  const code = errorCode(e);
  return tMaybe(`err.${code}`) ?? (e instanceof ApiError && e.status === 403 ? t('err.forbidden', { code }) : t('err.unknown', { code }));
}
