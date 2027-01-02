import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { Art, hueOf, SCENE_KEYS } from "./Art";

test("một doanh nghiệp luôn giữ một màu, và hình chỉ để trang trí", () => {
  expect(hueOf("minh-phat-tap")).toBe(hueOf("minh-phat-tap"));
  expect(new Set(["a", "b", "c", "d", "e", "f"].map(hueOf)).size).toBeGreaterThan(1);
  for (const scene of SCENE_KEYS) expect(render(<Art scene={scene} />).container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
});
