import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type Assistant as Status, type Turn } from "../../api";
import { Art } from "../../Art";
import { changeText, Details } from "../Changes";
import { readable } from "./steps";
import type { Draft } from "./useDraft";

/** Trợ lý chỉ đưa đề xuất. Bấm Nhận mới vào bản nháp, và phát hành vẫn là nút ở trang doanh nghiệp. */
export function Assistant({ slug, draft, onClose }: { slug: string; draft: Draft; onClose: () => void }) {
  const [turns, setTurns] = useState<Turn[] | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const running = turns?.at(-1)?.status === "running";
  const load = useCallback(() => api.turns(slug).then(setTurns, (e: Error) => setError(e.message)), [slug]);
  useEffect(() => { void load(); }, [load, draft.doc]); // bản nháp đổi thì đề xuất cũ không nhận được nữa
  useEffect(() => { api.assistant().then(setStatus, () => {}); }, [running]);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => void load(), 1500);
    return () => clearInterval(t);
  }, [running, load]);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [turns?.length, running]);

  /** Trả về true khi xong. */
  const act = async (call: () => Promise<unknown>) => {
    setBusy(true); setError(null); setSaved(false);
    try { await call(); return true; } catch (e) { setError((e as Error).message); return false; } finally { await load(); setBusy(false); }
  };
  const ask = (question: string) => act(() => api.ask(slug, question));
  const send = async (e: FormEvent) => { e.preventDefault(); if (text.trim() && await ask(text)) setText(""); };
  const accept = async (t: Turn) => { if (await act(() => api.accept(slug, t.id))) { setSaved(true); draft.reload(); } };

  return (
    <aside className="helper" aria-label="Trợ lý thiết kế">
      <header className="row"><Art scene="robot" /><h2 className="grow">Trợ lý</h2><button onClick={onClose}>Đóng</button></header>
      <div className="talk">
        {turns?.length === 0 && <p className="muted">Viết điều cần đổi bằng lời, hoặc dán một đoạn quy chế. Trợ lý đưa ra chỗ sửa, bạn xem rồi nhận hoặc bỏ.</p>}
        {turns?.map((t) => (
          <article key={t.id} className="stack tight">
            <p className="asked">{t.question}</p>
            {t.status === "running" && <p className="muted" role="status">{t.steps.at(-1) ?? "Đang suy nghĩ"}…</p>}
            {t.fake && t.said && <p className="muted small">AI giả trả lời, để tập dùng</p>}
            {t.said && <p className={t.status === "failed" ? "error" : undefined}>{t.said}</p>}
            {t.status === "failed" && !t.proposal && t === turns.at(-1) && <div><button disabled={busy} onClick={() => ask(t.question)}>Hỏi lại</button></div>}
            {t.proposal && t.status !== "running" && <Suggested turn={t} draft={draft} busy={busy || running} onAccept={() => accept(t)} onDrop={() => act(() => api.drop(slug, t.id))} onAgain={() => ask(t.question)} />}
          </article>
        ))}
        {saved && <p className="note" role="status">Đã đưa vào bản nháp. Bản đang chạy chưa đổi cho tới khi phát hành.</p>}
        <div ref={end} />
      </div>
      <form className="stack tight" onSubmit={send}>
        {(error ?? status?.down) && <p className="error" role="alert">{error ?? status?.down}</p>}
        <label className="field"><span>Bạn muốn đổi gì?</span>
          <textarea value={text} maxLength={30_000} onChange={(e) => setText(e.target.value)} placeholder="Ví dụ: nhân viên được tự duyệt chiết khấu tới 6%" /></label>
        <div className="row"><button className="primary" disabled={busy || running || !text.trim() || !!status?.down}>Gửi</button>
          <span className="muted small grow">{status && !status.key && !status.down ? "Chưa có khóa AI nên AI giả trả lời. " : ""}Đừng ghi điện thoại, số căn cước hay email.</span></div>
      </form>
    </aside>
  );
}

function Suggested({ turn: t, draft, busy, onAccept, onDrop, onAgain }: { turn: Turn; draft: Draft; busy: boolean; onAccept: () => void; onDrop: () => void; onAgain: () => void }) {
  const p = t.proposal!, wrong = p.findings.filter((f) => f.blocking), notes = p.findings.filter((f) => !f.blocking);
  return (
    <section className="panel stack tight" aria-label="Đề xuất">
      <p>{p.reason}</p>
      {(p.document || p.clause) && <p className="muted small">Theo {[p.document, p.clause && `điều ${p.clause.replace(/^điều\s+/i, "")}`].filter(Boolean).join(", ")}</p>}
      <ul className="bullets">{p.changes.map((c, i) => <li key={i}>{changeText(c)}<Details change={c} /></li>)}</ul>
      {wrong.length > 0 && <div className="error"><strong>Sinh ra {wrong.length} lỗi phải sửa</strong><ul className="bullets">{wrong.map((f, i) => <li key={i}>{readable(f.message, draft.doc)}</li>)}</ul></div>}
      {p.tests.length > 0 && <div className="error"><strong>{p.tests.length} kịch bản mẫu sẽ không đạt</strong><ul className="bullets">{p.tests.map((x, i) => <li key={i}>{x.name}: {x.wrong.join("; ")}</li>)}</ul></div>}
      {notes.length > 0 && <details><summary>{notes.length} chỗ nên xem lại</summary><ul className="bullets">{notes.map((f, i) => <li key={i}>{readable(f.message, draft.doc)}</li>)}</ul></details>}
      {t.decided ? <p className="muted">{t.decided === "accepted" ? "Đã nhận vào bản nháp" : "Đã bỏ"}</p>
        : p.stale ? <><p className="muted">Bản nháp đã đổi kể từ lúc trợ lý đọc, nên không nhận được đề xuất này nữa.</p><div><button disabled={busy} onClick={onAgain}>Hỏi lại</button></div></>
        : <div className="row"><button className="primary" disabled={busy} onClick={onAccept}>Nhận</button><button disabled={busy} onClick={onDrop}>Bỏ</button></div>}
    </section>
  );
}
