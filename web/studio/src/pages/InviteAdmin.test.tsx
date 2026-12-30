import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { business, mockFetch } from "../testing";
import { InviteAdmin } from "./InviteAdmin";

const PATH = "/api/businesses/duc-anh/admin-link";

async function invite() {
  render(<InviteAdmin business={business({ status: "running", url: "https://duc-anh.example.vn" })} />);
  await userEvent.type(screen.getByLabelText("Tên quản trị"), "Chị Thu");
  await userEvent.type(screen.getByLabelText("Email quản trị"), "thu@example.vn");
  await userEvent.click(screen.getByRole("button", { name: "Mời quản trị" }));
}

test("mời xong thì hiện đường dẫn để gửi", async () => {
  const { calls } = mockFetch([{ method: "POST", path: PATH, body: { link: "https://duc-anh.example.vn/#/dat-mat-khau/tok", hours: 72 } }]);
  await invite();
  expect(await screen.findByLabelText("Đường dẫn mời")).toHaveValue("https://duc-anh.example.vn/#/dat-mat-khau/tok");
  expect(screen.getByRole("status")).toHaveTextContent("Gửi đường dẫn này cho thu@example.vn");
  expect(calls[0].body).toEqual({ email: "thu@example.vn", name: "Chị Thu" });
});

test("bản chạy cũ thì nói phải nâng cấp, giữ chữ đã gõ", async () => {
  mockFetch([{ method: "POST", path: PATH, status: 409, body: { detail: "Hãy bấm Nâng cấp trước" } }]);
  await invite();
  expect(await screen.findByRole("alert")).toHaveTextContent("Hãy bấm Nâng cấp trước");
  expect(screen.getByLabelText("Email quản trị")).toHaveValue("thu@example.vn");
});
