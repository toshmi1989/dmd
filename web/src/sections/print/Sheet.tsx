import { t } from '../../i18n';
import { Btn } from '../../ui/kit';

/* Chop etiladigan varaq: shablon boʻyicha serverda yigʻiladi; faqat shu varaq bosmaga chiqadi (@media print). */
export type Rendered = { code: string; title: string; blocks: { type: 'heading' | 'text' | 'section' | 'signature'; text?: string; title?: string; lines?: string[] }[] };

export function Sheet({ doc, onClose }: { doc: Rendered; onClose?: () => void }) {
  return (
    <div className="stack" data-sheet={doc.code}>
      <div className="row no-print"><Btn level="secondary" id="sheet-print" icon="print" onClick={() => window.print()}>{t('print.print')}</Btn>{onClose && <Btn level="text" onClick={onClose}>{t('print.close')}</Btn>}</div>
      <article className="print-sheet card stack">
        <h2>{doc.title}</h2>
        {doc.blocks.map((b, i) => b.type === 'section'
          ? <section key={i} className="stack stack--tight"><h3>{b.title}</h3><ul className="plain-list">{(b.lines ?? []).map((l, j) => <li key={j}>{l}</li>)}</ul></section>
          : b.type === 'heading' ? <h3 key={i}>{b.text}</h3>
          : b.type === 'signature' ? <p key={i} className="small muted">{b.text}</p>
          : <p key={i}>{b.text}</p>)}
      </article>
    </div>
  );
}
