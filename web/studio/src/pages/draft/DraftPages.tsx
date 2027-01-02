import { useEffect, useState } from "react";
import { api, type Catalog, type DesignCatalog, type Finding } from "../../api";
import { Art, type Hue } from "../../Art";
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

const HUE: Record<Step, Hue> = { "to-chuc": "teal", "phan-mem": "lilac", "ket-noi": "peach", "du-lieu-ai": "butter", "vai-tro": "sky", "quy-tac": "rose", "luong": "peach", "man-hinh": "sky", "mau": "butter" };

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
      <header className={`band hue-${HUE[step]}`}><Art scene={step} />
        <div className="grow"><a href={`#/b/${slug}`}>← {draft?.doc.business.name ?? slug}</a><h1>{STEPS.find(([key]) => key === step)![1]}</h1></div>
        {draft && !helping && <button className="call" onClick={() => setHelping(true)}><Art scene="robot" />Trợ lý</button>}</header>
      {draft && helping && <Assistant slug={slug} draft={draft} onClose={() => setHelping(false)} />}
      <nav className="tabs" aria-label="Các bước khai">
        {STEPS.map(([key, label]) => <a key={key} href={`#/b/${slug}/${key}`} aria-current={key === step ? "page" : undefined} ref={key === step ? (a) => a?.scrollIntoView?.({ block: "nearest", inline: "center" }) : undefined}><Art scene={key} />{label}</a>)}
      </nav>
      {(error ?? trouble) && <p className="error" role="alert">{error ?? trouble}</p>}
      {!draft && !error && <p className="muted">Đang đọc bản nháp…</p>}
      {wrong.length > 0 && (
        <details className="note"><summary>{wrong.length} lỗi phải sửa trước khi phát hành</summary>
          {list(wrong)}</details>
      )}
      {notes.length > 0 && <details className="hint"><summary>{notes.length} chỗ nên xem lại ở trang này</summary>{list(notes)}</details>}
      {/* Khóa phần khai tới khi có bản mới: khung mở giữa chừng sẽ giữ bản cũ, lưu lên bị báo nhầm là người khác vừa sửa. */}
      {draft && catalog && known && <div inert={draft.busy}>{{
        "to-chuc": <Organisation draft={draft} catalog={catalog} />,
        "phan-mem": <Software draft={draft} catalog={catalog} />,
        "ket-noi": <Connections draft={draft} catalog={catalog} known={known} />,
        "du-lieu-ai": <AiFields draft={draft} known={known} />,
        "vai-tro": <Roles draft={draft} catalog={catalog} known={known} />,
        "quy-tac": <Rules slug={slug} draft={draft} catalog={catalog} known={known} />,
        "luong": <Flows slug={slug} draft={draft} known={known} />,
        "man-hinh": <Screens slug={slug} draft={draft} catalog={catalog} known={known} />,
        "mau": <TemplatePage slug={slug} draft={draft} />,
      }[step]}</div>}
    </main>
  );
}
