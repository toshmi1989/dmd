import type { Text } from './forms';

/* Bemor kabineti (3-bosqich): server kontrakti — /api/m/*. */
export type CabinetConfig = { enabled: boolean; orgs: { id: string; name: string; type: string; path: string[] }[] };
export type CabinetMe = { patient: { id: string; full_name: string; sex: string; age: number; birth_date: string; node_id: string; allergies: string[] }; pinfl: string; lang: string; unread: number; telegram: boolean; telegram_available: boolean; node: string };
export type CabinetBooking = { id: string; date: string; time: string; state: 'waiting' | 'taken' | 'cancelled' | 'no_show'; urgent: boolean; source: string; application: Record<string, unknown> };
export type CabinetNotice = { id: string; at: string; kind: string; text: Text; read: boolean };
export type CabinetSlot = { time: string; free: boolean };
