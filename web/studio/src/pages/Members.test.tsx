import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LAN, mockFetch, type Route } from "../testing";
import { Members } from "./Members";

const PATH = "/api/businesses/duc-anh/members";
const L = { email: "lan@example.vn", name: "Lan" };
const M = { email: "minh@example.vn", name: "Minh" };

function open(members: unknown[], put: Partial<Route> = {}) {
  const mock = mockFetch([{ path: PATH, body: members }, { method: "PUT", path: PATH, ...put }]);
  const onLeft = vi.fn();
  render(<Members slug="duc-anh" me={LAN} onLeft={onLeft} />);
  return { ...mock, onLeft, user: userEvent.setup(), sent: () => mock.calls.find((c) => c.method === "PUT")?.body };
}
const item = async (email: string) => within((await screen.findByText(email, { exact: false })).closest("li")!);

test("thêm một người", async () => {
  const { user, sent } = open([L], { body: [L, M] });
  await screen.findByText("lan@example.vn", { exact: false });
  await user.type(screen.getByLabelText("Email"), "minh@example.vn{Enter}");
  expect(await screen.findByText("minh@example.vn", { exact: false })).toBeInTheDocument();
  expect(sent()).toEqual({ emails: ["lan@example.vn", "minh@example.vn"] });
  expect(screen.getByLabelText("Email")).toHaveValue("");
});

test("chưa có tài khoản thì nói rõ và giữ ô email", async () => {
  const { user } = open([L], { status: 422, body: { detail: "Chưa có tài khoản: la@example.vn" } });
  await screen.findByText("lan@example.vn", { exact: false });
  await user.type(screen.getByLabelText("Email"), "la@example.vn{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Chưa có tài khoản: la@example.vn");
  expect(screen.getByLabelText("Email")).toHaveValue("la@example.vn");
});

test("bỏ người khác", async () => {
  const { user, sent, onLeft } = open([L, M], { body: [L] });
  await user.click((await item(M.email)).getByRole("button", { name: "Bỏ" }));
  expect(sent()).toEqual({ emails: ["lan@example.vn"] });
  expect(onLeft).not.toHaveBeenCalled();
});

test("bỏ chính mình thì hỏi lại vì không tự vào lại được", async () => {
  const { user, sent, onLeft } = open([L, M], { body: [M] });
  await user.click((await item(L.email)).getByRole("button", { name: "Bỏ" }));
  expect(sent()).toBeUndefined();
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/phải nhờ người khác thêm/)).toBeInTheDocument();
  await user.click(dialog.getByRole("button", { name: "Rời khỏi" }));
  expect(sent()).toEqual({ emails: ["minh@example.vn"] });
  await vi.waitFor(() => expect(onLeft).toHaveBeenCalled());
});

test("người cuối cùng không bỏ được", async () => {
  open([L]);
  expect((await item(L.email)).getByRole("button", { name: "Bỏ" })).toBeDisabled();
});
