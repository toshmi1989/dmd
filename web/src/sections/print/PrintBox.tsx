import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { get } from '../../lib/api';
import { Btn, ErrorNote, Skeleton } from '../../ui/kit';
import { Sheet, type Rendered } from './Sheet';

/* Imzolangan tashrifdan shablon boʻyicha hujjat chiqarish: karta, yoʻllanma, retsept. */
export function PrintBox({ visitId }: { visitId: string }) {
  const list = useQuery({ queryKey: ['prints', visitId], queryFn: () => get<{ code: string; title: { ru?: string; uz?: string }; locked: boolean }[]>(`/api/visits/${visitId}/prints`) });
  const [code, setCode] = useState<string | null>(null);
  const doc = useQuery({ queryKey: ['print', visitId, code], queryFn: () => get<Rendered>(`/api/visits/${visitId}/print/${code}?lang=uz`), enabled: !!code });
  if (list.isPending) return <Skeleton rows={1} />;
  if (list.isError) return <ErrorNote error={list.error} retry={() => void list.refetch()} />;
  if (!list.data.length) return null;
  return (
    <section className="card stack stack--tight" id="prints" aria-label={t('print.title')}>
      <p className="strong">{t('print.title')}</p>
      <div className="row no-print">{list.data.map(x => <Btn key={x.code} level="secondary" icon="print" data-print={x.code} onClick={() => setCode(x.code)}>{loc(x.title)}</Btn>)}</div>
      {code && (doc.isPending ? <Skeleton rows={4} /> : doc.isError ? <ErrorNote error={doc.error} /> : <Sheet doc={doc.data} onClose={() => setCode(null)} />)}
    </section>
  );
}
