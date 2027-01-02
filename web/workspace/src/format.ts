import type { Format } from "./api";

const TIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
});

function parts(iso: string) {
  // Chỉ có ngày thì giữ nguyên ngày đó, không đổi múi giờ.
  const at = new Date(iso.length === 10 ? `${iso}T12:00:00+07:00` : iso);
  if (Number.isNaN(at.getTime())) return null;
  return Object.fromEntries(TIME.formatToParts(at).map((x) => [x.type, x.value]));
}

export const day = (iso: string) => { const p = parts(iso); return p ? `${p.day}/${p.month}/${p.year}` : iso; };
export const shortDay = (iso: string) => { const p = parts(iso); return p ? `${p.day}/${p.month}` : iso; };
export const month = (iso: string) => { const p = parts(iso); return p ? `${p.month}/${p.year}` : iso; };
export const hour = (iso: string) => { const p = parts(iso); return p ? `${p.hour}:${p.minute}` : iso; };
export const when = (iso: string) => `${hour(iso)} ${day(iso)}`;
/** Ngày Việt Nam dạng 2026-12-30, để so và để gửi đi. */
export const isoDay = (iso: string) => { const p = parts(iso); return p ? `${p.year}-${p.month}-${p.day}` : ""; };
/** Giờ Việt Nam dạng 2026-12-30T08:15 cho ô chọn giờ, và đổi ngược lại để gửi đi. */
export const localTime = (iso: string) => { const p = parts(iso); return p ? `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}` : ""; };
export const fromLocal = (text: string) => `${text.slice(0, 16)}:00+07:00`;
export const today = () => isoDay(new Date().toISOString());

export const vn = (n: number) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 }).format(n);

/** Số tiền viết gọn cho trục biểu đồ: 1,2 tỷ; 320 tr. */
export function compact(n: number): string {
  const size = Math.abs(n);
  const short = (x: number) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(x);
  if (size >= 1e9) return `${short(n / 1e9)} tỷ`;
  if (size >= 1e6) return `${short(n / 1e6)} tr`;
  if (size >= 1e4) return `${short(n / 1e3)} nghìn`;
  return short(n);
}

/** Trạng thái của một hồ sơ. */
export const RUN_STATUS: Record<string, string> = {
  starting: "Mới gửi", running: "Đang chạy", exception: "Bị kẹt", done: "Đã xong", stopped: "Đã dừng", cancelled: "Đã hủy",
};

const STATUS: Record<string, string> = {
  draft: "Nháp", sent: "Đã báo giá", confirmed: "Đã xác nhận", done: "Đã xong", cancelled: "Đã hủy",
  planned: "Sắp tới", past: "Đã qua giờ", waiting: "Đang chờ", running: "Đang làm", checking: "Đang kiểm",
};
export const status = (code: string) => STATUS[code] ?? code;

/** Một giá trị theo cách BA đã khai. Không có thì gạch ngang, không bao giờ thành số 0. */
export function show(value: unknown, format: Format = "text"): string {
  if (value === null || value === undefined || value === "") return "–";
  if (typeof value === "boolean") return value ? "Có" : "Không";
  if (typeof value === "number") {
    if (format === "money") return `${vn(Math.round(value))} ₫`;
    if (format === "percent") return `${vn(value)}%`;
    return vn(value);
  }
  const text = String(value);
  if (format === "date") return day(text);
  if (format === "datetime") return when(text);
  if (format === "status") return status(text);
  return text;
}

export const isNumber = (f?: Format) => f === "money" || f === "number" || f === "percent";

/** Cộng ngày vào một ngày dạng 2026-12-30. */
export function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}

export const daysBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);

/** Kỳ liền trước hoặc liền sau. Trọn tháng thì sang trọn tháng, còn lại thì dời đúng số ngày của kỳ. */
export function shift([a, b]: [string, string], by: 1 | -1): [string, string] {
  const whole = a.endsWith("-01") && addDays(b, 1).endsWith("-01");
  if (!whole) {
    const n = (daysBetween(a, b) + 1) * by;
    return [addDays(a, n), addDays(b, n)];
  }
  const index = (iso: string) => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7)) - 1;
  const first = (i: number) => `${Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, "0")}-01`;
  const start = index(a), months = index(b) - start + 1;
  return [first(start + months * by), addDays(first(start + months * by + months), -1)];
}

/** Kiểu của một ô trong bản thiết kế, đổi sang cách hiện. */
export const type = (kind: string): Format => (["money", "percent", "number", "date"].includes(kind) ? kind as Format : "text");
