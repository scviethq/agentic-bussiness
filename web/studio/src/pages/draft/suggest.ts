import type { AiField, DataObject, DesignCatalog, Doc } from "../../api";

export type Suggestion = { key: string | null; system: string; object: DataObject; fields: string[] };

/** Trường có vẻ là dữ liệu cá nhân mà chưa khai, gom theo bảng. `object` là bản khai đã điền sẵn để BA xem lại. */
export function suggestions(doc: Doc, known: DesignCatalog): Suggestion[] {
  const out: Suggestion[] = [];
  for (const [sid, system] of Object.entries(doc.systems)) {
    const adapter = known.platforms.find((p) => p.key === system.connection?.platform);
    const modules = Object.entries(doc.module_instances).filter(([, m]) => m.system_id === sid);
    if (!adapter || adapter.kind === "file" || !modules.length) continue;
    const parts: Record<string, Record<string, string>> = structuredClone(adapter.personal);
    const holder: Record<string, string> = {}; // bảng → phân hệ đang lấy số liệu từ bảng đó
    const columns: Record<string, Record<string, string>> = {}; // bảng → trường chuẩn → trường nguồn
    const tables = (entity: string, own: DesignCatalog["platforms"][number]["entities"][string]["fields"] = {}, module?: string) => {
      for (const [f, at] of Object.entries({ ...adapter.entities[entity]?.fields, ...own })) {
        (columns[at.table] ??= {})[f] ??= at.field;
        if (module) holder[at.table] ??= module;
        const part = known.entities[entity]?.fields[f]?.personal;
        if (part) (parts[at.table] ??= {})[at.field] ??= part;
      }
    };
    for (const [mid, m] of modules) for (const [entity, feed] of Object.entries(m.data ?? {})) if (!feed.system_id || feed.system_id === sid) tables(entity, feed.fields, mid);
    for (const entity of Object.keys(adapter.entities)) tables(entity);
    for (const [table, fields] of Object.entries(parts)) {
      if (!holder[table]) continue; // không phân hệ nào đọc bảng này
      const same = Object.entries(doc.data_objects ?? {}).filter(([, o]) => o.table === table && doc.module_instances[o.module_instance_id]?.system_id === sid);
      const missing = Object.keys(fields).filter((f) => !same.some(([, o]) => o.fields[f]));
      if (!missing.length) continue;
      const [key, now] = same[0] ?? [null, { module_instance_id: holder[table], table, fields: {} }];
      const people = { ...now.people }, added: Record<string, AiField> = {};
      const person = (kind: "customer" | "employee", column: string | undefined) => {
        if (!column) return null;
        const found = Object.entries(people).find(([, p]) => p.kind === kind && p.key === column);
        if (found) return found[0];
        people[kind] = { kind, key: column };
        return kind;
      };
      const c = columns[table] ?? {};
      for (const f of missing) {
        const who = f === c.seller_name ? person("employee", c.seller) : c.employee_id ? person("employee", c.employee_id) : person("customer", c.customer_id);
        added[f] = who ? { ai: "token", person: who, part: fields[f] } : { ai: "hide" }; // không biết là ai thì giấu hẳn
      }
      out.push({ key, system: system.name, fields: missing, object: { ...now, ...(Object.keys(people).length ? { people } : {}), fields: { ...now.fields, ...added } } });
    }
  }
  return out;
}
