import { useEffect, useState } from "react";
import { api, type Choice, type Comparison, type Template, type TemplatePart, type TemplateStep } from "../../api";
import { changeText, Details } from "../Changes";
import type { Draft } from "./useDraft";

const id = (p: { section: string; key: string }) => `${p.section}/${p.key}`;
const GROUPS: [TemplatePart["state"], string, string][] = [
  ["changed", "Đã sửa khác mẫu", "Lấy lại theo mẫu"], ["removed", "Mẫu có, doanh nghiệp đã bỏ", "Thêm lại từ mẫu"], ["added", "Doanh nghiệp tự thêm", ""]];

/** Doanh nghiệp khác mẫu ngành ở đâu, và lên bản mẫu mới. */
export function TemplatePage({ slug, draft }: { slug: string; draft: Draft }) {
  const [data, setData] = useState<Comparison | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => { api.comparison(slug).then(setData).catch((e: Error) => setError(e.message)); }, [slug, draft.doc]);

  async function run(work: () => Promise<Comparison>) {
    setBusy(true);
    setError(null);
    try {
      setData(await work());
      setLeaving(false);
      draft.reload();
    } catch (e) {
      setError((e as Error).message);
      api.comparison(slug).then(setData, () => {});
    } finally {
      setBusy(false);
    }
  }

  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p className="muted">Đang so với mẫu…</p>;
  const { following, revision, update } = data, same = data.parts.filter((p) => p.state === "same");
  return (
    <section className="stack">
      {error && <p className="error" role="alert">{error}</p>}
      {!following ? <PickTemplate busy={busy} onPick={(key, replace) => void run(() => api.follow(slug, { revision, key, replace }))} /> : (
        <>
          <div className="row">
            <p className="grow">Đang theo mẫu <b>{following.name}</b>, bản {following.version}. {same.length} phần giống mẫu, {data.parts.length - same.length} phần khác.</p>
            {!leaving && <button className="link" onClick={() => setLeaving(true)}>Thôi theo mẫu</button>}
          </div>
          {leaving && (
            <div className="note stack">
              <p>Nội dung bản nháp giữ nguyên. Từ đó không so với mẫu, không nhận bản mẫu mới, và các phần mẫu khóa sửa được.</p>
              <div className="row"><button onClick={() => setLeaving(false)}>Để nguyên</button><button className="primary" disabled={busy} onClick={() => void run(() => api.follow(slug, { revision, key: null }))}>Thôi theo mẫu</button></div>
            </div>
          )}
          {update && <Upgrade key={`${update.version}-${revision}`} update={update} busy={busy}
            onGo={(choices) => void run(() => api.upgradeTemplate(slug, { revision, version: update.version, choices }))} />}
          {data.todo.length > 0 && <details className="hint"><summary>Việc mẫu không khai hộ được</summary><ul className="bullets">{data.todo.map((t) => <li key={t}>{t}</li>)}</ul></details>}
          {GROUPS.map(([state, title, back]) => {
            const parts = data.parts.filter((p) => p.state === state);
            return parts.length > 0 && (
              <div key={state} className="stack tight" role="group" aria-label={title}>
                <h3>{title} ({parts.length})</h3>
                <ul className="bullets">{parts.map((p) => (
                  <li key={id(p)}>{p.change ? changeText(p.change) : p.name}
                    {back && <> <button className="link" disabled={busy} aria-label={`${back}: ${p.name}`} onClick={() => void run(() => api.resetParts(slug, revision, [{ section: p.section, key: p.key }]))}>{back}</button></>}
                    {state === "changed" && p.change && <Details change={p.change} />}</li>
                ))}</ul>
              </div>
            );
          })}
          {same.length > 0 && <details><summary>Giống mẫu ({same.length})</summary>
            <ul className="bullets small-list">{same.map((p) => <li key={id(p)}>{p.name}{p.locked && " (mẫu khóa, không sửa được)"}</li>)}</ul></details>}
        </>
      )}
    </section>
  );
}

function PickTemplate({ busy, onPick }: { busy: boolean; onPick: (key: string, replace: boolean) => void }) {
  const [all, setAll] = useState<Template[] | null>(null);
  const [key, setKey] = useState("");
  const [sure, setSure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.templates().then(setAll).catch((e: Error) => setError(e.message)); }, []);
  const picked = all?.find((t) => t.key === key);
  return (
    <>
      <p>Doanh nghiệp này chưa theo mẫu ngành nào. Theo một mẫu thì thấy được mình khác mẫu ở đâu, và nhận được bản mẫu mới.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <label className="field"><span>Mẫu ngành</span>
        <select value={key} onChange={(e) => { setKey(e.target.value); setSure(false); }}>
          <option value="">Chọn mẫu</option>
          {all?.map((t) => <option key={t.key} value={t.key}>{t.name}</option>)}
        </select>
      </label>
      {picked && <><p>{picked.description}</p><p className="muted small">{picked.origin}.</p></>}
      {picked && !sure && (
        <div className="row">
          <button className="primary" disabled={busy} onClick={() => onPick(key, false)}>Gắn vào để so</button>
          <button disabled={busy} onClick={() => setSure(true)}>Thay bản nháp bằng mẫu</button>
        </div>
      )}
      {picked && sure && (
        <div className="note stack">
          <p>Mọi thứ đã khai trong bản nháp sẽ mất, trừ tên doanh nghiệp. Cần giữ thì tải file bản nháp xuống trước. Bản đang chạy không đổi.</p>
          <div className="row"><button onClick={() => setSure(false)}>Để nguyên</button><button className="primary" disabled={busy} onClick={() => onPick(key, true)}>Thay bằng mẫu</button></div>
        </div>
      )}
    </>
  );
}

function Upgrade({ update, busy, onGo }: { update: NonNullable<Comparison["update"]>; busy: boolean; onGo: (choices: { section: string; key: string; choice: Choice }[]) => void }) {
  const [chosen, setChosen] = useState<Record<string, Choice>>({});
  const of = (kind: TemplateStep["kind"]) => update.steps.filter((s) => s.kind === kind);
  const asks = of("ask"), left = asks.filter((s) => !chosen[id(s)]).length;
  const plain = (kind: TemplateStep["kind"], title: string) => of(kind).length > 0 && (
    <details><summary>{title} ({of(kind).length})</summary>
      <ul className="bullets">{of(kind).map((s) => <li key={id(s)}>{s.theirs ? <>{changeText(s.theirs)}<Details change={s.theirs} /></> : s.name}
        {kind === "lock" && s.mine && <div className="muted small">Phần doanh nghiệp đã sửa sẽ mất: {changeText(s.mine)}<Details change={s.mine} /></div>}</li>)}</ul></details>
  );
  return (
    <section className="panel stack" aria-label={`Mẫu có bản ${update.version}`}>
      <h2>Mẫu có bản {update.version}</h2>
      <ul className="bullets">{update.notes.map((n) => <li key={n}>{n}</li>)}</ul>
      {asks.map((s) => {
        const options: [Choice, string][] = [["mine", s.mine?.kind === "removed" ? "Vẫn bỏ" : "Giữ của doanh nghiệp"], ["theirs", s.theirs?.kind === "removed" ? "Bỏ theo mẫu" : "Lấy theo mẫu"], ...(s.both ? [["both", "Gộp cả hai"] as [Choice, string]] : [])];
        return (
          <fieldset key={id(s)} className="stack tight">
            <legend>{s.name}: hai bên cùng đổi</legend>
            {s.mine && <div>Doanh nghiệp: {changeText(s.mine)}<Details change={s.mine} /></div>}
            {s.theirs && <div>Mẫu: {changeText(s.theirs)}<Details change={s.theirs} /></div>}
            <div className="row">{options.map(([k, l]) => <label key={k} className="check"><input type="radio" name={id(s)} checked={chosen[id(s)] === k} onChange={() => setChosen({ ...chosen, [id(s)]: k })} />{l}</label>)}</div>
          </fieldset>
        );
      })}
      {plain("take", "Theo mẫu, vì doanh nghiệp chưa sửa")}
      {plain("lock", "Theo mẫu, vì mẫu khóa phần này")}
      {update.steps.length === 0 && <p className="muted">Bản nháp đã có sẵn các thay đổi này.</p>}
      <div className="row">
        <button className="primary" disabled={busy || left > 0} onClick={() => onGo(asks.map((s) => ({ section: s.section, key: s.key, choice: chosen[id(s)] })))}>Lên bản {update.version}</button>
        <span className="muted">{left > 0 ? `Còn ${left} chỗ phải chọn.` : "Chỉ đổi bản nháp. Phát hành thì bản đang chạy mới đổi."}</span>
      </div>
    </section>
  );
}
