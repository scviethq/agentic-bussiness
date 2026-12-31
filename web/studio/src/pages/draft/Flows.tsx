import { lazy, Suspense, useEffect, useState } from "react";
import { api, type DesignCatalog, type Flow } from "../../api";
import { Agents } from "./Agents";
import { FlowEditor, flowTests } from "./FlowEditor";
import { when } from "./Roles";
import type { Draft } from "./useDraft";

const BusinessMap = lazy(() => import("./BusinessMap"));

/** Luồng mới có sẵn một việc giao cho người, để hình không trống. */
const blank = (role: string): Flow => ({ name: "", start: { manual: {} }, first: "viec", cancel_by: ["requester"], steps: { viec: { type: "human_task", name: "Việc đầu tiên", role_id: role, at: "unit", expires_after: "1wd", on: { done: "done", expired: "stuck" } } }, ends: { done: { result: "success" }, stuck: { result: "exception" } } });

export function Flows({ slug, draft, known }: { slug: string; draft: Draft; known: DesignCatalog }) {
  const { workflows = {}, tests, roles, module_instances: modules } = draft.doc, first = Object.keys(roles)[0];
  const [open, setOpen] = useState<{ id?: string; test?: string } | null>(null);
  const [map, setMap] = useState(false);
  const [results, setResults] = useState<Record<string, string[]>>({});
  useEffect(() => {
    let on = true;
    api.tests(slug).then((r) => { if (on) setResults(r.results); }, () => {});
    return () => { on = false; };
  }, [slug, draft.doc]);
  if (open) return <FlowEditor key={open.id ?? "new"} slug={slug} draft={draft} known={known} id={open.id} test={open.test} start={open.id ? workflows[open.id] : blank(first)} onClose={() => setOpen(null)} />;
  return (
    <>
      <section className="stack section">
        <h2>Luồng nghiệp vụ</h2>
        <p className="muted">Một việc đi qua những ai, những phần mềm nào, tới đâu thì xong.</p>
        {Object.keys(workflows).length > 0 && <div><button onClick={() => setMap(!map)}>{map ? "Đóng bản đồ" : "Xem bản đồ doanh nghiệp"}</button></div>}
        {map && <Suspense fallback={<p className="muted">Đang vẽ…</p>}><BusinessMap draft={draft} onOpen={(id) => setOpen({ id })} /></Suspense>}
        {Object.entries(workflows).map(([id, w]) => (
          <article key={id} className="panel stack tight" aria-label={w.name}>
            <div className="row"><h2 className="grow">{w.name}</h2><button className="link" aria-label={`Sửa ${w.name}`} onClick={() => setOpen({ id })}>Sửa</button></div>
            <span className="muted small wide">{[`${Object.keys(w.steps).length} bước`, `chạy ${when(w.start)}`, [...new Set(Object.values(w.steps).flatMap((s) => (s.module_instance_id ? [modules[s.module_instance_id]?.code ?? s.module_instance_id] : [])))].join(", ")].filter(Boolean).join("; ")}</span>
            {flowTests(tests, id).length > 0 && (
              <ul className="plain tests">{flowTests(tests, id).map(([key, t]) => {
                const wrong = results[key];
                return (
                  <li key={key} className="row"><span className="grow"><span className={wrong?.length ? "bad" : "ok"}>{wrong === undefined ? "Chưa chạy" : wrong.length ? "Sai" : "Đạt"}</span> {t.name}{wrong?.length ? <span className="error small wide"> {wrong.join("; ")}</span> : null}</span>
                    <button className="link" aria-label={`Mở kịch bản ${t.name}`} onClick={() => setOpen({ id, test: key })}>Mở</button>
                    <button className="link" aria-label={`Bỏ kịch bản ${t.name}`} onClick={() => void draft.save([{ section: "tests", key, before: t, value: null }])}>Bỏ</button></li>
                );
              })}</ul>
            )}
          </article>
        ))}
        {first ? <div><button onClick={() => setOpen({})}>Thêm luồng</button></div> : <p className="note">Chưa có vai trò nào để giao việc. Hãy thêm ở trang Vai trò trước.</p>}
      </section>
      <Agents draft={draft} known={known} />
    </>
  );
}
