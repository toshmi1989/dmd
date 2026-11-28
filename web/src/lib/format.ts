/* Sana va son koʻrinishi: bir xil, tilga bogʻliq boʻlmagan (kun.oy.yil; mingliklar — boʻsh joy bilan). */
const pad = (n: number) => String(n).padStart(2, '0');

export const fmtInt = (n: number): string => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00A0');
export const fmtRate = (n: number): string => (Number.isInteger(n) ? fmtInt(n) : String(Math.round(n * 100) / 100).replace('.', ','));

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${m[3]}.${m[2]}.${m[1]}` : iso;
}
export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export function today(): string {
  const d = new Date();
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}
