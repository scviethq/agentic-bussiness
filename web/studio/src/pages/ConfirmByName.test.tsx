import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConfirmByName } from "./ConfirmByName";

function setup() {
  const onConfirm = vi.fn();
  const onCancel = vi.fn();
  render(<ConfirmByName name="Công ty Đức Anh" action="Gỡ" warning="Dữ liệu được giữ 30 ngày." busy={false}
    onConfirm={onConfirm} onCancel={onCancel} />);
  return { onConfirm, onCancel, user: userEvent.setup(), button: screen.getByRole("button", { name: "Gỡ" }) };
}

test("chưa gõ đúng tên thì nút xác nhận tắt", async () => {
  const { user, button, onConfirm } = setup();
  expect(button).toBeDisabled();
  await user.type(screen.getByRole("textbox"), "Công ty Duc Anh");
  expect(button).toBeDisabled();
  await user.type(screen.getByRole("textbox"), "{Enter}");
  expect(onConfirm).not.toHaveBeenCalled();
});

test("gõ dạng NFD, thừa khoảng trắng vẫn được", async () => {
  const { user, button, onConfirm } = setup();
  const typed = "Công ty Đức Anh ".normalize("NFD");
  expect(typed).not.toBe("Công ty Đức Anh ");
  await user.click(screen.getByRole("textbox"));
  await user.paste(typed);
  await user.click(button);
  expect(onConfirm).toHaveBeenCalledWith(typed);
});
