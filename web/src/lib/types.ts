import type { Title } from '../i18n';

export type Section = { code: string; title: Title; icon?: string; permission?: string; group?: string; hint?: Title };
export type NodeRef = { id: string; name: string; type: string };
export type Workplace = {
  grant_id: string;
  role: string;
  role_title: Title;
  node: NodeRef | null;
  permissions: string[];
  workplace: { code: string; title: Title; sections: Section[] } | null;
};
export type Pending = 'enroll_2fa' | 'change_password' | null;
export type Me = { account: { id: string; login: string; display_name: string }; pending: Pending; workplaces: Workplace[]; totp_secret?: string; totp_uri?: string };
export type LoginOut = { status: 'ok' | 'enroll_2fa' | 'change_password'; totp_secret?: string; totp_uri?: string };

export type OrgNode = { id: string; parent_id: string | null; type: string; name: string; status: 'active' | 'suspended' | 'archived'; params: Record<string, unknown> };
export type NodeType = { title: Title; parents: (string | null)[]; population_min?: number; population_max?: number | null; whole_rates_only?: boolean };
export type NodeTypes = Record<string, NodeType>;
export type NodeWarning = { code: string; suggested_type?: string };
export type Dependents = { staff: number; children: number };

export type Rule = { type: string; n?: number; per?: number; with_attached?: boolean; min?: number; max?: number; if_population_gt?: number; if_building?: boolean;
  equipment?: string; per_population?: number; profile?: string; more_than?: number; per_m2?: number; rate?: number; of?: string[]; rates?: number };
export type ProposalRow = { post: string; title: Title; role_code: string | null; rule: Rule; raw: number | null; rates: number | null };
export type Position = { id: string; post: string; title: Title; rates: number; norm_rates: number | null; role_code: string | null; occupied: number; proposed: number; free: number };
export type StaffNode = {
  node: OrgNode;
  positions: Position[];
  proposal: { supported: boolean; rows: ProposalRow[]; teams: { count: number; per_team: number; tolerance: number } | null };
  versions: { number: number; effective_from: string; created_at: string; author_account_id: string | null }[];
};

export type Account = { id: string; login: string; enabled: boolean };
export type Person = { id: string; full_name: string; specialty: string | null; category: string | null };
export type AssignmentStatus = 'proposed' | 'approved' | 'rejected' | 'end_proposed' | 'ended';
export type Assignment = {
  id: string; status: AssignmentStatus; kind: string; rate: number; start_date: string; end_date: string | null; reason: string | null; end_reason: string | null;
  proposed_at: string; decided_at: string | null;
  position: { id: string; post: string; title: Title; node_id: string; role_code: string | null };
  person: Person;
  account: Account | null;
};
export type TempPassword = { login: string; temporary_password: string };

export type AuditEvent = { id: string; ts: string; type: string; actor_account_id: string | null; actor: { login: string; display_name: string } | null; actor_ip: string | null; node_id: string | null; obj: string | null; payload: unknown };
export type DescriptionRow = { code: string; kind: string; version: number; status: string; sha256: string; source: string | null; published_at: string | null };
export type DescriptionDetail = { content: unknown; history: DescriptionRow[] };

/* Shtat meʼyorlari (dict.staff.norms) */
export type NormPost = { post: string; title: { uz?: string; ru?: string }; role?: string; rule: Rule; basis?: string; note?: string; combined_with?: string };
export type NormSet = { rounding: string; teams?: boolean; posts: NormPost[] };
export type Rounding = { mode: string; threshold?: number; step?: number };
export type Norms = { version: number; rounding: Record<string, Rounding>; sets: Record<string, NormSet>; [k: string]: unknown };
export type NormChange = { set: string | null; post: string; kind: 'added' | 'removed' | 'changed'; from?: Rule; to?: Rule };
export type NormCalc = { supported: boolean; rows: ProposalRow[] };
export type NormCheck = { errors: string[]; changes: NormChange[]; preview: { before: NormCalc; after: NormCalc } | null; next_version: number };
export type NormHistory = { version: number; status: string; published_at: string | null; source: string | null; author: { login: string; display_name: string } | null };
export type NormsOut = { content: Norms; history: NormHistory[] };
