import { slugify } from "./slugify";

test("slugify Vietnamese", () => {
  // Điểm soát 1
  expect(slugify("Công ty Đức Anh")).toBe("cong-ty-duc-anh");
  expect(slugify("  Xưởng #1 -- Bình Dương ")).toBe("xuong-1-binh-duong");
  expect(slugify("3 Miền")).toBe("b-3-mien");
  expect(slugify("Công ty Cổ phần Thương mại và Dịch vụ")).toMatch(/^[a-z][a-z0-9-]{1,30}[a-z0-9]$/);
});

test("slugify cuts to 32 chars without a trailing dash", () => {
  const s = slugify("Công ty Cổ phần Thương mại và Dịch vụ");
  expect(s.length).toBeLessThanOrEqual(32);
  expect(s.endsWith("-")).toBe(false);
  expect(slugify("")).toBe("");
});
