/* localStorage — faqat qulaylik uchun (tanlangan ish joyi). Yopiq boʻlishi yoki xato berishi mumkin: ilova usiz ham ishlaydi. */
export function remember(key: string, value: string): void {
  try { window.localStorage.setItem(key, value); } catch { /* saqlanmasa — keyingi safar qayta tanlanadi */ }
}
export function recall(key: string): string | null {
  try { return window.localStorage.getItem(key); } catch { return null; }
}
export function forget(key: string): void {
  try { window.localStorage.removeItem(key); } catch { /* oʻchirilmasa ham ilova ishlayveradi */ }
}
