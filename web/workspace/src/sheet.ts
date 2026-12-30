import type { Column, Row } from "./api";
import { day, isNumber, status, today, when } from "./format";

/** Một ô của bảng tải về. Số để nguyên là số. Chữ bắt đầu bằng = + - @ thì bảng tính sẽ hiểu là công thức, nên chặn lại. */
function cell(v: unknown, c: Column): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "number") return isNumber(c.format) ? new Intl.NumberFormat("vi-VN", { useGrouping: false, maximumFractionDigits: 6 }).format(v) : String(v);
  const text = c.format === "date" ? day(String(v)) : c.format === "datetime" ? when(String(v)) : c.format === "status" ? status(String(v)) : String(v);
  return (/^[=+\-@\t\r]/.test(text) ? `'${text}` : text).replace(/[\t\r\n]+/g, " ");
}

export function sheet(columns: Record<string, Column>, rows: Row[]): string {
  const cols = Object.entries(columns).sort((a, b) => a[1].order - b[1].order);
  return [cols.map(([, c]) => c.label).join("\t"), ...rows.map((r) => cols.map(([k, c]) => cell(r[k], c)).join("\t"))].join("\r\n");
}

/** Chữ UTF-16 ngăn bằng tab: Excel mở thẳng ra đúng cột, đúng tiếng Việt. */
export function download(name: string, columns: Record<string, Column>, rows: Row[]) {
  const text = `\ufeff${sheet(columns, rows)}`;
  const url = URL.createObjectURL(new Blob([Uint16Array.from(text, (c) => c.charCodeAt(0))], { type: "text/csv;charset=utf-16le" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `${name} ${today()}.csv` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
