import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';

/* Harakat: davomiylik va egri chiziq — faqat tokenlardan (design/js/ui.js dagi UI.dur, UI.flip bilan bir xil). */
const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Token davomiyligi millisekundda. */
export function dur(name: string): number {
  const v = css(name);
  const n = parseFloat(v);
  if (Number.isNaN(n)) return 0;
  return v.endsWith('ms') ? n : n * 1000;
}
export const noMotion = () => dur('--dur-base') === 0;

/** FLIP: roʻyxat tarkibi oʻzgarganda [data-key] elementlar yangi joyiga silliq koʻchadi (faqat transform). */
export function useFlip(root: RefObject<HTMLElement | null>, signature: string): void {
  const before = useRef(new Map<string, DOMRect>());
  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    const items = Array.from(el.querySelectorAll<HTMLElement>('[data-key]'));
    const prev = before.current;
    const next = new Map<string, DOMRect>();
    const still = !prev.size || noMotion();
    for (const it of items) {
      const key = it.dataset['key'] ?? '';
      const b = it.getBoundingClientRect();
      next.set(key, b);
      const a = prev.get(key);
      if (still || !a || typeof it.animate !== 'function') continue;
      const dx = a.left - b.left, dy = a.top - b.top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
      it.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], { duration: dur('--dur-base'), easing: css('--ease-enter') });
    }
    before.current = next;
  }, [root, signature]);
}

/** Kechiktirilgan qiymat: kiritish toʻxtagach yangilanadi (muddat — --dur-screen tokeni). */
export function useDebounced<T>(value: T): T {
  const [late, setLate] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setLate(value), dur('--dur-screen'));
    return () => window.clearTimeout(id);
  }, [value]);
  return late;
}
