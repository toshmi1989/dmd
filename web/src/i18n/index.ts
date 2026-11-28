import { UZ, type Key } from './uz';

export type { Key };

/* Oʻzbek lotin yozuvi: lugʻatda oddiy apostrof yoziladi, ekranga toʻgʻri belgi chiqadi
   (oʻ, gʻ — U+02BB; tutuq belgisi — U+02BC). design/js/ui.js dagi typo bilan bir xil. */
export const typo = (s: string): string => s.replace(/([oOgG])['‘’`]/g, '$1\u02BB').replace(/['’]/g, '\u02BC');

export type Vars = Record<string, string | number | null | undefined>;

export function t(key: Key, vars?: Vars): string {
  let s = typo(UZ[key]);
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k: string) => (vars[k] != null ? String(vars[k]) : m));
  return s;
}

export const hasKey = (key: string): key is Key => Object.prototype.hasOwnProperty.call(UZ, key);

/** Kalit lugʻatda boʻlsa — matn, boʻlmasa null (server kodlari uchun). */
export const tMaybe = (key: string, vars?: Vars): string | null => (hasKey(key) ? t(key, vars) : null);

/** API dan {uz, ru} koʻrinishida keladigan nom: oʻzbekchasi koʻrsatiladi. */
export type Title = { uz?: string | null; ru?: string | null } | string | null | undefined;
export const loc = (title: Title): string => (title == null ? '' : typo(typeof title === 'string' ? title : title.uz ?? ''));

/** Nom faqat bitta tilda kelgan boʻlsa (masalan, tashxislar maʼlumotnomasi), borini koʻrsatadi: boʻsh joydan koʻra maʼlumot yaxshi. */
export const locAny = (title: Title): string => loc(title) || (title && typeof title === 'object' ? title.ru ?? '' : '');
