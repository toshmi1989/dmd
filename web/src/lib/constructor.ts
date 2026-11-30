import type { Text } from './forms';

/* Konstruktor (4-bosqich): paketlar, qoralamalar, tekshiruv hisoboti, savollar banki, bogʻlanishlar paneli. */
export type CnPackage = { id: string; title: string; state: 'draft' | 'published' | 'rolled_back'; comment: string; created_at: string; published_at: string | null; result: Record<string, [number | null, number]> | null; rollback_of: string | null; fix?: boolean; scheduled_at: string | null; notice_minutes: number; schedule_error: string; drafts: { code: string; base_version: number | null; version: number }[] };
export type CnDraft = { code: string; base_version: number | null; version: number; content: Record<string, unknown> };
export type CnPackageFull = Omit<CnPackage, 'drafts'> & { drafts: CnDraft[] };
export type CnAffected = { code: string; kind: string; via: string };
export type CnItem = { code: string; kind: string; base_version: number | null; version: number; errors: string[]; affected: CnAffected[] };
export type CnReport = { ok: boolean; empty: boolean; scenarios?: { code: string; errors: string[] }[]; scenarios_run?: number; items: CnItem[]; broken_dependents: { code: string; kind: string; target: string }[] };
export type BankRow = { form: string; form_title: Text; field: string; type: string; label: Text; asks: string[]; sees: string[]; orphan: boolean };
export type Bank = { roles: { code: string; title: Text; used: boolean }[]; rows: BankRow[]; unused_roles: string[] };
export type LinkNode = { code: string; kind: string; title?: Text; version: number; status: 'green' | 'yellow' | 'red'; takes: { kind: string; target: string; ok: boolean }[]; used_by: string[]; gives: number; missing: { kind: string; target: string }[] };
export type Links = { nodes: LinkNode[]; summary: { green: number; yellow: number; red: number } };
export type BasisReport = { by_kind: Record<string, Record<string, number>>; total: number; undetermined: { code: string; kind: string; title?: Text; state: string; note: string }[] };
export type Notice = { id: string; title: string; at: string; minutes: number };
export type Requirement = { code: string; no: number | null; title: Text; basis?: Text; covered_by: string[]; missing: string[]; covered: boolean };
export type Coverage = { requirements: Requirement[]; uncovered: number; total: number; by_state: Record<string, number>; elements: { code: string; state: string; title?: Text; note: string }[]; acts: { code: string; title: Text; status: string }[] };

export type MapForm = { code: string; title?: Text; fields: number; exists: boolean; draft: boolean };
export type MapStep = { code: string | null; title?: Text; block: string | null; forms: MapForm[]; selected: boolean; period_dict?: string | null };
export type MapStage = { card: string; title?: Text; stage: string; draft: boolean; routes: string[]; steps: MapStep[]; has_history: boolean };
export type MapRole = {
  code: string; title: Text; service: boolean; permissions: string[]; draft: boolean;
  workplace: { code: string; title?: Text; draft: boolean; overridable: string[]; sections: { code: string; title?: Text; icon?: string }[] } | null;
  stages: MapStage[]; moves: { route: string; route_title?: Text; from: string; to: string; sla?: number | null; require: string[] }[];
};
export type RoleMapData = { roles: MapRole[]; touched: string[]; forms: { code: string; title?: Text; fields: number }[]; workplace_users: Record<string, string[]> };
