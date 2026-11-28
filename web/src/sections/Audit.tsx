import { useQuery } from '@tanstack/react-query';
import { useDeferredValue, useState } from 'react';
import { t } from '../i18n';
import { get } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import type { AuditEvent, Workplace } from '../lib/types';
import { Empty, ErrorNote, Field, Skeleton } from '../ui/kit';

/* Amallar jurnali: kim, nima, qachon. Server faqat xodimning huquqi yetadigan tugunlar hodisalarini qaytaradi. */

export function Audit(_: { wp: Workplace }) {
  const [prefix, setPrefix] = useState('');
  const type = useDeferredValue(prefix.trim());
  const list = useQuery({
    queryKey: ['audit', type],
    queryFn: () => get<AuditEvent[]>(`/api/audit?limit=200${type ? `&type=${encodeURIComponent(type)}` : ''}`),
    placeholderData: prev => prev,
  });
  return (
    <><h1>{t('screen.audit')}</h1>
      <div className="fields"><Field id="audit-type" type="search" label={t('audit.filter')} hint={t('audit.filterHint')} value={prefix} onChange={setPrefix} pattern={/^[\w.]*$/} mono /></div>
      {list.isPending ? <Skeleton rows={6} />
        : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length
          ? (type ? <Empty icon="search" title={t('audit.notFound.title', { q: type })} text={t('audit.notFound.text')} />
            : <Empty icon="list" title={t('audit.empty.title')} text={t('audit.empty.text')} />)
          : <div className="scroll-x"><table className="table" id="audit-table">
              <thead><tr><th>{t('audit.col.ts')}</th><th>{t('audit.col.type')}</th><th>{t('audit.col.actor')}</th><th>{t('audit.col.obj')}</th><th>{t('audit.col.payload')}</th></tr></thead>
              <tbody>{list.data.map(e => (
                <tr key={e.id}>
                  <td className="nowrap">{fmtDateTime(e.ts)}</td>
                  <td><code className="mono">{e.type}</code></td>
                  <td className="muted">{e.actor ? `${e.actor.display_name} (${e.actor.login})` : t('audit.system')}</td>
                  <td className="muted"><code className="mono wrap">{e.obj ?? '—'}</code></td>
                  <td><code className="mono wrap small">{JSON.stringify(e.payload)}</code></td>
                </tr>
              ))}</tbody>
            </table></div>}
    </>
  );
}
