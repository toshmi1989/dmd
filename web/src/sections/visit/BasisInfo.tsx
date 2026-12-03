import { t } from '../../i18n';
import type { FormDesc } from '../../lib/forms';
import { BasisTip, useBasis } from '../../ui/BasisTip';

/* «i» yonida: nega bu soʻraladi — hujjat va band, muassasa qarori, aktlar reyestridagi talab (ТЗ 6.4б). Koʻrsatkich olib borilganda ochiladi. */
export function BasisInfo({ form }: { form: FormDesc }) {
  const has = !!useBasis().data?.[form.code];
  if (!has) return null;
  return <p className="row small muted basis-info" data-basis-info={form.code}>{t('basis.why')}<BasisTip start codes={[form.code]} /></p>;
}
