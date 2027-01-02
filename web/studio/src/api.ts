import type { Row, Show, Size } from "../../workspace/src/api";

export type SiteOut = {
  address: string;
  joined: boolean;
  connected: boolean;
  seen_at: string | null;
  agent: {
    version: string; disk_free_gb: number | null; disk_total_gb: number | null; memory_free_gb: number | null; memory_total_gb: number | null;
    last_export_at: string | null; export_problem: string | null;
  };
};

export type InstanceOut = {
  status: string;
  status_reason: string | null;
  url: string | null;
  operation: string | null;
  server: string;
  bundle_version: string;
  latest_version: string;
  upgrade_available: boolean;
  removed_at: string | null;
  purge_after: string | null;
  purged_at: string | null;
  /** Có khi bản chạy nằm trên server của khách. */
  site: SiteOut | null;
};

export type BusinessOut = {
  slug: string;
  name: string;
  business_types: string[];
  modules: string[];
  release_version: number;
  /** Bản mà bản chạy đang dùng. */
  running_version: number | null;
  /** Người đang xem có quyền xóa hẳn hay không; chưa tới hạn thì vẫn phải chờ. */
  can_purge: boolean;
  instance: InstanceOut;
};

export type CatalogItem = { key: string; label: string };
export type Catalog = { business_types: CatalogItem[]; module_types: (CatalogItem & { code_prefix: string })[] };

export type BusinessIn = {
  name: string;
  slug: string;
  admin_email?: string;
  /** Có mẫu ngành thì không gửi loại hình và phân hệ. */
  template?: string;
  business_types?: string[];
  modules?: string[];
  server?: string;
  /** Chạy trên server của khách; có thì không gửi `server`. */
  site?: { address: string; in_vietnam: boolean };
};

export type Template = { key: string; version: number; name: string; description: string; origin: string; todo: string[] };
export type Followed = { key: string; name: string; version: number; latest: number };
export type TemplatePart = { section: string; key: string; name: string; state: "same" | "changed" | "added" | "removed"; locked: boolean; change: Change | null };
export type TemplateStep = { section: string; key: string; name: string; kind: "take" | "ask" | "lock"; theirs: Change | null; mine: Change | null; both: boolean };
export type Choice = "mine" | "theirs" | "both";
export type Comparison = {
  revision: number; following: Followed | null; todo: string[]; parts: TemplatePart[];
  update: { version: number; notes: string[]; steps: TemplateStep[] } | null;
};

export type Server = { key: string; name: string; country: string; is_default: boolean };
export type Backup = { name: string; size: number; taken_at: string; label: string | null };

export type Finding = { code: string; message: string; blocking: boolean };
export type Change = { section: string; name: string; kind: "added" | "changed" | "removed"; details: { where: string; before: string | null; after: string | null }[]; more: number };
export type ReleaseOut = { version: number; created_at: string; created_by: string; running: boolean; reason: string | null };
export type DesignOut = {
  revision: number;
  /** Mẫu ngành bản nháp đang theo. */
  template: Followed | null;
  findings: Finding[];
  changes: Change[];
  releases: ReleaseOut[];
  sources: "fake";
  /** Bản đã gửi mà không biết bản chạy nhận chưa. */
  unanswered: number | null;
};
export type OrgUnit = { kind: "group" | "company" | "branch" | "department"; name: string; parent_id: string | null; order?: number; description?: string; tax_code?: string };
export type Connection = { platform: string; kind: "api" | "mcp" | "database" | "file"; adapter_version?: string; data_location?: "vietnam" | "abroad" | "unknown" };
export type SourceSystem = { no: number; name: string; description?: string; connection?: Connection; external_roles?: Record<string, { label: string }> };
export type Column = { table: string; field: string };
export type DataFeed = { mode: "live" | "synced"; every?: string; master?: boolean; system_id?: string; fields?: Record<string, Column> };
export type AiField = { ai: "token" | "scan" | "hide"; person?: string; part?: string; description?: string };
export type DataObject = { module_instance_id: string; table: string; label?: string; description?: string; people?: Record<string, { kind: "employee" | "customer" | "contact"; key: string }>; fields: Record<string, AiField> };
export type SystemAccess = { external_role_ids: string[]; module_access: Record<string, "read" | "write">; tools?: Record<string, "allow" | "deny"> };
export type Schedule = { time: string; days?: string[]; month_day?: number | "last" };
export type Start = { manual?: { input?: Record<string, InputField> }; assigned?: object; schedule?: Schedule; event?: { name: string; module_instance_id: string; when?: Conditions } };
export type Duty = { name: string; module_instance_ids: string[]; writes: boolean; performed_by: "person" | "agent_draft" | "agent"; start?: Start; agent_id?: string; workflow_id?: string; view_id?: string; description?: string };
export type Role = { label: string; scope: string; enabled: boolean; template?: string; source_module_type?: string; description?: string; system_access?: Record<string, SystemAccess>; duties?: Record<string, Duty>; menu?: Record<string, MenuItem>; home?: Record<string, HomeCard>; [more: string]: unknown };
export type MenuItem = { group?: string; order: number; hide_methods?: string[] };
export type HomeCard = { view_id: string; block: string; order: number; size?: Size };
export type Source = { tool: string; module_instance_id?: string; with?: Record<string, unknown> };
export type ViewBlock = { kind: string; title?: string; order: number; size?: Size; source?: Source; sources?: { left: Source; right: Source }; show: Show };
export type ViewFilter = { label: string; type: string; default?: unknown; options?: string[] };
export type ViewMethod = { label: string; on: { block?: string; event: string }; run: { tool?: string; workflow_id?: string; ask_agent?: string; open_view_id?: string; export?: string }; with?: Record<string, unknown>; [more: string]: unknown };
export type ViewDoc = { label: string; module_instance_id: string; template?: string; filters?: Record<string, ViewFilter>; blocks: Record<string, ViewBlock>; methods?: Record<string, ViewMethod>; description?: string };
export type ReadTool = { label: string; module_type: string; filters: string[]; fields: Record<string, { label: string; format: string }> };
export type ViewTemplate = { id: string; module_type: string; view: Omit<ViewDoc, "module_instance_id">; workflow_ids: string[] };
/** Màn hình vẽ bằng số liệu mẫu. */
export type PreviewOut = { label: string; range: [string, string] | null; blocks: { key: string; kind: string; title: string | null; size: Size; show: Show; ready: boolean; rows: Row[]; more: boolean; reason: string | null; missing: string[] }[] };
export type Platform = { key: string; name: string; version: string; kind: Connection["kind"]; personal: Record<string, Record<string, string>>; entities: Record<string, { read: "live" | "list" | "import" | "none"; fields: Record<string, Column> }> };
export type RoleTemplate = { key: string; label: string; scope: string; source_module_type: string | null; access: Record<string, "read" | "write">; duties: [string, string, boolean][] };
export type FieldType = "string" | "number" | "boolean" | "date" | "money" | "percent" | "list" | "object";
export type ToolField = { label: string; type: string; required: boolean };
export type Tool = { label: string; module_type: string; risk: string; inputs: Record<string, ToolField>; outputs: Record<string, ToolField>; undo?: string };
export type SourceEvent = { label: string; module_type: string; match: string[]; outputs: Record<string, ToolField> };

export type Scalar = string | number | boolean | null;
export type Op = "gt" | "gte" | "lt" | "lte" | "eq" | "ne" | "in";
export type Conditions = Record<string, Partial<Record<Op, Scalar | Scalar[]>>>;
export type Approver = { role_id: string; at: "unit" | "branch" | "company" | "group" };
export type InputField = { type: FieldType; label?: string; required?: boolean };
export type Param = {
  label: string; type: "number" | "percent" | "money" | "duration" | "boolean" | "choice" | "time"; unit?: string; default: string | number | boolean; min?: number; max?: number;
  options?: (string | number | boolean)[]; apply: "on_start" | "immediately"; second_approval?: boolean; per_org_unit?: boolean; description?: string;
};
export type ParamCheck = { left: string; op: "lt" | "lte" | "gt" | "gte" | "ne"; right: string; message: string };
export type Fact = { tool: string; module_instance_id: string; with?: Record<string, Scalar | Scalar[]>; field: string; on_missing: "block" | "exception"; max_age?: string };
export type Calc = Partial<Record<"add" | "subtract" | "multiply", (string | number)[]>>;
export type RuleRow = { when: Conditions; then: { action: string; levels?: Approver[][]; values?: Record<string, Scalar | Scalar[]> } };
export type Rule = {
  name: string; kind: "dynamic" | "hard"; apply: "on_start" | "immediately"; module_instance_ids?: string[]; org_unit_ids?: string[]; effective_from?: string; effective_to?: string;
  source?: { document: string; clause?: string }; input?: Record<string, InputField>; facts?: Record<string, Fact>; calc?: Record<string, Calc>; description?: string;
  rows?: RuleRow[]; replaces?: string;
  on_tool?: string | string[]; when?: Conditions; effect?: "block" | "require_approval"; levels?: Approver[][]; expires_after?: string; message?: string;
  waiver?: { approvers: Approver[]; uses: 1; expires_after: string };
};
export type RuleTest = {
  name: string; rule_id: string; input: Record<string, unknown>; facts?: Record<string, unknown>; params?: Record<string, unknown>; description?: string;
  expect: { action?: string; levels?: string[][]; triggered?: boolean; values?: Record<string, unknown> };
};
export type StepType = "tool" | "rule" | "approval" | "human_task" | "wait_event" | "timer" | "parallel" | "agent" | "notify" | "subflow";
export type Next = string | { field: string; cases: Record<string, string>; default: string };
export type Bindings = Record<string, Scalar | Scalar[]>;
/** Một bước của luồng. Loại nào có ô nào do schema quy định; ở đây gộp chung cho dễ sửa. */
export type Step = {
  type: StepType; name?: string; description?: string; next?: Next; on?: Record<string, string>; on_blocked?: string; branches?: string[]; join?: string; with?: Bindings;
  tool?: string; module_instance_id?: string; as?: string; for_each?: string; undo?: string | { role_id: string; instruction: string };
  rule_id?: string; levels?: string | Approver[][]; remind_every?: string; expires_after?: string; return_to?: { step: string; max_rounds: number };
  role_id?: string; at?: Approver["at"]; duty_id?: string; view_id?: string; review_of?: string; remind_after?: string; output?: Record<string, InputField>;
  agent_id?: string; event?: string; match?: Bindings; wait?: string; to?: string | { role_id: string; at: Approver["at"] } | { customer_id: string }; text?: string; workflow_id?: string;
};
export type FlowEnd = { result: "success" | "stopped" | "exception"; undo?: boolean; message?: string };
export type Flow = { name: string; start: Start; first: string; cancel_by?: string[]; steps: Record<string, Step>; ends: Record<string, FlowEnd>; description?: string };
export type Agent = { label: string; kind: "workflow_step" | "background"; instructions: string; skills?: string[]; tools: string[]; module_instance_ids: string[]; limits: { max_steps: number; max_cost_vnd?: number }; model_profile?: "fast" | "default" | "strong" };
/** `have`: tới mỗi bước thì những bước nào chắc chắn đã xong. */
export type FlowCheck = { have: Record<string, string[]>; findings: Finding[] };
/** `asks`: bước đang chờ câu trả lời giả; trống là đã chạy tới cuối. */
export type FlowTrial = { path: { step: string; to: string; data: Record<string, unknown> }[]; asks: string | null; missing: string | null; end: string | null; result: string | null; reason: string | null; error: string | null };
export type FlowTest = { name: string; workflow_id: string; input: Record<string, unknown>; answers: Record<string, { outcome?: string; data?: Record<string, unknown> }>; params?: Record<string, unknown>; facts?: Record<string, unknown>; expect: { end: string; visits?: string[]; skips?: string[] }; description?: string };
export type RuleTrial = { action: string | null; levels: string[][]; row: number | null; values: Record<string, unknown>; triggered: boolean | null; missing: string | null; error: string | null };

export type DesignCatalog = {
  platforms: Platform[]; role_templates: RoleTemplate[]; view_templates: ViewTemplate[]; read_tools: Record<string, ReadTool>;
  tools: Record<string, Tool>; events: Record<string, SourceEvent>;
  entities: Record<string, { label: string; shared: boolean; module_type: string; fields: Record<string, { label: string; personal: string | null }> }>;
};
export type ModuleInstance = { type: string; code: string; label?: string; system_id: string; description?: string; org_unit_ids?: string[]; data?: Record<string, DataFeed> };
export type Profile = {
  name: string; business_types: string[]; structure: "small_company" | "single_company" | "multi_company"; expected_users?: string; description?: string;
  working_time?: { days: string[]; start: string; end: string };
  approval_policy?: { owner_role_id?: string; owner_self_approve?: boolean; second_approval_fallback?: "block" | "delay_24h" };
};
/** Chỉ những phần các trang đang sửa được; phần còn lại vẫn nằm nguyên trong bản nháp. */
export type Doc = { business: Profile; org_units: Record<string, OrgUnit>; systems: Record<string, SourceSystem>; module_instances: Record<string, ModuleInstance>;
  roles: Record<string, Role>; data_objects?: Record<string, DataObject>; workflows?: Record<string, Flow>; agents?: Record<string, Agent>; layout?: Record<string, { x: number; y: number }>; views?: Record<string, ViewDoc>;
  params?: Record<string, Param>; param_checks?: Record<string, ParamCheck>; rules?: Record<string, Rule>; tests?: Record<string, RuleTest | FlowTest> };
export type DraftOut = { revision: number; doc: Doc };
/** `before` là nội dung người sửa đã thấy, null là chưa có; `value` null là bỏ. */
export type Edit = { section: keyof Doc; key?: string; before: unknown; value: unknown };
export type Problem = { path: string; message: string };

export type TrialField = { name: string; label: string; type: "number" | "percent" | "money" | "boolean"; required: boolean };
export type TrialFlow = { workflow_id: string; name: string; fields: TrialField[] };
export type TrialOffer = {
  available: boolean; reason: string | null; flows: TrialFlow[];
  /** Công nợ lấy từ file nên phải thử với một khách có trong file. */
  customer_from_file: boolean;
};
export type TrialResult = {
  status: "done" | "stopped" | "cancelled";
  lines: { at: string; step: string | null; text: string }[];
};

/** Phần chỉ bản chạy biết. Chưa hỏi được thì `reason` nói vì sao. */
type Asked = { available: boolean; reason: string | null };

export type Value = number | boolean | string;
export type NumberType = "number" | "percent" | "money" | "boolean" | "duration" | "time" | "choice";
export type BusinessNumber = {
  param: string; label: string; type: NumberType; description: string | null; unit: string | null;
  default: Value; value: Value; min: number | null; max: number | null; options: Value[] | null;
  /** Số của lần đổi đang áp dụng; trống là đang theo mặc định. */
  version: number | null;
  /** Có số tự đặt mà bản đang chạy không nhận. */
  fallen_back: boolean;
  /** Có tự đặt ở chính chỗ này, đang dùng hoặc đã hẹn, nên bỏ được. */
  held: boolean;
  planned: PlannedNumber[];
  second_approval: boolean; per_org_unit: boolean;
  /** Những đơn vị có thể khác mức chung, kể cả đơn vị chỉ theo cấp trên của nó. */
  units: UnitNumber[];
};
/** Số sẽ dùng từ lúc đó, sớm nhất đứng trước. */
export type PlannedNumber = { value: Value; effective_at: string };
export type UnitNumber = { org_unit_id: string; name: string; value: Value; version: number | null; fallen_back: boolean; held: boolean; planned: PlannedNumber[] };
export type NumberChange = { param: string; org_unit_id: string | null; value: Value | null };
export type NumberVersion = {
  no: number; kind: "params" | "holidays"; status: "waiting" | "applied" | "rejected"; reason: string;
  proposed_by: string; proposed_at: string; effective_at: string | null;
  decided_by: string | null; decided_at: string | null; decision_note: string | null; changes: NumberChange[];
};
export type NumbersState = {
  base: number; params: BusinessNumber[]; versions: NumberVersion[]; holidays: [string, string][]; org_units: Record<string, string>;
};
export type ConfigOut = Asked & {
  /** Có tài khoản khác xác nhận được không. */
  others: boolean;
  held: string[]; state: NumbersState | null;
};

export type FileLoad = {
  rows: number; loaded_by: string; loaded_at: string; current: boolean;
  totals: { label: string; value: number; before: number | null }[];
};
export type FileFeed = { system_id: string; system: string; entity: string; label: string; every: string | null; loads: FileLoad[] };
export type FilesOut = Asked & { files: FileFeed[] };

export type ScheduleOut = Asked & {
  state: {
    duties: { duty_id: string; name: string; role: string; next_at: string | null; waiting_for: "ai" | "person" | "input" | null; units_differ: boolean }[];
    past: { duty_id: string; name: string; unit: string; planned_at: string; run_id: string | null; status: string | null; skipped_reason: string | null }[];
  } | null;
};

export type AiProvider = { id: string; label: string; model: string; key: boolean };
export type Assistant = { key: boolean; provider: string | null; providers: AiProvider[]; down: string | null; spent_vnd: number; month_vnd: number };
export type Proposal = {
  reason: string; document: string | null; clause: string | null; changes: Change[];
  /** Chỉ những lỗi do đề xuất này sinh ra. */
  findings: Finding[]; tests: { name: string; wrong: string[] }[];
  /** Bản nháp đã đổi từ lúc trợ lý đọc, không nhận được nữa. */
  stale: boolean;
};
export type Turn = {
  id: string; asked_at: string; question: string; status: "running" | "done" | "failed"; steps: string[]; said: string | null; fake: boolean;
  proposal: Proposal | null; decided: "accepted" | "dropped" | null;
};

/** Một doanh nghiệp ở trang Vận hành. `late`: đáng lẽ đã được hỏi thăm rồi mà chưa. */
export type WatchOut = {
  slug: string; name: string; status: string; operation: string | null; bundle_version: string; asked_at: string | null; partial: boolean; late: boolean;
  problems: { code: string; text: string; todo: string; since: string | null }[];
};
export type Me = { email: string; name: string; is_admin: boolean };
/** `next`: còn phải làm gì trước khi vào, null là vào được rồi. */
export type SignedIn = Me & { next: "code" | "setup" | null };
export type Setup = { secret: string; held: string; qr: string[] };
export type Account = Me & { id: string; active: boolean; has_password: boolean };
export type Member = { email: string; name: string };

/** Phiên đang dùng không còn nữa. Phiên nằm trong cookie mà mã trên trang không đọc được. */
export const UNAUTHORIZED_EVENT = "control-unauthorized";
const EXPECTS_401 = ["/api/login", "/api/me"];

export class ApiError extends Error {
  /** problems: những chỗ sai trong file vừa gửi, nếu có. */
  constructor(public status: number, message: string, public problems: Problem[] = []) {
    super(message);
  }
}

/** Lấy câu thông báo từ "detail" của FastAPI: chuỗi, {message}, hoặc danh sách lỗi kiểm dữ liệu. */
function detailMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => String((d as { msg?: string }).msg ?? "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  return `Lỗi ${status}`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && !EXPECTS_401.includes(path)) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  if (!res.ok) {
    const detail = (data as { detail?: unknown }).detail;
    throw new ApiError(res.status, detailMessage(detail, res.status), (detail as { problems?: Problem[] } | undefined)?.problems);
  }
  return data as T;
}

const at = (slug: string, action = "") => `/api/businesses/${encodeURIComponent(slug)}${action && `/${action}`}`;

export const api = {
  me: () => request<SignedIn>("GET", "/api/me"),
  login: (email: string, password: string) => request<SignedIn>("POST", "/api/login", { email, password }),
  logout: () => request<unknown>("POST", "/api/logout"),
  setPassword: (token: string, password: string) => request<SignedIn>("POST", "/api/password", { token, password }),
  startSetup: () => request<Setup>("POST", "/api/second-step/setup"),
  secondStep: (code: string, held?: string) => request<SignedIn>("POST", "/api/second-step", { code, held }),
  users: () => request<Account[]>("GET", "/api/users"),
  addUser: (body: Me) => request<{ user: Account; link: string }>("POST", "/api/users", body),
  newLink: (id: string) => request<{ link: string }>("POST", `/api/users/${id}/link`),
  setActive: (id: string, active: boolean) => request<Account>("PATCH", `/api/users/${id}`, { active }),
  installCommand: (slug: string) => request<{ command: string; expires_at: string }>("POST", at(slug, "site/install")),
  changeAddress: (slug: string, address: string) => request<SiteOut>("PUT", at(slug, "site/address"), { address }),
  members: (slug: string) => request<Member[]>("GET", at(slug, "members")),
  /** Chỉ gửi phần thay đổi: danh sách trên trang có thể đã cũ. */
  changeMembers: (slug: string, change: { add: string[] } | { remove: string[] }) =>
    request<Member[]>("PATCH", at(slug, "members"), change),
  catalog: () => request<Catalog>("GET", "/api/catalog"),
  designCatalog: () => request<DesignCatalog>("GET", "/api/catalog/design"),
  templates: () => request<Template[]>("GET", "/api/templates"),
  comparison: (slug: string) => request<Comparison>("GET", at(slug, "template")),
  follow: (slug: string, body: { revision: number; key: string | null; replace?: boolean }) => request<Comparison>("PUT", at(slug, "template"), body),
  resetParts: (slug: string, revision: number, parts: { section: string; key: string }[]) => request<Comparison>("POST", at(slug, "template/reset"), { revision, parts }),
  upgradeTemplate: (slug: string, body: { revision: number; version: number; choices: { section: string; key: string; choice: Choice }[] }) =>
    request<Comparison>("POST", at(slug, "template/upgrade"), body),
  listBusinesses: () => request<BusinessOut[]>("GET", "/api/businesses"),
  watch: () => request<WatchOut[]>("GET", "/api/watch"),
  rotateKey: (slug: string) => request<{ resealed: number }>("POST", at(slug, "key")),
  getBusiness: (slug: string) => request<BusinessOut>("GET", at(slug)),
  createBusiness: (body: BusinessIn) => request<BusinessOut>("POST", "/api/businesses", body),
  /** Không ghi số bản thì phát hành bản nháp; có số thì dùng lại bản đó. */
  /** Gửi bản nháp (`revision`: lần sửa đang nhìn thấy), hoặc dùng lại một bản cũ. */
  publish: (slug: string, what: { revision: number } | { version: number; reason: string }) => request<BusinessOut>("POST", at(slug, "publish"), what),
  design: (slug: string) => request<DesignOut>("GET", at(slug, "design")),
  uploadDesign: (slug: string, revision: number, doc: unknown) =>
    request<DesignOut>("PUT", at(slug, "design/file"), { revision, doc }),
  draft: (slug: string) => request<DraftOut>("GET", at(slug, "design/doc")),
  preview: (slug: string, view: string) => request<PreviewOut>("GET", at(slug, `design/preview/${encodeURIComponent(view)}`)),
  tests: (slug: string) => request<{ results: Record<string, string[]> }>("GET", at(slug, "design/tests")),
  tryRule: (slug: string, body: { rule: Rule; input: Record<string, unknown>; facts: Record<string, unknown>; params: Record<string, unknown> }) =>
    request<RuleTrial>("POST", at(slug, "design/rule-trial"), body),
  checkFlow: (slug: string, body: { workflow_id: string; workflow: Flow }) => request<FlowCheck>("POST", at(slug, "design/flow-check"), body),
  tryFlow: (slug: string, body: { workflow: Flow } & Pick<FlowTest, "input" | "answers"> & Required<Pick<FlowTest, "facts" | "params">>) => request<FlowTrial>("POST", at(slug, "design/flow-trial"), body),
  editDraft: (slug: string, edits: Edit[]) => request<DraftOut>("PATCH", at(slug, "design/items"), { edits }),
  useExample: (slug: string, revision: number) => request<DesignOut>("POST", at(slug, "design/example"), { revision }),
  assistant: () => request<Assistant>("GET", "/api/assistant"),
  putAiKey: (key: string, provider: string) => request<Assistant>("PUT", "/api/assistant/key", { key, provider }),
  chooseAi: (provider: string) => request<Assistant>("PUT", "/api/assistant/provider", { provider }),
  dropAiKey: (provider: string) => request<Assistant>("DELETE", `/api/assistant/key?provider=${provider}`),
  turns: (slug: string) => request<Turn[]>("GET", at(slug, "assist")),
  ask: (slug: string, question: string) => request<Turn>("POST", at(slug, "assist"), { question }),
  accept: (slug: string, id: string) => request<DraftOut>("POST", at(slug, `assist/${id}/accept`)),
  drop: (slug: string, id: string) => request<unknown>("POST", at(slug, `assist/${id}/drop`)),
  draftFile: (slug: string) => at(slug, "design/file"),
  releaseFile: (slug: string, version: number) => at(slug, `releases/${version}/file`),
  trialOffer: (slug: string) => request<TrialOffer>("GET", at(slug, "trial")),
  runTrial: (slug: string, workflow_id: string, values: Record<string, number | boolean>, customer_id?: string) =>
    request<TrialResult>("POST", at(slug, "trial"), { workflow_id, values, customer_id }),
  config: (slug: string) => request<ConfigOut>("GET", at(slug, "config")),
  /** `base`: lần đổi mới nhất đang nhìn thấy, để không đè lên số người khác vừa đổi. */
  propose: (slug: string, body: { changes: NumberChange[]; reason: string; base: number; effective_at: string | null }) =>
    request<ConfigOut>("POST", at(slug, "config"), body),
  setHolidays: (slug: string, body: { days: Record<string, string>; reason: string; base: number }) =>
    request<ConfigOut>("POST", at(slug, "config/holidays"), body),
  decide: (slug: string, no: number, approve: boolean, note: string) =>
    request<ConfigOut>("POST", at(slug, `config/${no}/decision`), { approve, note }),
  files: (slug: string) => request<FilesOut>("GET", at(slug, "files")),
  fileLink: (slug: string, system_id: string, entity: string) =>
    request<{ url: string; expires_at: string }>("POST", at(slug, "files/link"), { system_id, entity }),
  inviteAdmin: (slug: string, email: string, name: string) => request<{ link: string; hours: number }>("POST", at(slug, "admin-link"), { email, name }),
  schedule: (slug: string) => request<ScheduleOut>("GET", at(slug, "schedule")),
  retry: (slug: string) => request<BusinessOut>("POST", at(slug, "retry")),
  servers: () => request<Server[]>("GET", "/api/servers"),
  pause: (slug: string) => request<BusinessOut>("POST", at(slug, "pause")),
  resume: (slug: string) => request<BusinessOut>("POST", at(slug, "resume")),
  upgrade: (slug: string) => request<BusinessOut>("POST", at(slug, "upgrade")),
  upgradeAll: () => request<{ target: string; slugs: string[] }>("POST", "/api/upgrades"),
  remove: (slug: string, confirm_name: string) => request<BusinessOut>("POST", at(slug, "remove"), { confirm_name }),
  rebuild: (slug: string) => request<BusinessOut>("POST", at(slug, "rebuild")),
  purge: (slug: string, confirm_name: string) => request<BusinessOut>("POST", at(slug, "purge"), { confirm_name }),
  backups: (slug: string) => request<Backup[]>("GET", at(slug, "backups")),
  restore: (slug: string, backup: string, confirm_name: string) =>
    request<BusinessOut>("POST", at(slug, "restore"), { backup, confirm_name }),
};
