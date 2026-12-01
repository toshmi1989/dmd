/* Tavsiyaning sababi (TZ 6.2.4): nima uchun taklif qilindi, qaysi qiymatlar bilan, qaysi protokolning qaysi sahifasiga koʻra.
   Protokol havolasi PDF ni oʻsha sahifada ochadi. Havolasi yoʻq qoida — «umumiy qoida». */
import { t, locAny } from '../../i18n';
import type { Reason, Ref } from '../../lib/visits';
import { Icon } from '../../ui/Icon';
import { reasonText } from './Blocks';

export function RefLinks({ refs }: { refs: Ref[] }) {
  if (!refs.length) return null;
  return (
    <span className="refs" data-refs>
      {refs.map((r, i) => (
        <a key={i} className="ref" href={r.url ?? undefined} target="_blank" rel="noopener noreferrer" data-ref={r.src}>
          <Icon name="doc" sm /><span>{locAny(r.title)}{r.page ? `, ${t('why.page', { n: r.page })}` : ''}</span>
        </a>
      ))}
    </span>
  );
}

export function Why({ r }: { r: Reason }) {
  const refs = r.refs ?? [];
  const isRule = r.kind === 'rule';
  return (
    <span className="stack stack--tight why" data-reason={r.kind}>
      <span className="small muted">{reasonText(r)}</span>
      {(r.grounds ?? []).map((g, i) => <span key={i} className="small muted">· {locAny(g)}</span>)}
      {isRule && (refs.length ? <RefLinks refs={refs} /> : <span className="small muted" data-general>{t('why.general')}</span>)}
    </span>
  );
}
