import { useEffect, useState } from "react";
import { api, type Catalog } from "../../api";
import { Organisation } from "./Organisation";
import { Software } from "./Software";
import { useDraft } from "./useDraft";

export const STEPS = [["to-chuc", "Tổ chức"], ["phan-mem", "Phần mềm"]] as const;
export type Step = (typeof STEPS)[number][0];

/** Các trang cùng sửa một bản nháp. Lưu tới đâu có tới đó, chưa phát hành thì bản đang chạy không đổi. */
export function DraftPages({ slug, step }: { slug: string; step: Step }) {
  const { draft, error } = useDraft(slug);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  useEffect(() => { api.catalog().then(setCatalog).catch((e: Error) => setTrouble(e.message)); }, []);
  const wrong = draft?.findings.filter((f) => f.blocking) ?? [];
  return (
    <main className="design">
      <a href={`#/b/${slug}`}>← {draft?.doc.business.name ?? slug}</a>
      <nav className="tabs" aria-label="Các bước khai">
        {STEPS.map(([key, label]) => <a key={key} href={`#/b/${slug}/${key}`} aria-current={key === step ? "page" : undefined}>{label}</a>)}
      </nav>
      {(error ?? trouble) && <p className="error" role="alert">{error ?? trouble}</p>}
      {!draft && !error && <p className="muted">Đang đọc bản nháp…</p>}
      {wrong.length > 0 && (
        <details className="note"><summary>{wrong.length} lỗi phải sửa trước khi phát hành</summary>
          <ul className="bullets">{wrong.map((f, i) => <li key={i} title={f.code}>{f.message}</li>)}</ul></details>
      )}
      {draft && catalog && (step === "to-chuc" ? <Organisation draft={draft} catalog={catalog} /> : <Software draft={draft} catalog={catalog} />)}
    </main>
  );
}
