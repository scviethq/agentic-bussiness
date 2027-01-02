import { useCallback, useEffect, useRef, useState } from "react";
import { api, type AiCard, type AiStep, type AiTurn, type Choice, type Mention, type Unsure } from "../api";
import { changed } from "../bell";
import { day, when } from "../format";
import { Facts } from "./parts";

const EVERY = 1000;

/** Hỏi AI. AI chỉ đọc; việc cần ghi thì nó đưa thẻ, người dùng bấm mới chạy. */
export function Chat({ id, draft = "" }: { id: string | null; draft?: string }) { // draft: câu hỏi soạn sẵn từ một nút
  const [off, setOff] = useState<string | null>(null);
  const [past, setPast] = useState<{ id: string; at: string; title: string }[] | null>(null);
  const [turns, setTurns] = useState<AiTurn[] | null>(id ? null : []);
  const [running, setRunning] = useState(Boolean(id));
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const version = useRef<string | undefined>(undefined);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => { api.ai().then((a) => { setOff(a.off); setPast(a.conversations); }).catch((e: Error) => setError(e.message)); }, [id]);

  // Hỏi lại mỗi giây khi AI còn đang trả lời. Chưa có gì mới thì máy chủ chỉ trả một dòng.
  useEffect(() => {
    if (!id) return;
    let current = true;
    let t: ReturnType<typeof setTimeout>;
    const look = () => api.talk(id, version.current).then((got) => {
      if (!current) return;
      version.current = got.version;
      if (got.turns) setTurns(got.turns);
      setRunning(got.running);
      setError(null);
      if (got.running) t = setTimeout(look, EVERY);
    }).catch((e: Error) => { if (current) { setError(e.message); setRunning(false); } });
    void look();
    return () => { current = false; clearTimeout(t); };
  }, [id, again]);
  useEffect(() => { if (turns?.length) end.current?.scrollIntoView?.({ block: "end" }); }, [turns]);

  const asked = (conversation: string) => {
    if (conversation === id) { setRunning(true); setAgain((n) => n + 1); } else window.location.hash = `#/ai/${conversation}`;
  };
  const older = past?.filter((p) => p.id !== id) ?? [];
  return (
    <>
      <header className="page"><h1>Hỏi AI</h1>{id && <a className="button" href="#/ai">Hội thoại mới</a>}</header>
      {turns?.length === 0 && !off && <p className="muted">Hỏi về số liệu bạn được xem, ví dụ "Đại lý nào đang nợ quá hạn?". Nhờ lập một hồ sơ thì AI đưa thẻ để bạn xem lại rồi bấm xác nhận. Gõ @ để chọn đúng khách.</p>}
      <div className="talk" aria-live="polite" aria-busy={running}>
        {turns === null && !error && <p className="muted">Đang tải…</p>}
        {turns?.map((t) => <Turn key={t.id} turn={t} onChange={() => setAgain((n) => n + 1)} />)}
        <div ref={end} className="last" />
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {off ? <p className="note">{off}.</p> : <Composer key={id ?? "new"} id={id} draft={draft} busy={running && turns !== null} onAsked={asked} />}
      {older.length > 0 && (
        <details open={!id}>
          <summary>Hội thoại trước</summary>
          <ul className="plain rows">
            {older.map((p) => <Past key={p.id} item={p} onGone={() => setPast(past!.filter((x) => x.id !== p.id))} />)}
          </ul>
        </details>
      )}
    </>
  );
}

function Past({ item, onGone }: { item: { id: string; at: string; title: string }; onGone: () => void }) {
  const [sure, setSure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <li className="row">
      <a className="grow" href={`#/ai/${item.id}`}>{item.title || "Không có tiêu đề"}</a>
      <time className="muted small">{when(item.at)}</time>
      {sure ? <><button onClick={() => api.removeTalk(item.id).then(onGone).catch((e: Error) => setError(e.message))}>Xóa hẳn</button><button className="link" onClick={() => setSure(false)}>Thôi</button></>
        : <button className="link" aria-label={`Xóa hội thoại ${item.title}`} onClick={() => setSure(true)}>Xóa</button>}
      {error && <span className="error">{error}</span>}
    </li>
  );
}

function Turn({ turn, onChange }: { turn: AiTurn; onChange: () => void }) {
  return (
    <section className="turn">
      <p className="asked">{turn.question}</p>
      <div className="stack tight">
        {turn.steps.length > 0 && <Steps steps={turn.steps} />}
        {turn.status === "running" && <p className="muted" role="status">AI đang làm…</p>}
        {turn.answer && <Answer text={turn.answer} />}
        {turn.error && <p className="error" role="alert">{turn.error}</p>}
        {turn.cards.map((c) => <Card key={c.id} card={c} onChange={onChange} />)}
        {turn.answer && <p className="muted small">{turn.fake ? "AI giả trả lời, chỉ để tập. Nó khớp chữ chứ không hiểu câu hỏi." : "AI viết. Hãy xem lại số liệu trước khi dùng."}</p>}
      </div>
    </section>
  );
}

/** Nhật ký: AI đã tra những gì, lấy số từ đâu, lúc nào. */
function Steps({ steps }: { steps: AiStep[] }) {
  return (
    <details className="steps">
      <summary>AI đã làm {steps.length} bước</summary>
      <ol className="story">
        {steps.map((s, i) => (
          <li key={i}>
            <b>{s.label}</b>
            {s.asked.length > 0 && <span className="muted small">{s.asked.map((a) => `${a.label}: ${said(a.value)}`).join(" · ")}</span>}
            {s.error ? <span className="late small">{s.error}</span> : s.sources && <span className="muted small">{s.rows} dòng{s.sources.length > 0 && ` từ ${s.sources.join(", ")}`}, số liệu lúc {when(s.as_of!)}</span>}
            {s.notes?.map((n) => <span key={n} className="small">{n}</span>)}
          </li>
        ))}
      </ol>
    </details>
  );
}

function said(v: unknown): string {
  if (Array.isArray(v)) {
    if (v.length === 2 && v.every((x) => typeof x === "string" && /^\d{4}-\d\d-\d\d$/.test(x))) return `${day(v[0])} đến ${day(v[1])}`;
    return v.map((x) => (x && typeof x === "object" ? `${(x as { product_id?: string }).product_id ?? ""} × ${(x as { quantity?: number }).quantity ?? ""}` : String(x))).join(", ");
  }
  return typeof v === "boolean" ? (v ? "có" : "không") : String(v);
}

/** Chỉ hiểu chữ đậm và gạch đầu dòng. Đường dẫn và hình AI viết ra thì để nguyên là chữ, không bấm được. */
function Answer({ text }: { text: string }) {
  const out: React.ReactNode[] = [];
  let list: string[] = [];
  const close = () => { if (list.length) out.push(<ul key={out.length}>{list.map((x, i) => <li key={i}>{bold(x)}</li>)}</ul>); list = []; };
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (item) { list.push(item[1]); continue; }
    close();
    if (line.trim()) out.push(<p key={out.length}>{bold(line.replace(/^#+\s*/, ""))}</p>);
  }
  close();
  return <div className="answer stack tight">{out}</div>;
}

const bold = (text: string) => text.split(/\*\*(.+?)\*\*/).map((x, i) => (i % 2 ? <b key={i}>{x}</b> : x));

function Card({ card, onChange }: { card: AiCard; onChange: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function press(yes: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api.decideCard(card.id, yes);
      if (yes) changed();
      onChange();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="panel stack tight" role="group" aria-label={card.title}>
      <div><h2>{card.title}</h2><p className="muted small">{card.org_unit}</p></div>
      <Facts items={card.input} />
      {error && <p className="error" role="alert">{error}</p>}
      {card.status === "open" ? <div className="row"><button className="primary" disabled={busy} onClick={() => press(true)}>{busy ? "Đang gửi…" : "Xác nhận gửi"}</button><button disabled={busy} onClick={() => press(false)}>Bỏ</button></div>
        : card.run_id ? <p><a href={`#/ho-so/${card.run_id}`}>Đã gửi, xem hồ sơ</a></p>
          : <p className="muted">{{ dropped: "Đã bỏ.", old: "Thẻ đã quá một ngày, hãy nhờ AI lập lại.", confirmed: "Đang gửi…" }[card.status]}</p>}
    </div>
  );
}

const AT = /(?:^|\s)@([^@\n]{0,40})$/;

function Composer({ id, draft, busy, onAsked }: { id: string | null; draft: string; busy: boolean; onAsked: (conversation: string) => void }) {
  const [text, setText] = useState(draft);
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [found, setFound] = useState<Choice[]>([]);
  const [at, setAt] = useState(0);
  const [unsure, setUnsure] = useState<Unsure[]>([]);
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const [caret, setCaret] = useState(0);
  const typed = text.slice(0, caret).match(AT)?.[1];
  const looking = typed !== undefined && !mentions.some((m) => text.slice(0, caret).endsWith(m.text) || typed.startsWith(m.text.slice(1)));

  useEffect(() => {
    if (!looking) return setFound([]);
    let current = true;
    const t = setTimeout(() => { api.pick("customer_id", typed!).then((all) => { if (current) { setFound(all.slice(0, 8)); setAt(0); } }).catch(() => { if (current) setFound([]); }); }, 200);
    return () => { current = false; clearTimeout(t); };
  }, [looking, typed]);

  function choose(c: Choice) {
    const from = caret - typed!.length - 1, word = `@${c.name}`;
    setText(`${text.slice(0, from)}${word} ${text.slice(caret)}`);
    setMentions([...mentions.filter((m) => m.text !== word), { text: word, key: "customer_id", id: c.id }]);
    setFound([]);
    setCaret(from + word.length + 1);
    box.current?.focus();
  }

  const send = useCallback(async (choices: Record<string, string>) => {
    setSending(true);
    setError(null);
    try {
      const got = await api.askAi({ conversation_id: id, text, mentions: mentions.filter((m) => text.includes(m.text)), picked: choices });
      if ("unsure" in got) return setUnsure(got.unsure);
      setText(""); setMentions([]); setUnsure([]); setPicked({});
      onAsked(got.conversation_id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }, [id, text, mentions, onAsked]);

  function key(e: React.KeyboardEvent) {
    if (found.length) {
      if (e.key === "Escape") return setFound([]);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); return setAt((i) => Math.max(0, Math.min(found.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); }
      if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); return choose(found[at]); }
    }
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (text.trim() && !busy && !sending) void send({}); }
  }
  const change = (e: React.ChangeEvent<HTMLTextAreaElement>) => { setText(e.target.value); setCaret(e.target.selectionStart); setUnsure([]); setPicked({}); };

  return (
    <form className="composer stack tight" onSubmit={(e) => { e.preventDefault(); void send({}); }}>
      {error && <p className="error" role="alert">{error}</p>}
      {unsure.map((u) => (
        <fieldset key={u.text}>
          <legend>“{u.text}” là ai?</legend>
          {[...u.choices, { code: "", hint: "Không phải ai trong số này" }].map((c) => (
            <label key={c.code} className="check"><input type="radio" name={u.text} checked={picked[u.text] === c.code} onChange={() => setPicked({ ...picked, [u.text]: c.code })} />{c.code ? `${u.text}, ${c.hint}` : c.hint}</label>
          ))}
        </fieldset>
      ))}
      {unsure.length > 0 ? <div><button type="button" className="primary" disabled={sending || unsure.some((u) => picked[u.text] === undefined)} onClick={() => void send(picked)}>Hỏi tiếp</button></div> : (
        <div className="pick">
          <label className="hidden" htmlFor="ai-ask">Câu hỏi</label>
          <textarea id="ai-ask" ref={box} rows={2} maxLength={4000} placeholder="Hỏi AI…" value={text} onChange={change} onKeyDown={key} onSelect={(e) => setCaret(e.currentTarget.selectionStart)}
            role="combobox" aria-expanded={found.length > 0} aria-controls="ai-people" aria-autocomplete="list" />
          {found.length > 0 && (
            <ul id="ai-people" className="above" role="listbox" aria-label="Chọn khách">
              {found.map((c, i) => <li key={c.id} role="option" aria-selected={i === at} onMouseDown={(e) => { e.preventDefault(); choose(c); }}><span>{c.name}</span><span className="muted small">{c.hint}</span></li>)}
            </ul>
          )}
          <div className="row send"><span className="muted small grow">Khách đã có trong hệ thống được đổi thành mã trước khi gửi cho AI. Tên lạ thì gửi nguyên, nên đừng gõ chuyện riêng của khách vào đây.</span>
            <button className="primary" disabled={busy || sending || !text.trim()}>{busy ? "Chờ AI…" : sending ? "Đang gửi…" : "Gửi"}</button></div>
        </div>
      )}
    </form>
  );
}
