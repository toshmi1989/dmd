import { t } from '../i18n';
import { Empty } from '../ui/kit';

/** Hali ishga tushmagan boʻlim: nega boʻsh va nima qilish kerakligi. */
export function Later({ title }: { title: string }) {
  return <><h1>{title}</h1><Empty icon="clock" title={t('later.title')} text={t('later.text')} /></>;
}
