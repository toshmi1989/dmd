import { useQuery } from '@tanstack/react-query';
import { useId, useState } from 'react';
import { loc, locAny, t, type Title } from '../i18n';
import { get } from '../lib/api';
import { Icon } from './Icon';

/* «i» belgisi: koʻrsatkichni olib borsangiz (yoki bossangiz) — element nimaga asoslanib qoʻshilgani: tavsifning oʻz asosi (hujjat, band,
   muassasa qarori), aktlar reyestridagi talablar (dict.acts → covered_by) va shtat normativi (lavozim → rol). Asos yoʻq boʻlsa — belgi yoʻq.
   Maʼlumot bir marta yuklanadi: /api/descriptions/-/basis (kirishsiz — rol tanlash ekrani uchun ham). */

export type Basis = { title?: Title; state?: string; act?: string; ref?: string; note?: string;
  reqs: { no?: number; text?: Title; basis?: Title }[]; posts: { title?: Title; basis: string }[] };
const STATE: Record<string, 'cn.basis.by_act' | 'cn.basis.institution_decision' | 'cn.basis.waiting_text' | 'cn.basis.undetermined' | 'cn.basis.diverges'> = {
  by_act: 'cn.basis.by_act', institution_decision: 'cn.basis.institution_decision', waiting_text: 'cn.basis.waiting_text', undetermined: 'cn.basis.undetermined', diverges: 'cn.basis.diverges',
};

export function useBasis() {
  return useQuery({ queryKey: ['basis'], queryFn: async () => (await get<{ items: Record<string, Basis> }>('/api/descriptions/-/basis')).items, staleTime: Infinity, retry: false });
}

function Entry({ b, heading }: { b: Basis; heading?: string }) {
  return (
    <span className="stack stack--tight basis-tip__entry">
      {heading && <span className="label-caps">{heading}</span>}
      {b.state && <span className="strong">{t(STATE[b.state] ?? 'cn.basis.undetermined')}</span>}
      {(b.act || b.ref) && <span className="small">{[b.act, b.ref].filter(Boolean).join(', ')}</span>}
      {b.note && <span className="small muted">{b.note}</span>}
      {b.posts.map((p, i) => <span key={`p${i}`} className="small">{t('basis.post', { post: locAny(p.title), basis: p.basis })}</span>)}
      {b.reqs.map((r, i) => <span key={`r${i}`} className="small">{r.no ? `№ ${r.no}. ` : ''}{locAny(r.text)}{r.basis ? <span className="muted"> — {locAny(r.basis)}</span> : null}</span>)}
    </span>
  );
}

/** codes — bir nechta kod (masalan, boʻlim, ish joyi va rol): asosi borlari bitta oynada, sarlavha bilan. */
export function BasisTip({ codes, start }: { codes: string[]; start?: boolean }) {
  const all = useBasis().data;
  const [pinned, setPinned] = useState(false);
  const id = useId();
  const found = codes.map(c => [c, all?.[c]] as const).filter((x): x is readonly [string, Basis] => !!x[1]);
  if (!found.length) return null;
  return (
    <span className="pop-wrap basis-tip" data-basis={found.map(([c]) => c).join(' ')} data-pinned={pinned || undefined} onMouseLeave={() => setPinned(false)}>
      <button type="button" className="basis-tip__btn" aria-label={t('basis.tip')} aria-describedby={id} aria-expanded={pinned}
        onClick={e => { e.stopPropagation(); setPinned(p => !p); }} onBlur={() => setPinned(false)}><Icon name="info" sm /></button>
      <span className={`pop stack stack--tight basis-tip__pop${start ? ' basis-tip__pop--start' : ''}`} role="tooltip" id={id}>
        <span className="strong">{t('basis.tip')}</span>
        {found.map(([c, b]) => <Entry key={c} b={b} heading={found.length > 1 ? loc(b.title) || locAny(b.title) : undefined} />)}
      </span>
    </span>
  );
}
