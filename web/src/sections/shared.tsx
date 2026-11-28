import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { errorText, get, post } from '../lib/api';
import type { NodeTypes, OrgNode, TempPassword as Temp } from '../lib/types';
import { Btn, Confirm, Note } from '../ui/kit';
import { useToast } from '../ui/toast';

export const useTree = () => useQuery({ queryKey: ['org', 'tree'], queryFn: () => get<OrgNode[]>('/api/org/tree') });
export const useTypes = () => useQuery({ queryKey: ['org', 'types'], queryFn: () => get<NodeTypes>('/api/org/types'), staleTime: Infinity });

/** Xodimga vaqtinchalik parol berish. Parol faqat bir marta — shu joyda — koʻrsatiladi. */
export function TempPassword({ accountId, login }: { accountId: string; login: string }) {
  const toast = useToast();
  const [temp, setTemp] = useState<Temp | null>(null);
  const reset = useMutation({ mutationFn: () => post<Temp>(`/api/accounts/${accountId}/reset-password`), onSuccess: setTemp });
  async function copy(text: string) {
    try { await navigator.clipboard.writeText(text); toast(t('temp.copied')); }
    catch { toast(t('temp.copyFailed')); }
  }
  if (temp) return (
    <div className="card card--ok enter" data-temp-for={temp.login}>
      <div className="stack stack--tight grow">
        <p className="strong">{t('temp.title')}</p>
        <dl className="kv">
          <dt>{t('temp.login')}</dt><dd><code className="mono" data-temp="login">{temp.login}</code></dd>
          <dt>{t('temp.password')}</dt><dd><code className="mono" data-temp="password">{temp.temporary_password}</code></dd>
        </dl>
        <p className="small">{t('temp.once')}</p>
        <div className="row"><Btn level="secondary" icon="doc" onClick={() => void copy(temp.temporary_password)}>{t('temp.copy')}</Btn></div>
      </div>
    </div>
  );
  return (
    <div className="stack stack--tight" data-temp-for={login}>
      <Confirm level="secondary" icon="lock" label={t('temp.issue')} question={t('temp.question', { login })} yes={t('temp.yes')} busy={reset.isPending} onYes={() => reset.mutate()} />
      {reset.isError && <Note kind="danger" title={errorText(reset.error)} />}
    </div>
  );
}
