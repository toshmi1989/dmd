import { useState } from 'react';
import { t } from '../../i18n';
import type { FormDesc } from '../../lib/forms';
import { Icon } from '../../ui/Icon';

/* «i» yonida: nega bu soʻraladi — hujjat va band, yoki muassasa qarori (ТЗ 6.4б). Matn tavsifning oʻzidan olinadi. */
const STATE = { by_act: 'cn.basis.by_act', institution_decision: 'cn.basis.institution_decision', waiting_text: 'cn.basis.waiting_text', undetermined: 'cn.basis.undetermined', diverges: 'cn.basis.diverges' } as const;

export function BasisInfo({ form }: { form: FormDesc }) {
  const [open, setOpen] = useState(false);
  const b = form.basis;
  if (!b?.state) return null;
  return (
    <div className="stack stack--tight" data-basis-info={form.code}>
      <button type="button" className="btn btn--text" aria-expanded={open} aria-label={t('basis.why')} onClick={() => setOpen(!open)}><Icon name="info" /><span>{t('basis.why')}</span></button>
      {open && <section className="card stack stack--tight" role="note">
        <p className="strong">{t(STATE[b.state as keyof typeof STATE] ?? 'cn.basis.undetermined')}</p>
        {(b.act || b.ref) && <p className="small">{[b.act, b.ref].filter(Boolean).join(', ')}</p>}
        {b.note && <p className="small muted">{b.note}</p>}
      </section>}
    </div>
  );
}
