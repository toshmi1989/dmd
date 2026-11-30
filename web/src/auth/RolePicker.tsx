import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { ApiError, get, post } from '../lib/api';
import { loc } from '../i18n';
import type { Text } from '../lib/forms';
import { remember } from '../lib/storage';
import { Btn, Note, Skeleton } from '../ui/kit';
import { useAuth } from './AuthContext';

/* Sinov rejimida kirish: rolni tanlash (parolsiz). Rollar viloyat → tuman → muassasa boʻyicha guruhlangan.
   Server buni faqat DMD_TEST_LOGIN=1 boʻlganda beradi; aks holda 404 va oddiy login/parol shakli koʻrinadi.
   Administrator (requires_password) roʻyxatda yoʻq — u faqat login va parol bilan kiradi. */

export type PickerItem = { grant_id: string; account_id: string; person: string; role_code: string; role_title: Text; path: { id: string; name: string; type: string }[] };

/** null — rejim oʻchiq (404); undefined — hali yuklanmoqda. */
export function useRolePicker() {
  return useQuery({
    queryKey: ['auth', 'test-roles'],
    queryFn: async (): Promise<PickerItem[] | null> => {
      if (!(await get<{ test_login: boolean }>('/api/auth/mode')).test_login) return null;
      try { return (await get<{ items: PickerItem[] }>('/api/auth/test-roles')).items; }
      catch (e) { if (e instanceof ApiError && e.status === 404) return null; throw e; }
    },
    staleTime: 15_000,
    retry: false,
  });
}

export const WP_KEY = 'dmd.workplace';

export function RoleList({ items, onPicked, currentAccount }: { items: PickerItem[]; onPicked: () => void; currentAccount?: string }) {
  const { refresh } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  async function pick(it: PickerItem) {
    if (busy) return;
    setBusy(it.grant_id); setError(null);
    try {
      await post('/api/auth/test-login', { account_id: it.account_id });
      remember(`${WP_KEY}.${it.account_id}`, it.grant_id);      // koʻp rolli xodim: aynan tanlangan rol ochiladi
      await refresh();
      onPicked();
    } catch (e) { setError(e); } finally { setBusy(null); }
  }
  if (!items.length) return <Note kind="info" title={t('roles.empty.title')} text={t('roles.empty.text')} />;
  const groups = new Map<string, PickerItem[]>();
  for (const it of items) {
    const key = it.path.map(p => p.name).join(' › ') || t('roles.platform');
    groups.set(key, [...(groups.get(key) ?? []), it]);
  }
  return (
    <div className="stack stack--loose" id="role-list">
      {error ? <Note kind="danger" title={t('roles.error')} text={error instanceof ApiError ? error.code : undefined} /> : null}
      {[...groups.entries()].map(([place, list]) => (
        <section key={place} className="stack stack--tight" data-place={place}>
          <h2 className="small label-caps">{place}</h2>
          <ul className="plain-list stack stack--tight">
            {list.map(it => (
              <li key={it.grant_id}>
                <Btn level={currentAccount === it.account_id ? 'primary' : 'secondary'} block busy={busy === it.grant_id} onClick={() => void pick(it)} icon="user">
                  {`${loc(it.role_title)} — ${it.person}`}
                </Btn>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export function RolePickerSkeleton() { return <Skeleton rows={4} />; }
