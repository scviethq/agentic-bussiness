const MAX = 32;

/** Gợi ý tên miền con từ tên doanh nghiệp: bỏ dấu, chữ thường, chỉ a-z 0-9 và "-". */
export function slugify(name: string): string {
  let s = name
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  if (/^[0-9]/.test(s)) s = `b-${s}`;
  return s.slice(0, MAX).replace(/-+$/, "");
}
