import type { ReadTool } from "../../api";
import type { Column, Format, Show } from "../../../../workspace/src/api";
import { Checks, Pick } from "./Form";

export const KINDS: [string, string][] = [["table", "Bảng"], ["metric", "Một con số"], ["chart", "Biểu đồ"], ["calendar", "Lịch"], ["board", "Bảng cột theo trạng thái"], ["gantt", "Lịch theo hàng"]];
const NUMBERS = ["money", "number", "percent"], FORMATS: [Format, string][] = [["text", "Chữ"], ["number", "Số"], ["money", "Tiền"], ["percent", "Phần trăm"], ["date", "Ngày"], ["datetime", "Ngày giờ"], ["status", "Trạng thái"], ["person", "Tên người"]];
const isId = (key: string) => key === "id" || key.endsWith("_id");
const only = (t: ReadTool, ...formats: string[]) => Object.keys(t.fields).filter((k) => formats.includes(t.fields[k].format));
const column = (t: ReadTool, key: string, order: number): Column => ({ label: t.fields[key].label, ...(t.fields[key].format === "text" ? {} : { format: t.fields[key].format as Format }), order });
const columns = (t: ReadTool, keys: string[]) => Object.fromEntries(keys.map((k, i) => [k, column(t, k, i)]));

/** Cách vẽ hợp lý đầu tiên, hoặc null khi dữ liệu này không vẽ được thành loại khối ấy. */
export function start(kind: string, t: ReadTool): Show | null {
  const all = Object.keys(t.fields), plain = all.filter((k) => !isId(k)), numbers = only(t, ...NUMBERS), times = only(t, "datetime"), dates = only(t, "date"), status = only(t, "status")[0];
  const names = plain.filter((k) => ["text", "person"].includes(t.fields[k].format)), title = names[0];
  if (kind === "table") return { columns: columns(t, plain.length ? plain : all) };
  if (kind === "metric") return numbers.length ? { value: numbers[0], format: t.fields[numbers[0]].format as Format } : null;
  if (kind === "chart") {
    const x = [...dates, ...names][0];
    return numbers.length && x ? { shape: "column", x, series: columns(t, numbers.slice(0, 1)), format: t.fields[numbers[0]].format as Format } : null;
  }
  if (kind === "calendar") return times.length && title ? { title, start: times[0], ...(times[1] ? { end: times[1] } : {}), ...(status ? { status } : {}) } : null;
  if (kind === "board") return status && title ? { column: status, title, fields: columns(t, plain.filter((k) => k !== status && k !== title).slice(0, 3)) } : null;
  if (kind === "gantt") return times.length > 1 && names.length > 1 ? { row: names[1], title: names[0], start: times[0], end: times[1], ...(status ? { status } : {}), ...(dates[0] ? { due: dates[0] } : {}) } : null;
  return null;
}

/** Chọn trường nào vào chỗ nào. Những phần không có ô ở đây thì giữ nguyên. */
export function ShowFields({ kind, tool, show, onChange }: { kind: string; tool: ReadTool; show: Show; onChange: (s: Show) => void }) {
  const opt = (keys: string[]): [string, string][] => keys.map((k) => [k, tool.fields[k]?.label ?? k]);
  const all = Object.keys(tool.fields), numbers = only(tool, ...NUMBERS), times = only(tool, "date", "datetime");
  const set = (key: keyof Show, value: unknown) => { const { [key]: _, ...rest } = show; onChange(value === "" ? rest : { ...show, [key]: value }); };
  const one = (label: string, key: "value" | "target" | "compare_to" | "limit_line" | "x" | "title" | "start" | "end" | "status" | "column" | "row" | "due", keys: string[], empty?: string) => {
    const now = show[key] ?? "";
    return <Pick key={key} label={label} value={now} options={[...(empty ? [["", empty] as [string, string]] : []), ...opt(now && !keys.includes(now) ? [now, ...keys] : keys)]} onChange={(x) => set(key, x)} />;
  };
  const many = (key: "columns" | "series" | "fields") => (picked: string[]) => {
    const old = show[key] ?? {}, last = Math.max(-1, ...Object.values(old).map((c) => c.order ?? 0));
    let next = last;
    set(key, Object.fromEntries(picked.map((k) => [k, old[k] ?? column(tool, k, ++next)])));
  };
  const status = only(tool, "status");
  if (kind === "table") {
    const cols = show.columns ?? {}, put = (k: string, c: Partial<Column>) => set("columns", { ...cols, [k]: { ...cols[k], ...c } });
    return (
      <>
        <Checks legend="Các cột" value={Object.keys(cols)} options={opt([...new Set([...all, ...Object.keys(cols)])])} onChange={(p) => { if (p.length) many("columns")(p); }} />
        {Object.entries(cols).sort((a, b) => a[1].order - b[1].order).map(([k, c]) => (
          <div key={k} className="row field-row">
            <input aria-label={`Tên cột ${tool.fields[k]?.label ?? k}`} value={c.label} required maxLength={80} onChange={(e) => put(k, { label: e.target.value })} />
            <select aria-label={`Kiểu của cột ${c.label}`} value={c.format ?? "text"} onChange={(e) => put(k, { format: e.target.value as Format })}>{FORMATS.map(([f, l]) => <option key={f} value={f}>{l}</option>)}</select>
            {NUMBERS.includes(c.format ?? "") && <label className="check"><input type="checkbox" checked={!!c.total} onChange={(e) => put(k, { total: e.target.checked })} />Cộng tổng</label>}
          </div>
        ))}
        <label className="check"><input type="checkbox" checked={!!show.search_first} onChange={(e) => set("search_first", e.target.checked || "")} />Gõ tìm rồi mới hiện</label>
      </>
    );
  }
  if (kind === "metric") return <>{one("Con số", "value", numbers)}{one("Chỉ tiêu", "target", numbers, "Không có")}{one("So với", "compare_to", numbers, "Không so")}</>;
  if (kind === "chart") return (
    <>
      <Pick label="Kiểu biểu đồ" value={show.shape ?? "column"} options={[["column", "Cột đứng"], ["stacked_column", "Cột chồng"], ["bar", "Thanh ngang"], ["line", "Đường"]]} onChange={(x) => set("shape", x)} />
      {one("Trục ngang", "x", all.filter((k) => !numbers.includes(k)))}
      <Checks legend="Các dãy số" value={Object.keys(show.series ?? {})} options={opt(numbers)} onChange={(p) => { if (p.length && p.length <= 5) many("series")(p); }} />
      {one("Đường mức", "limit_line", numbers, "Không có")}
    </>
  );
  if (kind === "calendar") return <>{one("Chữ trên lịch", "title", all)}{one("Bắt đầu", "start", times)}{one("Kết thúc", "end", times, "Không có")}{one("Trạng thái", "status", status, "Không có")}</>;
  if (kind === "board") return <>{one("Chia cột theo", "column", all)}{one("Tên thẻ", "title", all)}<Checks legend="Ghi thêm trên thẻ" value={Object.keys(show.fields ?? {})} options={opt(all)} onChange={many("fields")} /></>;
  return <>{one("Mỗi hàng là", "row", all)}{one("Chữ trên thanh", "title", all)}{one("Bắt đầu", "start", times)}{one("Kết thúc", "end", times)}{one("Trạng thái", "status", status, "Không có")}{one("Hạn", "due", times, "Không có")}</>;
}
