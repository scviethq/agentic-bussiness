import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api, type Ask, type Run, type RunTask } from "../api";
import { changed } from "../bell";
import { Body } from "../blocks/Body";
import { Fields, begin, finish } from "../forms/Fields";
import { when } from "../format";
import { download } from "../sheet";
import { Facts, Status } from "./parts";
import { Due } from "./Work";

const EVERY = 4000;
type Act = (work: () => Promise<unknown>) => Promise<boolean>;

/** Một hồ sơ: đang ở đâu, vì sao, và chỗ để người có phần xử lý. */
export function RunPage({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null); // việc vừa bấm không được
  const [lost, setLost] = useState<{ text: string; gone: boolean } | null>(null); // không đọc được trang
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  const load = useCallback(async () => {
    try {
      const got = await api.run(id);
      if (alive.current) { setRun(got); setLost(null); }
    } catch (e) {
      if (alive.current) setLost({ text: (e as Error).message, gone: e instanceof ApiError && e.status === 404 });
    }
  }, [id]);
  useEffect(() => { alive.current = true; void load(); return () => { alive.current = false; }; }, [load]);
  // Hồ sơ còn chạy thì trang tự cập nhật. Những gì đang gõ dở nằm ở từng khung nên không mất.
  const moving = run !== null && run.ended_at === null && !lost?.gone;
  useEffect(() => {
    if (!moving) return;
    const t = setInterval(() => { if (!document.hidden) void load(); }, EVERY);
    return () => clearInterval(t);
  }, [moving, load]);

  const act: Act = async (work) => {
    setBusy(true);
    setError(null);
    let ok = true;
    try {
      await work();
    } catch (e) {
      setError((e as Error).message); // ví dụ: đã có người xử lý. Tải lại để thấy tình trạng mới.
      ok = false;
    }
    await load();
    changed();
    if (alive.current) setBusy(false);
    return ok;
  };

  if (!run || lost?.gone) return lost ? <div className="stack tight"><p className={lost.gone ? "note" : "error"} role="alert">{lost.text}</p><div>{lost.gone ? <a href="#/viec-cua-toi">Về Việc của tôi</a> : <button onClick={load}>Thử lại</button>}</div></div> : <p className="muted">Đang tải…</p>;
  return (
    <>
      <header className="page"><h1>{run.title}</h1><Status of={run.status} /></header>
      <p className="muted">{run.requester ? `${run.requester} gửi` : "Tự chạy theo lịch"} lúc {when(run.started_at)}{run.org_unit && ` · ${run.org_unit}`}{run.ended_at && ` · kết thúc lúc ${when(run.ended_at)}`}</p>
      {lost && <p className="error" role="alert">{lost.text}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {run.cancelling ? <p className="note" role="status">Đang hủy hồ sơ này. Những gì đã ghi ở phần mềm nguồn sẽ được gỡ trước.</p>
        : run.waiting && <p className="note" role="status">{run.waiting}</p>}
      {run.reason && <p className={run.status === "exception" ? "error" : "note"}>{run.reason}</p>}
      {run.approvals.map((a) => <Approve key={a.id} ask={a} busy={busy} act={act} />)}
      {run.tasks.map((t) => (t.kind === "stuck" ? <Stuck key={t.id} run={run.id} task={t} busy={busy} act={act} /> : <Task key={t.id} task={t} busy={busy} act={act} canCancel={run.can_cancel} />))}
      {run.can_pretend && (
        <div className="sample stack tight"><p>Hồ sơ thử không có phần mềm nào báo tin về. Bấm nút này để đi tiếp như khi đã có tin báo.</p>
          <div><button disabled={busy} onClick={() => act(() => api.pretend(run.id))}>Giả lập tin báo</button></div></div>
      )}
      {run.input.length > 0 && <section className="panel stack tight" aria-label="Nội dung"><h2>Nội dung</h2><Facts items={run.input} /></section>}
      <section className="stack tight" aria-label="Diễn biến"><h2>Diễn biến</h2>
        <ol className="story">{run.lines.map((l, i) => <li key={i}><time className="muted small">{when(l.at)}</time><span>{l.text}</span></li>)}</ol>
      </section>
      {run.can_cancel && <Cancel run={run.id} busy={busy} act={act} />}
    </>
  );
}

function Approve({ ask, busy, act }: { ask: Ask; busy: boolean; act: Act }) {
  const [reason, setReason] = useState("");
  const [short, setShort] = useState<string | null>(null);
  function send(decision: string) {
    if (!reason.trim() && (decision !== "approved" || ask.must_say_why)) return setShort(decision === "approved" ? "Duyệt ngoại lệ thì phải ghi lý do" : "Hãy ghi lý do để người gửi biết cần sửa gì");
    setShort(null);
    void act(() => api.decide(ask.id, decision, reason.trim() || null));
  }
  return (
    <section className="panel stack mine" aria-label="Chờ bạn duyệt">
      <div className="row"><h2 className="grow">Chờ bạn duyệt{ask.levels > 1 && `, cấp ${ask.level} trên ${ask.levels}`}</h2><Due at={ask.due_at} /></div>
      {ask.why && <p>{ask.why}{ask.source && <span className="muted"> ({ask.source})</span>}</p>}
      <Facts items={ask.facts} />
      {ask.decided.map((d, i) => <p key={i} className="muted">{d.by} đã duyệt lúc {when(d.at)}{d.reason && `: ${d.reason}`}</p>)}
      <label className="field"><span>Lý do {ask.must_say_why ? "" : <span className="muted">(không bắt buộc khi duyệt)</span>}</span>
        <textarea rows={2} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      {short && <p className="error" role="alert">{short}</p>}
      <div className="row"><button className="primary" disabled={busy} onClick={() => send("approved")}>Duyệt</button>
        {ask.can_return && <button disabled={busy} onClick={() => send("returned")}>Trả lại để sửa</button>}
        <button disabled={busy} onClick={() => send("rejected")}>Từ chối</button></div>
    </section>
  );
}

function Task({ task, busy, act, canCancel }: { task: RunTask; busy: boolean; act: Act; canCancel: boolean }) {
  const [typed, setTyped] = useState(() => begin(task.fields, task.values));
  const [short, setShort] = useState<string | null>(null);
  return (
    <form className={`panel stack mine ${task.blocks.length ? "" : "form"}`} aria-label={task.step} onSubmit={(e) => {
      e.preventDefault();
      const done = finish(task.fields, typed);
      if ("problem" in done) return setShort(done.problem);
      setShort(null);
      void act(() => api.completeTask(task.id, done.data));
    }}>
      <div className="row"><h2 className="grow">{task.step}</h2><Due at={task.due_at} /></div>
      {task.note && <p>{task.note}</p>}
      {task.notes.map((n) => <p key={n} className="note">{n}</p>)}
      {task.blocks.length > 0 && <div className="blocks">{task.blocks.map((b) => (
        <section key={b.key} className={`block ${b.size}`} aria-label={b.title ?? undefined}>
          <header>{b.title && <h3>{b.title}</h3>}{b.show.columns && b.rows.length > 0 && <button type="button" onClick={() => download(b.title ?? task.step, b.show.columns!, b.rows)}>Tải bảng tính</button>}</header>
          <Body spec={{ ...b, ready: true }} data={b} />
        </section>
      ))}</div>}
      <Fields fields={task.fields} typed={typed} onChange={setTyped} />
      {short && <p className="error" role="alert">{short}</p>}
      {task.fields.length === 0 && canCancel && <p className="muted">Không đồng ý thì bấm “Hủy hồ sơ” ở cuối trang.</p>}
      <div><button className="primary" disabled={busy}>{task.fields.length ? "Xong việc này" : "Đồng ý, đi tiếp"}</button></div>
    </form>
  );
}

function Stuck({ run, task, busy, act }: { run: string; task: RunTask; busy: boolean; act: Act }) {
  const [action, setAction] = useState("retry");
  const [reason, setReason] = useState("");
  const [seen, setSeen] = useState(false);
  const [typed, setTyped] = useState(() => begin(task.needs));
  const [short, setShort] = useState<string | null>(null);
  const choices: [string, string][] = [["retry", "Thử lại bước này"], ...(task.can_skip ? [["skip", "Bỏ qua bước này, vì đã làm tay"] as [string, string]] : []), ["cancel", "Hủy hồ sơ"]];
  return (
    <form className="panel stack mine form" aria-label="Xử lý hồ sơ bị kẹt" onSubmit={(e) => {
      e.preventDefault();
      const done = action === "skip" ? finish(task.needs, typed) : { data: {} };
      if ("problem" in done) return setShort(done.problem);
      setShort(null);
      void act(() => api.resolveRun(run, { action, reason, data: done.data, source_checked: seen }));
    }}>
      <h2>Bị kẹt ở bước “{task.step}”</h2>
      {task.note && <p>{task.note}</p>}
      <fieldset className="roles"><legend>Xử lý thế nào</legend>
        {choices.map(([k, label]) => <label key={k} className="check"><input type="radio" name={`act-${task.id}`} checked={action === k} onChange={() => setAction(k)} />{label}</label>)}
      </fieldset>
      {action === "skip" && <Fields fields={task.needs} typed={typed} onChange={setTyped} />}
      {task.unclear && action !== "cancel" && (
        <><p className="note">Phần mềm nguồn có thể đã ghi rồi mà chưa kịp báo lại. Hãy mở phần mềm đó ra xem: chưa có chứng từ thì thử lại, có rồi thì bỏ qua bước này.</p>
          <label className="check"><input type="checkbox" checked={seen} onChange={(e) => setSeen(e.target.checked)} />Tôi đã xem ở phần mềm nguồn</label></>
      )}
      <label className="field"><span>Lý do</span><textarea rows={2} required maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      {short && <p className="error" role="alert">{short}</p>}
      <div><button className="primary" disabled={busy}>Xác nhận</button></div>
    </form>
  );
}

function Cancel({ run, busy, act }: { run: string; busy: boolean; act: Act }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) return <div><button onClick={() => setOpen(true)}>Hủy hồ sơ</button></div>;
  return (
    <form className="panel stack form" aria-label="Hủy hồ sơ" onSubmit={(e) => { e.preventDefault(); void act(() => api.cancelRun(run, reason)).then((ok) => { if (ok) setOpen(false); }); }}>
      <label className="field"><span>Vì sao hủy hồ sơ này?</span><textarea rows={2} required maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      <div className="row"><button className="primary" disabled={busy}>Hủy hồ sơ</button><button type="button" className="link" onClick={() => setOpen(false)}>Thôi, giữ lại</button></div>
    </form>
  );
}
