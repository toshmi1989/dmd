/* Belgilar: bitta toʻplam, 24×24, chiziqli. design/js/ui.js dagi ICONS dan koʻchirilgan (yoʻllar oʻzgarmagan). */
const ICONS = {
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  alert: '<path d="M12 4l9 15.5H3L12 4z"/><path d="M12 10v4.5M12 17v.5"/>',
  danger: '<path d="M8.2 3.5h7.6l4.7 4.7v7.6l-4.7 4.7H8.2l-4.7-4.7V8.2l4.7-4.7z"/><path d="M12 8v5M12 16v.5"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.5v.5"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  print: '<path d="M7 8V4h10v4M7 17H4.5V9.5h15V17H17"/><path d="M7 14h10v6H7z"/>',
  right: '<path d="M9 5.5l6.5 6.5L9 18.5"/>',
  down: '<path d="M5.5 9l6.5 6.5L18.5 9"/>',
  user: '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c1-4 4-5.5 7.5-5.5s6.5 1.5 7.5 5.5"/>',
  users: '<circle cx="9" cy="9" r="3.3"/><path d="M2.5 19.5c.8-3.4 3.3-4.8 6.5-4.8s5.700 1.4 6.5 4.8"/><path d="M15.500 6a3.300 3.300 0 010 6.500M18 15.200c1.800.6 3 1.900 3.500 4.300"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  undo: '<path d="M8 5L3.500 9.500 8 14"/><path d="M4 9.500h9.500a5.500 5.500 0 010 11H10"/>',
  lock: '<rect x="5" y="10.500" width="14" height="9.500" rx="2"/><path d="M8 10.500V8a4 4 0 018 0v2.500"/>',
  doc: '<path d="M6.500 3.500h7.500l4 4v13h-11.500z"/><path d="M9.500 12h5.500M9.500 16h5.500"/>',
  flask: '<path d="M9.500 3.500h5M10.500 3.500v6L5 19a1.500 1.500 0 001.300 2h11.400A1.500 1.500 0 0019 19l-5.500-9.500v-6"/>',
  calendar: '<rect x="4" y="5.500" width="16" height="14.500" rx="2"/><path d="M4 10h16M8.500 3.500v4M15.500 3.500v4"/>',
  home: '<path d="M4 11l8-7 8 7v9h-5.500v-5.500h-5V20H4z"/>',
  message: '<path d="M4 5.500h16v11H10l-4.500 4v-4H4z"/>',
  building: '<path d="M5 20.500v-16h9v16M14 9.500h5v11M3 20.500h18"/><path d="M8 8h3M8 11.500h3M8 15h3"/>',
  link: '<path d="M10 14a4 4 0 005.700 0l3-3a4 4 0 00-5.700-5.700l-1 1"/><path d="M14 10a4 4 0 00-5.700 0l-3 3a4 4 0 005.700 5.700l1-1"/>',
  list: '<path d="M8.500 7h11M8.500 12h11M8.500 17h11M4.500 7h.5M4.500 12h.5M4.500 17h.5"/>',
  heart: '<path d="M12 19.500s-7.500-4.500-7.500-9.800A4.200 4.200 0 0112 7.300a4.200 4.200 0 017.500 2.400c0 5.300-7.500 9.800-7.500 9.800z"/>',
  edit: '<path d="M4.500 19.500l1-4L16 5l3 3L8.500 18.500z"/><path d="M14 7l3 3"/>',
  refresh: '<path d="M19.500 12a7.500 7.500 0 11-2.300-5.400"/><path d="M19.500 4.500v4.500H15"/>',
  scale: '<path d="M12 4v16M6 20h12M5 8h14"/><path d="M5 8l-2.500 6h5zM19 8l-2.500 6h5z"/>',
  bulb: '<path d="M9 17.500h6M10 20.500h4"/><path d="M12 3.500a6 6 0 00-3.500 10.900V17h7v-2.600A6 6 0 0012 3.500z"/>',
  phone: '<path d="M6.500 3.500h3l1.500 4.500-2 1.500a11 11 0 005.500 5.500l1.500-2 4.500 1.500v3a2 2 0 01-2 2A15.500 15.500 0 014.500 5.500a2 2 0 012-2z"/>',
  hangup: '<path d="M3.500 14.500c4.700-4.700 12.300-4.700 17 0l-2 2.500-3.500-1.500v-2.500a10 10 0 00-6 0v2.500L5.500 17z"/>',
  mic: '<rect x="9" y="3.500" width="6" height="11" rx="3"/><path d="M5.500 11.500a6.500 6.500 0 0013 0M12 18v2.500M9 20.500h6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 3.500v2.500M12 18v2.500M3.500 12H6M18 12h2.500M6 6l1.800 1.800M16.200 16.200L18 18M6 18l1.800-1.800M16.200 7.800L18 6"/>',
} as const;

export type IconName = keyof typeof ICONS;
export const isIcon = (name: string | undefined): name is IconName => !!name && Object.prototype.hasOwnProperty.call(ICONS, name);

export function Icon({ name, sm, className }: { name: IconName; sm?: boolean; className?: string }) {
  const cls = ['icon', sm ? 'icon--sm' : '', className ?? ''].filter(Boolean).join(' ');
  return <svg className={cls} viewBox="0 0 24 24" aria-hidden="true" dangerouslySetInnerHTML={{ __html: ICONS[name] }} />;
}
