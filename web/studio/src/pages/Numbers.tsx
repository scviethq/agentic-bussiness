import { useId, useState, type FormEvent } from "react";
import { ApiError, api, type BusinessNumber, type BusinessOut, type ConfigOut, type Me, type NumberChange, type NumberVersion, type NumbersState, type PlannedNumber, type UnitNumber, type Value } from "../api";
import { day, sayWait, vn, when } from "../format";
import { Panel } from "./Panel";
import { useAsked } from "./useAsked";

const STATUS: Record<NumberVersion["status"], string> = { waiting: "Đang chờ xác nhận", applied: "Đã áp dụng", rejected: "Không áp dụng" };
const NUMERIC = ["number", "percent", "money"];

function say(p: Pick<BusinessNumber, "type" | "unit">, v: Value): string {
  if (typeof v === "boolean") return v ? "có" : "không";
  if (typeof v === "string") return p.type === "duration" ? sayWait(v) : v;
  return `${vn(v)}${p.type === "percent" ? "%" : p.unit ? ` ${p.unit}` : ""}`;
}

const choices = (p: BusinessNumber): Value[] | null => p.options ?? (p.type === "boolean" ? [true, false] : null);

function limits(p: BusinessNumber): string {
  if (p.options) return "";
  return [p.min !== null && `từ ${say(p, p.min)}`, p.max !== null && `đến ${say(p, p.max)}`].filter(Boolean).join(" ");
}

/** "Mức chiết khấu tự duyệt thành 7%, riêng Phòng Kinh doanh". */
function changeText(c: NumberChange, state: NumbersState): string {
  const p = state.params.find((x) => x.param === c.param);
  const to = c.value === null ? (c.org_unit_id ? "theo mức chung" : "về mặc định") : `thành ${p ? say(p, c.value) : String(c.value)}`;
  return `${p?.label ?? c.param} ${to}${c.org_unit_id ? `, riêng ${state.org_units[c.org_unit_id] ?? c.org_unit_id}` : ""}`;
}

const later = (p: BusinessNumber, planned: PlannedNumber[]) => planned.map((x) => `${say(p, x.value)} từ ${when(x.effective_at)}`).join(", ");

/** Số của một chỗ (mức chung hay một đơn vị) sẽ dùng vào lúc `at`; trống là ngay bây giờ. */
function inForce(place: BusinessNumber | UnitNumber, at: string | null): Value {
  const due = at ? place.planned.filter((x) => new Date(x.effective_at) <= new Date(at)) : [];
  return due.length ? due[due.length - 1].value : place.value;
}

const REJECTED = "Số tự đặt không hợp với bản đang chạy nên đang không dùng";

type Send = (call: () => Promise<ConfigOut>) => Promise<boolean>;

export function Numbers({ business: b, me }: { business: BusinessOut; me: Me }) {
  const title = useId();
  const { got, setGot, error, setError, reload } = useAsked(b, api.config);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const send: Send = async (call) => {
    setBusy(true);
    setError(null);
    try {
      setGot(await call());
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) void reload(); // người khác vừa đổi: cho thấy số mới
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const state = got?.state;
  const past = state?.versions.filter((v) => v.status !== "waiting") ?? [];
  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Con số của doanh nghiệp</h2>
      {!got && !error && <p className="muted">Đang hỏi bản chạy…</p>}
      {got && !got.available && <p className="muted">{got.reason}</p>}
      {state && (
        <>
          <p className="muted">Đổi ở đây có tác dụng ngay trên bản chạy, không phải phát hành lại.</p>
          {state.versions.filter((v) => v.status === "waiting").map((v) => (
            <Waiting key={v.no} version={v} state={state} me={me} busy={busy}
              decide={(approve, note) => send(() => api.decide(b.slug, v.no, approve, note))} />
          ))}
          {state.params.length === 0 && <p className="muted">Bản đang chạy không có con số nào để đổi.</p>}
          {state.params.length > 0 && !editing && (
            <>
              <Table params={state.params} />
              <div><button onClick={() => setEditing(true)}>Đổi con số</button></div>
            </>
          )}
          {editing && (
            <Editor state={state} others={got.others} busy={busy} onCancel={() => setEditing(false)}
              onSend={async (changes, reason, effective_at) => {
                if (await send(() => api.propose(b.slug, { changes, reason, base: state.base, effective_at }))) setEditing(false);
              }} />
          )}
          <Holidays key={state.base} state={state} busy={busy}
            save={(days, reason) => send(() => api.setHolidays(b.slug, { days, reason, base: state.base }))} />
          {past.length > 0 && (
            <details>
              <summary>Các lần đổi ({past.length})</summary>
              <ul className="plain">{past.map((v) => <Past key={v.no} version={v} state={state} />)}</ul>
            </details>
          )}
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </section>
  );
}

function Table({ params }: { params: BusinessNumber[] }) {
  return (
    <table>
      <thead><tr><th>Con số</th><th>Đang dùng</th></tr></thead>
      <tbody>
        {params.map((p) => (
          <tr key={p.param}>
            <td>{p.label}{p.description && <><br /><span className="muted small">{p.description}</span></>}</td>
            <td>
              <strong>{say(p, p.value)}</strong>
              {p.version !== null && <span className="muted small"> mặc định {say(p, p.default)}</span>}
              {p.fallen_back && <><br /><span className="bad small">{REJECTED}</span></>}
              {p.planned.length > 0 && <><br /><span className="small">{later(p, p.planned)}</span></>}
              {p.units.filter((u) => u.held).map((u) => (
                <span key={u.org_unit_id}><br />
                  <span className="small">{u.name}: {[say(p, u.value), later(p, u.planned)].filter(Boolean).join(", ")}</span>
                  {u.fallen_back && <><br /><span className="bad small">{REJECTED}</span></>}
                </span>
              ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Waiting({ version: v, state, me, busy, decide }: {
  version: NumberVersion; state: NumbersState; me: Me; busy: boolean; decide: (approve: boolean, note: string) => void;
}) {
  const mine = v.proposed_by === me.email;
  const [refusing, setRefusing] = useState(false);
  const [note, setNote] = useState("");
  const refuse = mine ? "Rút lại" : "Từ chối";
  return (
    <div className="panel stack tight" role="group" aria-label={`Lần đổi số ${v.no}`}>
      <h3>Đang chờ xác nhận</h3>
      <ul className="bullets">{v.changes.map((c) => <li key={c.param + c.org_unit_id}>{changeText(c, state)}</li>)}</ul>
      <p className="muted small">{v.proposed_by}, {when(v.proposed_at)}. Lý do: {v.reason}{v.effective_at && `. Áp dụng từ ${when(v.effective_at)}`}</p>
      {mine && <p>Bạn đề nghị nên phải nhờ người khác bấm xác nhận.</p>}
      {refusing ? (
        <form className="row" onSubmit={(e) => { e.preventDefault(); decide(false, note); }}>
          <input className="grow" aria-label="Lý do" placeholder="Lý do" required maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          <button type="button" onClick={() => setRefusing(false)}>Thôi</button>
          <button type="submit" className="primary" disabled={busy}>{refuse}</button>
        </form>
      ) : (
        <div className="row">
          {!mine && <button className="primary" disabled={busy} onClick={() => decide(true, "")}>Xác nhận</button>}
          <button disabled={busy} onClick={() => setRefusing(true)}>{refuse}</button>
        </div>
      )}
    </div>
  );
}

function Past({ version: v, state }: { version: NumberVersion; state: NumbersState }) {
  const ahead = v.status === "applied" && v.effective_at !== null && new Date(v.effective_at) > new Date();
  return (
    <li>
      <strong>Số {v.no}</strong>, {when(v.proposed_at)}, {v.proposed_by}:{" "}
      {v.kind === "holidays" ? "đổi danh sách ngày nghỉ" : v.changes.map((c) => changeText(c, state)).join("; ")}
      <br />
      <span className="muted small">
        {ahead ? `Sẽ áp dụng từ ${when(v.effective_at!)}` : STATUS[v.status]}
        {v.decided_by && `, ${v.decided_by} ${v.status === "applied" ? "xác nhận" : "quyết định"}`}. Lý do: {v.reason}
        {v.decision_note && `. ${v.decision_note}`}
      </span>
    </li>
  );
}

function Editor({ state, others, busy, onSend, onCancel }: {
  state: NumbersState; others: boolean; busy: boolean; onCancel: () => void;
  onSend: (changes: NumberChange[], reason: string, effectiveAt: string | null) => void;
}) {
  const [unit, setUnit] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [reset, setReset] = useState<Record<string, boolean>>({});
  const [reason, setReason] = useState("");
  const [from, setFrom] = useState("");
  const shown = state.params.filter((p) => !unit || p.per_org_unit);

  const [seen] = useState(state.params); // lúc mở, để chỉ ra số nào người khác vừa đổi
  const effectiveAt = from ? `${from}:00+07:00` : null;

  const place = (p: BusinessNumber) => p.units.find((u) => u.org_unit_id === unit) ?? p;
  const isOwn = (p: BusinessNumber) => (unit ? p.units.some((u) => u.org_unit_id === unit && u.held) : p.held);
  const current = (p: BusinessNumber) => inForce(place(p), effectiveAt);
  const before = (p: BusinessNumber) => { const old = seen.find((x) => x.param === p.param); return old ? inForce(place(old), effectiveAt) : current(p); };
  const parse = (p: BusinessNumber, text: string): Value =>
    choices(p)?.find((o) => String(o) === text) ?? (NUMERIC.includes(p.type) ? Number(text) : text);

  const changes = shown.flatMap((p): NumberChange[] => {
    const to = { param: p.param, org_unit_id: unit || null };
    if (reset[p.param]) return [{ ...to, value: null }];
    const text = values[p.param];
    if (text === undefined || text === "") return [];
    const value = parse(p, text);
    return value === current(p) ? [] : [{ ...to, value }];
  });
  const twoPeople = shown.some((p) => p.second_approval && changes.some((c) => c.param === p.param));

  function submit(e: FormEvent) {
    e.preventDefault();
    onSend(changes, reason, effectiveAt);
  }

  return (
    <Panel title="Đổi con số" onCancel={onCancel}>
      <form className="stack" onSubmit={submit}>
        {state.params.some((p) => p.per_org_unit) && (
          <label className="field"><span>Áp dụng cho</span>
            <select value={unit} onChange={(e) => { setUnit(e.target.value); setValues({}); setReset({}); }}>
              <option value="">Cả doanh nghiệp</option>
              {Object.entries(state.org_units).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
        )}
        {shown.map((p) => (
          <div key={p.param} className="field">
            <label className="field">
              <span>{p.label}{p.unit && ` (${p.unit})`}</span>
              <Input p={p} disabled={!!reset[p.param]} value={values[p.param] ?? String(current(p))}
                onChange={(text) => setValues({ ...values, [p.param]: text })} />
            </label>
            <span className="muted small">
              {p.type === "money" && values[p.param] && !reset[p.param] && <strong>{say(p, Number(values[p.param]))}. </strong>}
              {before(p) !== current(p) && <strong className="bad">Vừa có người đổi từ {say(p, before(p))} thành {say(p, current(p))}. </strong>}
              {[limits(p), `${from ? "lúc đó" : "đang"} dùng ${say(p, current(p))}`, `mặc định ${say(p, p.default)}`, p.second_approval && "cần hai người"].filter(Boolean).join(", ")}
            </span>
            {isOwn(p) && (
              <label className="check small">
                <input type="checkbox" checked={!!reset[p.param]} onChange={(e) => setReset({ ...reset, [p.param]: e.target.checked })} />
                {unit ? "Thôi đặt riêng, dùng mức cấp trên" : "Thôi tự đặt, dùng mặc định của bản phát hành"}
              </label>
            )}
          </div>
        ))}
        <label className="field"><span>Lý do</span>
          <input required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        <label className="field"><span>Áp dụng từ (giờ Việt Nam), bỏ trống là ngay</span>
          <input type="datetime-local" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        {twoPeople && (
          <p>{others ? "Có con số cần hai người. Sau khi gửi, một người khác phải bấm xác nhận thì mới áp dụng."
            : "Có con số cần hai người mà doanh nghiệp chưa có ai khác xác nhận được. Hãy thêm một người ở phần Người tham gia; nếu bản thiết kế cho phép làm một mình thì số mới chờ 24 giờ mới áp dụng."}</p>
        )}
        {changes.length === 0 && Object.values(values).some(Boolean) && (
          <p className="muted">Chưa có số nào khác với số {from ? "sẽ dùng lúc đó" : "đang dùng"}.</p>
        )}
        <div className="row">
          <button type="button" onClick={onCancel}>Thôi</button>
          <button type="submit" className="primary" disabled={busy || changes.length === 0}>Gửi</button>
        </div>
      </form>
    </Panel>
  );
}

function Input({ p, value, disabled, onChange }: { p: BusinessNumber; value: string; disabled: boolean; onChange: (text: string) => void }) {
  const options = choices(p);
  if (options) {
    return (
      <select value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => <option key={String(o)} value={String(o)}>{say(p, o)}</option>)}
      </select>
    );
  }
  const type = NUMERIC.includes(p.type) ? "number" : p.type === "time" ? "time" : "text";
  return (
    <input type={type} required disabled={disabled} value={value} min={p.min ?? undefined} max={p.max ?? undefined}
      step={type === "number" ? (p.type === "money" ? 1 : "any") : undefined} onChange={(e) => onChange(e.target.value)} />
  );
}

function Holidays({ state, busy, save }: { state: NumbersState; busy: boolean; save: (days: Record<string, string>, reason: string) => void }) {
  const [days, setDays] = useState(state.holidays);
  const [date, setDate] = useState("");
  const [name, setName] = useState("");
  const [reason, setReason] = useState("");
  const changed = JSON.stringify(days) !== JSON.stringify(state.holidays);

  function add(e: FormEvent) {
    e.preventDefault();
    setDays([...days.filter(([d]) => d !== date), [date, name.trim() || "Ngày nghỉ"] as [string, string]].sort(([a], [b]) => a.localeCompare(b)));
    setDate("");
    setName("");
  }

  return (
    <details open={changed || undefined}>
      <summary>Ngày nghỉ ({state.holidays.length})</summary>
      <div className="stack">
        <p className="muted">Hạn tính theo giờ làm việc sẽ bỏ qua những ngày này.</p>
        {days.length > 0 && (
          <ul className="plain">
            {days.map(([d, n]) => (
              <li key={d} className="row"><span className="grow">{day(`${d}T12:00:00+07:00`)} {n}</span>
                <button type="button" aria-label={`Bỏ ${n}`} onClick={() => setDays(days.filter(([x]) => x !== d))}>Bỏ</button></li>
            ))}
          </ul>
        )}
        <form className="row" onSubmit={add}>
          <input type="date" aria-label="Ngày" required value={date} onChange={(e) => setDate(e.target.value)} />
          <input className="grow" aria-label="Tên ngày nghỉ" placeholder="Tên, ví dụ Tết" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          <button type="submit">Thêm ngày</button>
        </form>
        {changed && (
          <form className="row" onSubmit={(e) => { e.preventDefault(); save(Object.fromEntries(days), reason); }}>
            <input className="grow" aria-label="Lý do đổi ngày nghỉ" placeholder="Lý do" required maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
            <button type="button" onClick={() => setDays(state.holidays)}>Thôi</button>
            <button type="submit" className="primary" disabled={busy}>Lưu ngày nghỉ</button>
          </form>
        )}
      </div>
    </details>
  );
}
