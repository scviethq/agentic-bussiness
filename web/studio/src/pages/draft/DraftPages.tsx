import { useEffect, useState } from "react";
import { api, type Catalog, type DesignCatalog, type Finding } from "../../api";
import { AiFields } from "./AiFields";
import { Assistant } from "./Assistant";
import { Connections } from "./Connections";
import { Flows } from "./Flows";
import { Organisation } from "./Organisation";
import { Roles } from "./Roles";
import { Rules } from "./Rules";
import { Screens } from "./Screens";
import { Software } from "./Software";
import { pageOf, readable, STEPS, type Step } from "./steps";
import { TemplatePage } from "./TemplatePage";
import { useDraft } from "./useDraft";

/** Các trang cùng sửa một bản nháp. Lưu tới đâu có tới đó, chưa phát hành thì bản đang chạy không đổi. */
export function DraftPages({ slug, step }: { slug: string; step: Step }) {
  const { draft, error } = useDraft(slug);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [known, setKnown] = useState<DesignCatalog | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [helping, setHelping] = useState(false);
  useEffect(() => { Promise.all([api.catalog(), api.designCatalog()]).then(([a, b]) => { setCatalog(a); setKnown(b); }).catch((e: Error) => setTrouble(e.message)); }, []);
  const wrong = draft?.findings.filter((f) => f.blocking) ?? [];
  const notes = draft?.findings.filter((f) => !f.blocking && pageOf(f, draft.doc) === step) ?? [];
  const list = (all: Finding[]) => (
    <ul className="bullets">{all.map((f, i) => {
      const page = STEPS.find(([key]) => key === pageOf(f, draft!.doc));
      return <li key={i} title={f.code}>{readable(f.message, draft!.doc)}{page && page[0] !== step && <> <a href={`#/b/${slug}/${page[0]}`}>Mở trang {page[1]}</a></>}{!page && <span className="muted"> (sửa bằng file)</span>}</li>;
    })}</ul>
  );
  return (
    <main className="design">
      <div className="row"><a className="grow" href={`#/b/${slug}`}>← {draft?.doc.business.name ?? slug}</a>
        {draft && !helping && <button onClick={() => setHelping(true)}>Trợ lý</button>}</div>
      {draft && helping && <Assistant slug={slug} draft={draft} onClose={() => setHelping(false)} />}
      <nav className="tabs" aria-label="Các bước khai">
        {STEPS.map(([key, label]) => <a key={key} href={`#/b/${slug}/${key}`} aria-current={key === step ? "page" : undefined} ref={key === step ? (a) => a?.scrollIntoView?.({ block: "nearest", inline: "center" }) : undefined}>{label}</a>)}
      </nav>
      {(error ?? trouble) && <p className="error" role="alert">{error ?? trouble}</p>}
      {!draft && !error && <p className="muted">Đang đọc bản nháp…</p>}
      {wrong.length > 0 && (
        <details className="note"><summary>{wrong.length} lỗi phải sửa trước khi phát hành</summary>
          {list(wrong)}</details>
      )}
      {notes.length > 0 && <details className="hint"><summary>{notes.length} chỗ nên xem lại ở trang này</summary>{list(notes)}</details>}
      {draft && catalog && known && {
        "to-chuc": <Organisation draft={draft} catalog={catalog} />,
        "phan-mem": <Software draft={draft} catalog={catalog} />,
        "ket-noi": <Connections draft={draft} catalog={catalog} known={known} />,
        "du-lieu-ai": <AiFields draft={draft} known={known} />,
        "vai-tro": <Roles draft={draft} catalog={catalog} known={known} />,
        "quy-tac": <Rules slug={slug} draft={draft} catalog={catalog} known={known} />,
        "luong": <Flows slug={slug} draft={draft} known={known} />,
        "man-hinh": <Screens slug={slug} draft={draft} catalog={catalog} known={known} />,
        "mau": <TemplatePage slug={slug} draft={draft} />,
      }[step]}
    </main>
  );
}
