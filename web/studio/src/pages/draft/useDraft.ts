import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Doc, type Edit, type Finding } from "../../api";
import { slugify } from "../../slugify";

export type Draft = { doc: Doc; findings: Finding[]; save: (edits: Edit[]) => Promise<string | null>; reload: () => void };

/** Bản nháp đang sửa. `save` trả về câu báo lỗi, hoặc null khi đã lưu. */
export function useDraft(slug: string): { draft: Draft | null; error: string | null } {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [error, setError] = useState<string | null>(null);
  const check = useCallback(() => { api.design(slug).then((d) => setFindings(d.findings), () => {}); }, [slug]);
  const load = useCallback(() => {
    api.draft(slug).then((d) => { setDoc(d.doc); setError(null); }).catch((e: Error) => setError(e.message));
    check();
  }, [slug, check]);
  useEffect(load, [load]);

  const save = useCallback(async (edits: Edit[]) => {
    try {
      setDoc((await api.editDraft(slug, edits)).doc);
      check();
      return null;
    } catch (e) {
      if (!(e instanceof ApiError)) return (e as Error).message;
      if (e.status === 409) load(); // người khác vừa sửa: hiện bản của họ, còn ô đang gõ thì giữ
      return [e.message, ...e.problems.map((p) => p.message)].join(". ");
    }
  }, [slug, check, load]);
  return { draft: doc && { doc, findings, save, reload: load }, error };
}

/** Khóa mới từ tên, không trùng khóa đang có. */
export function newKey(prefix: string, name: string, taken: object): string {
  const base = prefix + (slugify(name).replace(/-/g, "_").slice(0, 30).replace(/^_+|_+$/g, "") || "moi");
  let key = base;
  for (let i = 2; key in taken; i++) key = `${base}_${i}`;
  return key;
}

/** Bỏ các ô để trống: schema coi chuỗi rỗng là điền sai. */
export function filled<T extends object>(value: T): T {
  return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== undefined && v !== "" && !(Array.isArray(v) && v.length === 0))) as T;
}
