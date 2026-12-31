import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ADMIN, mockFetch, type Route } from "../testing";
import { Accounts } from "./Accounts";

const row = (id: string, email: string, more = {}) =>
  ({ id, email, name: "", is_admin: false, active: true, has_password: true, ...more });
const ALL = [
  row("1", "admin@example.vn", { is_admin: true }),
  row("2", "lan@example.vn", { name: "Lan" }),
  row("3", "minh@example.vn", { name: "Minh", has_password: false }),
  row("4", "hoa@example.vn", { name: "Hoa", active: false }),
];
const LINK = "https://studio.example.vn/#/dat-mat-khau/abc";

function open(more: Route[] = [], users = ALL) {
  const mock = mockFetch([{ path: "/api/users", body: users }, ...more]);
  const user = userEvent.setup();
  render(<Accounts me={ADMIN} />);
  return { ...mock, user };
}
const line = async (email: string) => within((await screen.findByText(email)).closest("tr")!);

test("mỗi người một dòng, nói rõ vai trò và trạng thái", async () => {
  open();
  await screen.findByText("Lan");
  const cells = screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").slice(1, 4).map((c) => c.textContent));
  expect(cells).toEqual([
    ["admin@example.vn", "Quản trị", "Đang dùng"], ["lan@example.vn", "BA", "Đang dùng"],
    ["minh@example.vn", "BA", "Chưa đặt mật khẩu"], ["hoa@example.vn", "BA", "Đã khóa"]]);
});

test("nút theo trạng thái; không tự khóa mình được", async () => {
  open();
  const names = async (email: string) => (await line(email)).queryAllByRole("button").map((b) => b.textContent);
  expect(await names("admin@example.vn")).toEqual(["Đường dẫn mới"]);
  expect(await names("lan@example.vn")).toEqual(["Đường dẫn mới", "Khóa"]);
  expect(await names("hoa@example.vn")).toEqual(["Mở khóa"]);
});

test("thêm người rồi chép đường dẫn để gửi", async () => {
  const { calls, user } = open([{ method: "POST", path: "/api/users", status: 201,
    body: { user: row("5", "tu@example.vn", { name: "Tú" }), link: LINK } }]);
  await user.click(await screen.findByRole("button", { name: "Thêm người" }));
  const dialog = within(screen.getByRole("dialog"));
  await user.type(dialog.getByLabelText("Tên"), "Tú");
  await user.type(dialog.getByLabelText("Email"), "tu@example.vn");
  await user.selectOptions(dialog.getByLabelText("Vai trò"), "Quản trị");
  await user.click(dialog.getByRole("button", { name: "Thêm" }));
  expect(await screen.findByText("Gửi đường dẫn này cho Tú. Dùng một lần, hết hạn sau 72 giờ.")).toBeInTheDocument();
  expect(calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Tú", email: "tu@example.vn", is_admin: true });
  await user.click(screen.getByRole("button", { name: "Chép" }));
  expect(await navigator.clipboard.readText()).toBe(LINK);
  expect(screen.getByRole("button", { name: "Đã chép" })).toBeInTheDocument();
  expect(calls.filter((c) => c.method === "GET" && c.path === "/api/users").length).toBe(2);
});

test("email đã có tài khoản: giữ nguyên ô đã gõ", async () => {
  const { user } = open([{ method: "POST", path: "/api/users", status: 409, body: { detail: "Email này đã có tài khoản" } }]);
  await user.click(await screen.findByRole("button", { name: "Thêm người" }));
  await user.type(screen.getByLabelText("Tên"), "Lan");
  await user.type(screen.getByLabelText("Email"), "lan@example.vn");
  await user.click(screen.getByRole("button", { name: "Thêm" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Email này đã có tài khoản");
  expect(screen.getByLabelText("Email")).toHaveValue("lan@example.vn");
});

test("đường dẫn mới và khóa", async () => {
  const { calls, user } = open([
    { method: "POST", path: "/api/users/2/link", body: { link: LINK } },
    { method: "PATCH", path: "/api/users/2", body: row("2", "lan@example.vn", { active: false }) }]);
  await user.click((await line("lan@example.vn")).getByRole("button", { name: "Đường dẫn mới" }));
  expect(await screen.findByDisplayValue(LINK)).toBeInTheDocument();
  await user.click((await line("lan@example.vn")).getByRole("button", { name: "Khóa" }));
  expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ active: false });
  expect(screen.queryByDisplayValue(LINK)).toBeNull(); // khóa rồi thì đường dẫn đó cũng hỏng
});
