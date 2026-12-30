import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type PreviewOut, type ViewDoc } from "../../api";
import { Body } from "../../../../workspace/src/blocks/Body";
import css from "../../../../workspace/src/styles.css?inline";

// Kiểu dáng của Workspace nằm trong khung riêng nên không đụng tới Studio.
const STYLE = css.replaceAll(":root", ":host") + "\n:host { display: block; border: 1px solid var(--line); border-radius: 12px; padding: 1rem; }\n.block { max-height: 34rem; overflow-y: auto; }";

/** Màn hình đã lưu trong bản nháp, vẽ bằng số liệu mẫu và chính các khối của Workspace. */
export function Preview({ slug, id, view }: { slug: string; id: string; view: ViewDoc }) {
  const host = useRef<HTMLDivElement>(null);
  const [root, setRoot] = useState<ShadowRoot | null>(null);
  const [got, setGot] = useState<PreviewOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const saved = JSON.stringify(view);
  useEffect(() => { if (host.current) setRoot(host.current.shadowRoot ?? host.current.attachShadow({ mode: "open" })); }, []);
  useEffect(() => {
    let current = true;
    api.preview(slug, id).then((d) => { if (current) { setGot(d); setError(null); } }, (e: Error) => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [slug, id, saved]);
  const missing = [...new Set(got?.blocks.flatMap((b) => b.missing) ?? [])];
  return (
    <div className="preview">
      <p className="muted small">Xem trước “{view.label}” bằng số liệu mẫu, không phải số của doanh nghiệp.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {missing.length > 0 && <p className="note">Trên bản chạy màn hình này sẽ còn trống, vì chưa khai {missing.join(", ").toLowerCase()} lấy ở phần mềm nào. <a href={`#/b/${slug}/ket-noi`}>Mở trang Kết nối</a></p>}
      <div ref={host} data-testid="preview" />
      {root && createPortal(<><style>{STYLE}</style>{!got ? <p className="muted">Đang vẽ…</p> : (
        <div className="blocks">{got.blocks.map((b) => (
          <section key={b.key} className={`block ${b.size}`} aria-label={b.title ?? undefined}>
            {b.title && <header><h2>{b.title}</h2></header>}
            {b.reason ? <p className="muted">{b.reason}</p> : <Body spec={b} data={b} range={got.range ?? undefined} />}
          </section>
        ))}</div>
      )}</>, root)}
    </div>
  );
}
