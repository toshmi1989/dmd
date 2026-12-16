import type { Values } from './conditions';
import type { FormDesc, Run, Text } from './forms';

/* Qabul (vizit) API javoblari: server/dmd/modules/visits/http.py va service.py boʻyicha. */

/** Navbatni yangilash oraligʻi, soniya (TZ: navbat oʻzi yangilanadi). Dizayn davomiyligi emas — soʻrov chastotasi. */
export const QUEUE_POLL_SECONDS = 15;

export type Sex = 'f' | 'm';
export type Patient = { id: string; full_name: string; sex: Sex; birth_date: string; node_id: string; allergies: string[]; risk_group: number | null; age: number; age_months: number; pregnant: boolean; chronic: string[] };
export type VisitSummary = { id: string; stage: string; urgent: boolean; purpose: string; signed: boolean; document_id: string | null; patient: Patient; booking: { time: string; source: string } | null; kind?: VisitKind; track?: VisitTrack | null };
export type QueueItem = { id: string; stage: string; urgent: boolean; purpose: string; wait_minutes: number; sla_minutes?: number | null; wait_exceeded?: boolean; priority?: string[]; booked: string | null; time: string | null; booking_id?: string; can_take?: boolean; track?: Track | null; track_set?: boolean; patient: Pick<Patient, 'id' | 'full_name' | 'sex' | 'age' | 'allergies' | 'risk_group'> };

export type FormState = 'empty' | 'draft' | 'done' | 'refused' | 'carried' | 'prefilled';
export const FILLED: readonly FormState[] = ['done', 'refused', 'carried'];
/** readonly — roʻlga bu shakl faqat koʻrish uchun; own — shu rol soʻraydigan maydonlar (null — hammasi): boshqasining javobi oʻzgartirilmaydi. */
export type FormItem = { code: string; version: number; form: FormDesc; answers: Values; state: FormState; carried_from: string | null; role: string | null; run: Run; readonly: boolean; own: string[] | null; period_months?: number | null; valid_until?: string | null; source: string | null; info: Record<string, string> | null;
  /** Marshrutlash shakli: oʻlchovlar va xavfli belgilar boʻyicha taklif; context — shart uchun ctx.vitals. */
  hint?: RoutingHint | null; context?: Values | null;
  /** Oʻtkir murojaat: hamshira belgilagan shikoyatlarga tegishli boʻlimlar — birinchi va ochiq. */
  focus?: string[] | null;
  /** Surunkali: oʻtgan imzolangan kartada shu shakl bor — «Oʻtgan safardagidek» taklifi. */
  last?: { date: string; n: number } | null };
export type RoutingHint = { level: 'danger' | 'warn' | null; suggest: 'emergency' | 'urgent' | null; flags: { label: Text; value: Text | number | string; level: 'danger' | 'warn'; norm?: string | null }[] };
/** Murojaat turi: oʻtkir / surunkali / profilaktika — soʻrov chuqurligi shunga qarab; xavfli belgilar va skrining har doim. */
export type Track = 'acute' | 'chronic' | 'prevent';
export type VisitTrack = { options: Track[]; value: Track | null; suggested: Track | null; why: 'purpose' | 'complaints' | 'dispensary' | null; dispensary: string[] };
export type VisitKind = { options: ('first' | 'repeated')[]; value: 'first' | 'repeated' | null; suggested: 'first' | 'repeated' };
export type Dynamics = { signed_at: string; dx: Dx[]; orders: Order[]; rx: Rx[]; complaints: { answers: Record<string, unknown>; form: FormDesc } | null } | null;
export type Block = 'dynamics' | 'attention' | 'dx' | 'plan' | 'sign' | 'advice' | 'education' | 'rx';
export type Step = { code: string; title: Text; readonly: boolean; block: Block | null; forms: FormItem[]; complete: boolean };
export type Attention = { form: string | null; field: string | null; label: Text; value: Text | string | number | string[]; level: 'warn' | 'danger' };
export type Danger = { form: string; field: string; label: Text; value: Text };
export type Flag = { form: string; field: string; label: Text; value: number | string; level: 'warn' | 'danger'; norm: string | null };
/* clinical — DMED reyestridagi klinik formulirovka: uz (lotin), cyr (manba), base/segs — tanlangan asos va belgilar. */
export type Dx = { code: string; title: Text; kind?: 'main' | 'concomitant'; suspected?: boolean;
  clinical?: { uz: string; cyr: string; base: number; segs: number[]; values: Record<string, string> } | null };
/* Tavsiya manbasi: protokol hujjati va sahifasi (PDF #page=N bilan ochiladi). */
export type Ref = { src: string; title: Text; page?: number | null; url?: string | null; order?: Text | null };
export type Reason = { kind: 'form' | 'rule' | 'screening' | 'chronic' | 'therapy'; source: string; text: Text | string | null; basis?: { act?: string; ref?: string; state?: string } | null; sex?: Sex; age?: number; refs?: Ref[]; grounds?: Text[] };
export type RxCheck = { kind: 'allergy' | 'pregnancy' | 'egfr' | 'interaction' | 'registry' | 'age' | 'kg'; level: 'danger' | 'warn' | 'info'; text: Text; adjusted?: boolean;
  with?: string; current?: boolean; rule?: string; basis?: string };   // interaction: bilan oʻzaro taʼsir — qaysi dori, allaqachon qabul qilyaptimi, manba
export type Protocol = { code: string; title: Text; specialty?: Text | null; protocol_url?: string | null; standard_url?: string | null; note?: Text | null; order?: Text | null };
export type SpecBooking = { doctor: { id: string; name: Text }; room: string; date: string; time: string };
export type SpecSlot = SpecBooking & { id: string };
export type Order = { kind: string; code: string; reason: Reason | null; title?: Text | null; booking?: SpecBooking | null };
export type Fresh = { state: 'valid'; date: string; until: string } | { state: 'pending'; date: string };
export type Suggestion = { kind: string; code: string; title: Text; reasons: Reason[];
  /* faqat tahlil: shu tahlil yaqinda topshirilgan va hali amal qiladi yoki allaqachon tayinlangan — qayta tayinlash shart emas */
  fresh?: Fresh;
  /* faqat dori: shu qoida bilan birga tavsiya etilgan dorilar (masalan, AG: iAPF + KK) */
  together?: string[];
  /* faqat dori (kind: rx): doza va sxema qoidadan, tekshiruvlar — allergiya, homiladorlik, KFT */
  latin?: string; dose?: string; freq?: number; days?: number; line?: string; signa?: Text; mode?: 'start' | 'add' | 'continue'; checks?: RxCheck[] };
export type TodoStep = { step: string; title: Text; forms: { code: string; missing: string[]; confirm: string | null }[] };
export type Card = {
  visit: VisitSummary; card: { code: string; title: Text; role: string }; steps: Step[]; attention: Attention[]; danger: Danger[]; flags?: Flag[]; dx: Dx[]; orders: Order[]; todo: TodoStep[]; rx?: Rx[]; next?: { to: string; require: string[] }[];
  /** Profilaktik qabul: jinsi va yoshiga koʻra nima kerak va nima bajarildi. */
  checklist?: CheckItem[] | null;
  /** Bemor pasporti: hisob, doimiy dorilar, koʻrsatkichlar dinamikasi, muddati oʻtganlar. Maʼlumot yoʻq — null. */
  passport?: Passport | null;
};
export type Passport = {
  dispensary: { id: string; icd: string; nosology: string; title: Text | null; per_year: number; since: string; last: string | null; next: string | null; overdue: number; overdue_since: string | null }[];
  chronic: { code: string; title: Text | null }[];
  recent: { code: string; title: Text | null; last: string; n: number }[];
  therapy: { code: string; title: Text | null; latin: string | null; dose: string; freq: number; since: string }[];
  measures: { key: string; title: Text; unit: string; series: { values: number[]; date: string }[] }[];
  labs: { key: string; title: Text; unit: string; values: { value: number; flag: string | null; date: string }[] }[];
  overdue: { kind: 'dispensary' | 'screening' | 'vaccine'; code: string; title: Text | null | string; date?: string | null; n?: number; program?: Text; label?: string }[];
  pregnant: boolean; visits_year: number; last_visit: string | null;
};
export type CheckItem = { group: 'measure' | 'screen' | 'test' | 'vaccine'; code: string; title: Text; state: 'done' | 'fresh' | 'ordered' | 'refused' | 'due' | 'overdue' | 'soon'; date?: string | null; program?: Text; label?: string };
/* group — rubrikada aniqlashtirilgan kodlar bor; dmed=false — kod DMED roʻyxatida yoʻq (JSST yangilanishi); dual — qoʻsh kodlash (+ sabab, * koʻrinish). */
export type DxFound = Dx & { allowed: boolean; only_sex: Sex | null; age_note?: Text | null; n?: number; scope?: 'mine' | 'clinic'; group?: boolean; dmed?: boolean; dual?: '+' | '*' | null; parent?: { code: string; title: Text } | null };
/** Kartani imzodan oldin tekshirish: shifokor tasdiqlaydi yoki tuzatadi; maʼlumot oʻzgarsa — qayta soʻraladi. */
export type ReviewItem = { code: string; kind: 'dx_age' | 'rule' | 'repeat' | 'dates'; text: Text; step: string | null; form: string | null; sig: string; confirmed: boolean; refs?: Ref[] };
export type Signature = { provider: string; trial: boolean; signer_name?: string; note?: Text };
export type Signed = { document_id: string; sha256: string; signature: Signature; signed_at: string; stage: string; visit_id?: string; text?: { uz?: RecordSection[]; ru?: RecordSection[] };
  /** Bemorga eslatma (dorilar, keyingi nazorat, xavfli belgilar) va qayerga ketgani: telegram / cabinet / null — kabineti yoʻq. */
  memo?: { uz: string; ru: string } | null; memo_to?: 'telegram' | 'cabinet' | null };
/** Dispanser hisobidagi bemor: keyingi nazorat — tizim taklif qiladi, shifokor muddat va vaqtni tanlaydi. */
export type NextControl = { suggested: number; why: 'changed' | 'plan'; regular: number; days: number; options: number[]; icd: string[]; day: string; times: string[]; booked: { id: string; day: string; time: string } | null };
export type HistoryItem = {
  id: string; signed_at: string; group: string; full: boolean; intact: boolean; signature: Signature; org?: string | null;
  content: { visit?: { purpose?: string; kind?: string | null; track?: Track | null }; dx?: Dx[]; orders?: Order[]; attention?: Attention[]; rx?: Rx[]; text?: { uz?: RecordSection[]; ru?: RecordSection[] }; forms?: { code: string; form?: FormDesc }[] };
};
export type History = { items: HistoryItem[]; full: number; required: boolean; seen: boolean; can_open: boolean };
export type SaveOut = { state: FormState; run: Run };
export type MoveOut = { stage: string; urgent: boolean; branched: boolean };
export type AdviceItem = { text: Text; source: string; explain?: Text | string | null; grounds?: Text[] };
/** Validatsiyalangan xavf shkalasi (FINDRISC, SCORE2): ball yoki foiz, toifa, nimadan hisoblangani va nima yetishmasligi. */
export type ScoreItem = { label: Text; value: Text | string | null; min?: number; max?: number; note?: Text | null };
export type Score = {
  code: 'findrisc' | 'score2' | 'crb65' | 'centor'; title: Text; level?: 'ok' | 'warn' | 'danger'; extra?: Text; applicable: boolean; reason?: Text;
  value?: number | null; min?: number; max?: number; model?: string; region?: Text;
  category?: Text | string | null; category_title?: Text; category_min?: Text | null; action_min?: Text | null; risk10?: string | null; action?: Text | null; band175?: string;
  items?: ScoreItem[]; missing?: Text[]; suggest?: string[];
};
export type Advice = { warnings: AdviceItem[]; notes: AdviceItem[]; scores?: Score[]; skipped?: { title: Text; reason: Text }[] };
export type CatalogItem = { kind: string; code: string; title: Text };
/** Shifokor rejasiga kiradigan tayinlov turlari; oʻqitish mavzulari (education) alohida saqlanadi. */
export const PLAN_KINDS: readonly string[] = ['lab', 'fd', 'referral'];
/* Retseptlar: faqat XPN (xalqaro patentlanmagan nom) boʻyicha; lotincha qatorni server tuzadi. */
export type Rx = { mates_missing?: { code: string; latin: string }[]; allergy?: string | null; checks?: RxCheck[]; code: string; dose: string; freq: number; days: number;
  /** Suyuq shakl (suspenziya, sirop, tomchi): bir qabuldagi hajm, birligi, vazn yoki yoshga koʻra taklif, flakonlar soni. */
  amount?: number | null; unit?: 'ml' | 'gtt' | null; suggest_amount?: number | null; packs?: number | null;
  line: string; signa: Text; reason?: { text?: Text | string | null; source?: string; refs?: Ref[]; skip?: RxSkip } | null };
/** Tavsiya etilgan kombinatsiyaning ikkinchi dorisi tayinlanmadi — sababi bir bosishda (server: record.SKIP_WHY). */
export type RxSkip = { codes: string[]; why: string; names?: string[] };

export type RxReg = { n: number; until: string | null; trade: string[] };
export type RxCatalog = {
  items: { code: string; title: Text; latin: string; form?: string; doses: string[]; freq_per_day?: number; days?: number; reg?: RxReg }[]; freq_options: number[]; days_options: number[];
  registry?: { title: string; url: string; date: string; records: number } | null; unlisted?: { ru: string; atc: string; n: number; trade: string[] }[];
};
export type RecordSection = { title: string; lines: string[] };
export type RiskGroup = {
  proposed: number; reasons: { group: number; text: Text }[]; groups: { number: number; title: Text }[];
  confirmed: number | null; previous: number | null; basis?: { act?: string; ref?: string; state?: string } | null; adult: boolean;
};
