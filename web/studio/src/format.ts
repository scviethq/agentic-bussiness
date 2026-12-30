const TIME = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit", year: "numeric",
});

/** Giờ Việt Nam, dạng "17:00 27/12/2026". */
export function when(iso: string): string {
  const p = Object.fromEntries(TIME.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.hour}:${p.minute} ${p.day}/${p.month}/${p.year}`;
}

const CLOCK = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", second: "2-digit" });

/** Giờ Việt Nam tới từng giây, dạng "17:00:05". */
export const clock = (iso: string) => CLOCK.format(new Date(iso));

export const day = (iso: string) => when(iso).split(" ")[1];

export function fileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${Math.round((bytes / 1024 / 1024) * 10) / 10} MB`;
}

/** Máy Mac có thể gõ chữ có dấu ở dạng tách rời: đưa về cùng một dạng rồi mới so. */
export function sameName(a: string, b: string): boolean {
  return a.normalize("NFC").trim() === b.normalize("NFC").trim();
}

/** Số có dấu chấm hàng nghìn, dấu phẩy phần lẻ. */
export const vn = (n: number) => new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 6 }).format(n);

const WAITS: Record<string, string> = { m: "phút", h: "giờ", d: "ngày", wh: "giờ làm việc", wd: "ngày làm việc" };

/** "48h" thành "48 giờ". Không hiểu thì giữ nguyên. */
export function sayWait(text: string): string {
  const [, n, unit] = text.match(/^(\d+)(m|h|d|wh|wd)$/) ?? [];
  return unit ? `${n} ${WAITS[unit]}` : text;
}
