import type { Shown } from "../api";
import { RUN_STATUS, show, vn, type } from "../format";

/** Các cặp tên và giá trị: những gì người lập đã nhập, những số quy tắc đã xét. */
export function Facts({ items }: { items: Shown[] }) {
  if (!items.length) return null;
  return <dl className="facts">{items.map((x, i) => <div key={i}><dt>{x.label}</dt><dd><Value item={x} /></dd></div>)}</dl>;
}

function Value({ item }: { item: Shown }) {
  if (Array.isArray(item.value)) {
    return <ul className="plain">{(item.value as { name?: string; quantity?: number }[]).map((x, i) => <li key={i}>{typeof x === "object" && x ? `${x.name ?? "–"} × ${vn(x.quantity ?? 0)}` : String(x)}</li>)}</ul>;
  }
  return <>{show(item.value, type(item.type))}</>;
}

/** Một dòng tóm tắt cho danh sách. */
export const brief = (items: Shown[]) => items.map((x) => (Array.isArray(x.value) ? `${x.value.length} dòng ${x.label.toLowerCase()}` : `${x.type === "string" ? "" : `${x.label.toLowerCase()} `}${show(x.value, type(x.type))}`)).join(" · ");

export const Status = ({ of }: { of: string }) => <span className={`badge ${of === "exception" ? "stuck" : of}`}>{RUN_STATUS[of] ?? of}</span>;
