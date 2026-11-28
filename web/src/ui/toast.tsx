import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react';
import { t } from '../i18n';
import { dur } from '../lib/motion';
import { Icon } from './Icon';

/* Xabar: saqlash tasdigʻi; qaytariladigan amal uchun «Bekor qilish» (muddat — --time-undo tokeni). */
type Item = { id: number; text: string; undo?: () => void; leaving?: boolean };
const Ctx = createContext<(text: string, undo?: () => void) => void>(() => {});
export const useToast = () => useContext(Ctx);

export function Toasts({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const seq = useRef(0);
  const timers = useRef(new Map<number, number>());

  const close = useCallback((id: number) => {
    window.clearTimeout(timers.current.get(id));
    timers.current.delete(id);
    setItems(list => list.map(x => (x.id === id ? { ...x, leaving: true } : x)));
    window.setTimeout(() => setItems(list => list.filter(x => x.id !== id)), dur('--dur-base-out'));
  }, []);

  const push = useCallback((text: string, undo?: () => void) => {
    const id = ++seq.current;
    setItems(list => [...list, { id, text, undo }]);
    timers.current.set(id, window.setTimeout(() => close(id), undo ? dur('--time-undo') : dur('--time-highlight') * 3));
  }, [close]);

  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map(x => (
          <div key={x.id} className="toast" data-leaving={x.leaving ? '' : undefined}>
            <Icon name="check" sm /><span>{x.text}</span>
            {x.undo && <>
              <button className="btn btn--text" type="button" onClick={() => { close(x.id); x.undo?.(); }}><Icon name="undo" sm />{t('common.undo')}</button>
              <span className="toast__bar" />
            </>}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
