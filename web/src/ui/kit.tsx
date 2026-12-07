import { Fragment, useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { t } from '../i18n';
import { ApiError, errorText } from '../lib/api';
import { Icon, type IconName } from './Icon';

/* Komponentlar: dizayn-tizim sinflari (design/css/components.css) ustidagi yupqa qatlam.
   Matn bu yerda yozilmaydi — hammasi i18n/uz.ts dan. */

type Kind = 'ok' | 'warn' | 'danger' | 'info';
const KIND_ICON: Record<Kind, IconName> = { ok: 'check', warn: 'alert', danger: 'danger', info: 'info' };

export function Tag({ kind, icon, children }: { kind?: Kind | 'accent'; icon?: IconName; children: ReactNode }) {
  return <span className={`tag${kind ? ` tag--${kind}` : ''}`}>{icon && <Icon name={icon} sm />}{children}</span>;
}
/** Holat belgisi: rang + belgi + yozuv. */
export const Status = ({ kind, children }: { kind: Kind; children: ReactNode }) => <Tag kind={kind} icon={KIND_ICON[kind]}>{children}</Tag>;

type BtnProps = {
  level?: 'primary' | 'secondary' | 'text' | 'danger';
  icon?: IconName;
  /** Tugma nega faol emas: boʻsh boʻlmasa, tugma bosilmaydi va sabab ostida bir qatorda koʻrsatiladi. */
  why?: string[];
  whyLead?: string;
  /** Sabab qatoridagi havolalar: bosilsa, toʻldirilmagan joyga olib boradi. */
  whyLinks?: { text: string; go: () => void }[];
  submit?: boolean;
  busy?: boolean;
  block?: boolean;
  id?: string;
  onClick?: () => void;
  children: ReactNode;
};
export function Btn({ level = 'secondary', icon, why, whyLead, whyLinks, submit, busy, block, id, onClick, children }: BtnProps) {
  const auto = useId();
  const whyId = `${id ?? auto}-why`;
  const off = !!why?.length || !!whyLinks?.length;
  const b = (
    <button type={submit ? 'submit' : 'button'} id={id} className={`btn btn--${level}${block ? ' btn--block' : ''}`} aria-disabled={off || busy ? true : undefined}
      aria-describedby={off ? whyId : undefined} aria-busy={busy || undefined} data-primary={level === 'primary' ? '' : undefined}
      onClick={e => { if (off || busy) { e.preventDefault(); return; } onClick?.(); }}>
      {icon && <Icon name={icon} />}{children}
    </button>
  );
  if (!off) return b;
  return (
    <div className="btn-wrap">{b}
      <p className="btn-why" id={whyId}><Icon name="info" sm /><span>{whyLead ?? t('common.missing')} {(why ?? []).join(', ')}
        {(whyLinks ?? []).map((w, i) => <span key={i}>{i > 0 || why?.length ? ', ' : ''}<a role="link" tabIndex={0} onClick={w.go} onKeyDown={e => { if (e.key === 'Enter') w.go(); }}>{w.text}</a></span>)}</span></p>
    </div>
  );
}

export function Empty({ icon, title, text, children }: { icon: IconName; title: string; text: string; children?: ReactNode }) {
  return <div className="empty"><Icon name={icon} /><p className="strong">{title}</p><p>{text}</p>{children}</div>;
}

export function Note({ kind, title, text, children }: { kind: Kind; title: string; text?: string; children?: ReactNode }) {
  return (
    <div className={`card card--${kind} enter`} role={kind === 'danger' ? 'alert' : 'note'}>
      <Icon name={KIND_ICON[kind]} />
      <div className="stack stack--tight grow"><p className="strong">{title}</p>{text && <p>{text}</p>}{children}</div>
    </div>
  );
}

/** Soʻrov xatosi: sabab va nima qilish kerakligi; 403 — ruxsat yoʻqligi haqida xotirjam xabar. */
export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  const denied = error instanceof ApiError && error.status === 403;
  return (
    <Note kind={denied ? 'info' : 'danger'} title={denied ? t('err.deniedTitle') : t('err.title')} text={errorText(error)}>
      {retry && !denied && <div className="row"><Btn level="text" icon="refresh" onClick={retry}>{t('common.retry')}</Btn></div>}
    </Note>
  );
}

/** Yuklanish: aylanuvchi belgi emas, skelet. */
export function Skeleton({ rows = 3 }: { rows?: number }) {
  return <div className="stack" aria-busy="true" aria-label={t('common.loading')}>{Array.from({ length: rows }, (_, i) => <div key={i} className="skel skel--row" />)}</div>;
}

/** Hisoblagich: qiymat oʻzgarsa raqam varaqlanadi. */
export function Count({ value }: { value: string | number }) {
  const first = useRef(value);
  const flipped = useRef(false);
  if (value !== first.current) flipped.current = true;
  return <span className="count" data-flip={flipped.current ? '' : undefined}><span key={String(value)}>{value}</span></span>;
}

/** Hozirgina oʻzgargan qiymat bir muddat yoritiladi. */
export function Flash({ watch, children }: { watch: string | number; children: ReactNode }) {
  const first = useRef(watch);
  const changed = useRef(false);
  if (watch !== first.current) changed.current = true;
  return <span key={String(watch)} className={changed.current ? 'flash' : undefined}>{children}</span>;
}

type FieldProps = {
  label: string; value: string; onChange: (v: string) => void; id?: string; type?: 'text' | 'password' | 'date' | 'search' | 'datetime-local' | 'tel';
  hint?: string; autoComplete?: string; inputMode?: 'numeric' | 'decimal' | 'text' | 'tel'; pattern?: RegExp; autoFocus?: boolean; readOnly?: boolean; name?: string;
  mono?: boolean; onEnter?: () => void;
};
/** Matn maydoni. pattern berilsa, unga mos kelmaydigan qiymatni kiritib boʻlmaydi (xato xabari emas — oldini olish). */
export function Field({ label, value, onChange, id, type = 'text', hint, autoComplete = 'off', inputMode, pattern, autoFocus, readOnly, name, mono, onEnter }: FieldProps) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <label className="field" htmlFor={fid}>
      <span className="field__label">{label}</span>
      <input className={`input${mono ? ' mono' : ''}`} id={fid} name={name} type={type} value={value} autoComplete={autoComplete} inputMode={inputMode} autoFocus={autoFocus} readOnly={readOnly}
        aria-describedby={hint ? `${fid}-hint` : undefined}
        onKeyDown={onEnter ? e => { if (e.key === 'Enter') { e.preventDefault(); onEnter(); } } : undefined}
        onChange={e => { if (!pattern || pattern.test(e.target.value)) onChange(e.target.value); }} />
      {hint && <span className="field__hint" id={`${fid}-hint`}>{hint}</span>}
    </label>
  );
}

export function Select({ label, value, onChange, options, id }: { label: string; value: string; onChange: (v: string) => void; options: { v: string; l: string }[]; id?: string }) {
  const auto = useId();
  const fid = id ?? auto;
  return (
    <label className="field" htmlFor={fid}>
      <span className="field__label">{label}</span>
      <select className="select" id={fid} value={value} onChange={e => onChange(e.target.value)}>
        {options.map(o => <option key={o.v} value={o.v}>{o.l}</option>)}
      </select>
    </label>
  );
}

/** Segment — bitta tanlov. */
export function Seg({ name, label, value, onChange, options }: { name: string; label: string; value: string; onChange: (v: string) => void; options: { v: string; l: string }[] }) {
  return (
    <div className="seg" role="radiogroup" aria-label={label}>
      {options.map((o, i) => (
        <Fragment key={o.v}>
          <input type="radio" name={name} id={`${name}-${i}`} value={o.v} checked={value === o.v} onChange={() => onChange(o.v)} />
          <label htmlFor={`${name}-${i}`}><Icon name="check" sm />{o.l}</label>
        </Fragment>
      ))}
    </div>
  );
}

/** Qaytarib boʻlmaydigan amal: oyna emas, joyida tasdiqlash. Birinchi bosish savolni ochadi, ikkinchisi bajaradi. */
export function Confirm({ label, question, yes, onYes, level = 'danger', icon, busy, why, whyLead, whyLinks, id }: {
  label: string; question: string; yes: string; onYes: () => void; level?: 'danger' | 'secondary' | 'primary'; icon?: IconName; busy?: boolean; why?: string[]; whyLead?: string; whyLinks?: { text: string; go: () => void }[]; id?: string;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (open) box.current?.querySelector<HTMLButtonElement>('button')?.focus(); }, [open]);
  if (!open) return <Btn level={level} icon={icon} id={id} why={why} whyLead={whyLead} whyLinks={whyLinks} onClick={() => setOpen(true)}>{label}</Btn>;
  return (
    <div className="stack stack--tight enter" role="group" aria-label={label} ref={box}>
      <p className="strong">{question}</p>
      <div className="row">
        <Btn level={level === 'primary' ? 'primary' : 'danger'} busy={busy} id={id ? `${id}-yes` : undefined} onClick={() => { setOpen(false); onYes(); }}>{yes}</Btn>
        <Btn level="text" onClick={() => setOpen(false)}>{t('common.back')}</Btn>
      </div>
    </div>
  );
}

/** Shakl: Enter — yuborish; brauzerning oʻz tekshiruvi oʻrniga tugma ostidagi sabab ishlaydi. */
export function Form({ onSubmit, children, className = 'stack', label }: { onSubmit: () => void; children: ReactNode; className?: string; label?: string }) {
  return <form className={className} noValidate aria-label={label} onSubmit={(e: FormEvent) => { e.preventDefault(); onSubmit(); }}>{children}</form>;
}

export const Tick = ({ children }: { children: ReactNode }) => <span className="tick"><Icon name="check" sm />{children}</span>;
