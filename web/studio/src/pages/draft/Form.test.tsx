import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test, vi } from "vitest";
import { Form } from "./Form";

test.each([null, "Mạng đứt"])("mở mục khác khi mục cũ còn đang lưu thì khung mới không bị đóng; lưu hỏng (%s) vẫn báo", async (result) => {
  const alert = vi.spyOn(window, "alert").mockImplementation(() => {});
  let done: (x: string | null) => void = () => {};
  const saving = new Promise<string | null>((r) => { done = r; });
  function Page() {
    const [open, setOpen] = useState<string | null>("Một");
    return <>{["Một", "Hai"].map((x) => (open === x ? <Form key={x} title={x} onSave={() => saving} onClose={() => setOpen(null)}>{null}</Form> : <button key={x} onClick={() => setOpen(x)}>Mở {x}</button>))}</>;
  }
  render(<Page />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  await user.click(screen.getByRole("button", { name: "Mở Hai" }));
  await act(async () => { done(result); });
  expect(screen.getByRole("form", { name: "Hai" })).toBeInTheDocument();
  expect(alert.mock.calls).toEqual(result ? [["Chưa lưu được “Một”. Mạng đứt"]] : []);
  alert.mockRestore();
});
