import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ConfigOut, UnitNumber } from "../api";
import { LAN, business, businessNumber, config, mockFetch, numberVersion, type Route } from "../testing";
import { Numbers } from "./Numbers";

const PATH = "/api/businesses/duc-anh/config";
const BINH = { email: "binh@example.vn", name: "Bình", is_admin: false };

function open(body: ConfigOut, { me = LAN, more = [] as Route[] } = {}) {
  const mock = mockFetch([{ path: PATH, body }, ...more]);
  render(<Numbers business={business({ status: "running", bundle_version: "0.5.0" })} me={me} />);
  return { ...mock, user: userEvent.setup(), posted: () => mock.calls.filter((c) => c.method === "POST") };
}
const HEAD = businessNumber({ param: "head_approve_max", label: "Mức Trưởng phòng duyệt", default: 15, value: 15, max: 20, per_org_unit: true });
const unitNumber = (over: Partial<UnitNumber> = {}): UnitNumber =>
  ({ org_unit_id: "ou_bd", name: "Chi nhánh Bình Dương", value: 12, version: 3, fallen_back: false, held: true, planned: [], ...over });
const DEADLINE = businessNumber({ param: "deadline", label: "Thời hạn duyệt", type: "duration", unit: null, default: "48h", value: "48h", min: null, max: null,
  options: ["24h", "48h"], second_approval: false });

test("thấy số đang dùng, số mặc định và chỗ đặt riêng", async () => {
  open(config({ params: [businessNumber({ value: 7, version: 2 }), { ...HEAD, units: [unitNumber()] }, DEADLINE] }));
  const row = async (name: string) => (await screen.findByText(name)).closest("tr")!;
  expect(await row("Mức chiết khấu tự duyệt")).toHaveTextContent("7% mặc định 5%");
  expect(await row("Mức Trưởng phòng duyệt")).toHaveTextContent("15%Chi nhánh Bình Dương: 12%");
  expect(await row("Thời hạn duyệt")).toHaveTextContent("48 giờ");
});

test("đổi số: thấy khoảng cho phép, biết phải có người thứ hai, gửi kèm lần đổi đang thấy", async () => {
  const waiting = config({ base: 5, versions: [numberVersion({ no: 5 })] });
  const { user, posted } = open(config({ base: 4 }), { more: [{ method: "POST", path: PATH, body: waiting }] });
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  expect(screen.getByText("từ 0% đến 10%, đang dùng 5%, mặc định 5%, cần hai người")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Gửi" })).toBeDisabled(); // chưa đổi gì
  const box = screen.getByLabelText("Mức chiết khấu tự duyệt (%)");
  await user.clear(box);
  await user.type(box, "7");
  expect(screen.getByText(/một người khác phải bấm xác nhận/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Lý do"), "Khuyến mãi Tết");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toEqual({ changes: [{ param: "self_approve_max", org_unit_id: null, value: 7 }], reason: "Khuyến mãi Tết", base: 4, effective_at: null });
  expect(await screen.findByText("Đang chờ xác nhận")).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("người đề nghị không thấy nút Xác nhận, chỉ rút lại được", async () => {
  const { user, posted } = open(config({ base: 1, versions: [numberVersion()] }), { more: [{ method: "POST", path: `${PATH}/1/decision`, body: config({ base: 1 }) }] });
  const box = within(await screen.findByRole("group", { name: "Lần đổi số 1" }));
  expect(box.getByText("Mức chiết khấu tự duyệt thành 7%")).toBeInTheDocument();
  expect(box.queryByRole("button", { name: "Xác nhận" })).toBeNull();
  await user.click(box.getByRole("button", { name: "Rút lại" }));
  await user.type(box.getByLabelText("Lý do"), "Nhầm số");
  await user.click(box.getByRole("button", { name: "Rút lại" }));
  expect(posted()[0].body).toEqual({ approve: false, note: "Nhầm số" });
});

test("người khác bấm Xác nhận", async () => {
  const done = config({ base: 1, params: [businessNumber({ value: 7, version: 1 })], versions: [numberVersion({ status: "applied", decided_by: BINH.email })] });
  const { user, posted } = open(config({ base: 1, versions: [numberVersion()] }), { me: BINH, more: [{ method: "POST", path: `${PATH}/1/decision`, body: done }] });
  await user.click(await screen.findByRole("button", { name: "Xác nhận" }));
  expect(posted()[0]).toMatchObject({ path: `${PATH}/1/decision`, body: { approve: true, note: "" } });
  expect(await screen.findByText("7%")).toBeInTheDocument();
  expect(screen.queryByText("Đang chờ xác nhận")).toBeNull();
});

test("đặt riêng cho một đơn vị: chỉ hiện con số cho phép đặt riêng", async () => {
  const { user, posted } = open(config({ params: [businessNumber(), HEAD] }), { more: [{ method: "POST", path: PATH, body: config() }] });
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  await user.selectOptions(screen.getByLabelText("Áp dụng cho"), "Chi nhánh Bình Dương");
  expect(screen.queryByLabelText("Mức chiết khấu tự duyệt (%)")).toBeNull();
  const box = screen.getByLabelText("Mức Trưởng phòng duyệt (%)");
  await user.clear(box);
  await user.type(box, "12");
  await user.type(screen.getByLabelText("Lý do"), "x");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toMatchObject({ changes: [{ param: "head_approve_max", org_unit_id: "ou_bd", value: 12 }] });
});

test("thôi tự đặt và hẹn ngày áp dụng", async () => {
  const { user, posted } = open(config({ params: [{ ...DEADLINE, value: "24h", version: 2, held: true }] }), { more: [{ method: "POST", path: PATH, body: config() }] });
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  await user.click(screen.getByLabelText("Thôi tự đặt, dùng mặc định của bản phát hành"));
  await user.type(screen.getByLabelText(/Áp dụng từ/), "2027-01-05T08:00");
  await user.type(screen.getByLabelText("Lý do"), "Hết đợt");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toMatchObject({ changes: [{ param: "deadline", value: null }], effective_at: "2027-01-05T08:00:00+07:00" });
});

const TET = [{ value: 8, effective_at: "2027-01-31T17:00:00Z" }]; // 00:00 ngày 1/2 giờ Việt Nam

test("đã hẹn 8% cho dịp Tết thì hẹn tiếp ngày về 5% được, dù 5 là số đang dùng", async () => {
  const { user, posted } = open(config({ params: [businessNumber({ held: true, planned: TET })] }), { more: [{ method: "POST", path: PATH, body: config() }] });
  expect(await screen.findByText("8% từ 00:00 01/02/2027")).toBeInTheDocument(); // thấy ngay cạnh con số
  await user.click(screen.getByRole("button", { name: "Đổi con số" }));
  await user.type(screen.getByLabelText(/Áp dụng từ/), "2027-02-10T00:00");
  expect(screen.getByText(/lúc đó dùng 8%/)).toBeInTheDocument();
  const box = screen.getByLabelText("Mức chiết khấu tự duyệt (%)");
  await user.clear(box);
  await user.type(box, "5");
  await user.type(screen.getByLabelText("Lý do"), "Hết Tết");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toMatchObject({ changes: [{ param: "self_approve_max", value: 5 }], effective_at: "2027-02-10T00:00:00+07:00" });
});

test("gõ đúng số đang dùng thì nói vì sao chưa gửi được", async () => {
  const { user } = open(config());
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  const box = screen.getByLabelText("Mức chiết khấu tự duyệt (%)");
  await user.clear(box);
  await user.type(box, "5");
  expect(screen.getByText("Chưa có số nào khác với số đang dùng.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Gửi" })).toBeDisabled();
});

test("số bị bản đang chạy từ chối vẫn bỏ được", async () => {
  const { user, posted } = open(config({ params: [businessNumber({ fallen_back: true, held: true })] }), { more: [{ method: "POST", path: PATH, body: config() }] });
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  await user.click(screen.getByLabelText("Thôi tự đặt, dùng mặc định của bản phát hành"));
  await user.type(screen.getByLabelText("Lý do"), "x");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toMatchObject({ changes: [{ param: "self_approve_max", value: null }] });
});

test("đơn vị con thấy số của cấp trên, không phải mức chung", async () => {
  const under = unitNumber({ org_unit_id: "ou_kd", name: "Phòng Kinh doanh", held: false });
  const { user, posted } = open(config({ params: [{ ...HEAD, units: [unitNumber(), under] }] }), { more: [{ method: "POST", path: PATH, body: config() }] });
  expect((await screen.findByText("Mức Trưởng phòng duyệt")).closest("tr")).not.toHaveTextContent("Phòng Kinh doanh"); // không đặt riêng thì không liệt kê
  await user.click(screen.getByRole("button", { name: "Đổi con số" }));
  await user.selectOptions(screen.getByLabelText("Áp dụng cho"), "Phòng Kinh doanh");
  const box = screen.getByLabelText("Mức Trưởng phòng duyệt (%)");
  expect(box).toHaveValue(12);
  expect(screen.queryByLabelText("Thôi đặt riêng, dùng mức cấp trên")).toBeNull();
  await user.clear(box);
  await user.type(box, "15");
  await user.type(screen.getByLabelText("Lý do"), "x");
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(posted()[0].body).toMatchObject({ changes: [{ param: "head_approve_max", org_unit_id: "ou_kd", value: 15 }] });
});

test("chưa có ai khác thì nói trước khi gửi", async () => {
  const { user } = open(config({}, { others: false }));
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  await user.type(screen.getByLabelText("Mức chiết khấu tự duyệt (%)"), "{Backspace}8");
  expect(screen.getByText(/chưa có ai khác xác nhận được/)).toBeInTheDocument();
});

test("có người vừa đổi trước: báo và chỉ ra số nào đã đổi", async () => {
  const routes: Route[] = [
    { method: "POST", path: PATH, status: 409, body: { detail: "Vừa có người đổi con số trên bản chạy này" } },
    { path: PATH, body: config() },
  ];
  const { calls } = mockFetch(routes);
  const user = userEvent.setup();
  render(<Numbers business={business({ status: "running", bundle_version: "0.5.0" })} me={LAN} />);
  await user.click(await screen.findByRole("button", { name: "Đổi con số" }));
  await user.type(screen.getByLabelText("Mức chiết khấu tự duyệt (%)"), "{Backspace}8");
  await user.type(screen.getByLabelText("Lý do"), "x");
  routes[1].body = config({ base: 1, params: [businessNumber({ value: 6, version: 1, held: true })] }); // Bình vừa đổi trong lúc này
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Vừa có người đổi");
  expect(await screen.findByText("Vừa có người đổi từ 5% thành 6%.")).toBeInTheDocument();
  expect(screen.getByLabelText("Mức chiết khấu tự duyệt (%)")).toHaveValue(8); // số mình gõ còn nguyên để gửi lại
  expect(screen.getByRole("alert")).toHaveTextContent("Vừa có người đổi"); // đọc lại xong lời báo vẫn còn
  expect(calls.filter((c) => c.method === "GET")).toHaveLength(2);
});

test("bản chạy cũ thì nhắc nâng cấp", async () => {
  open({ available: false, reason: "Bản chạy đang ở phiên bản 0.4.0, chưa có phần này. Hãy bấm Nâng cấp trước", others: false, held: [], state: null });
  expect(await screen.findByText(/Hãy bấm Nâng cấp trước/)).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
});

test("thêm ngày nghỉ rồi lưu cả danh sách", async () => {
  const { user, posted } = open(config({ base: 2, holidays: [["2027-02-05", "Tết"]] }), { more: [{ method: "POST", path: `${PATH}/holidays`, body: config() }] });
  await user.click(await screen.findByText("Ngày nghỉ (1)"));
  expect(screen.getByText("05/02/2027 Tết")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Ngày"), "2027-01-01");
  await user.type(screen.getByLabelText("Tên ngày nghỉ"), "Tết Dương lịch");
  await user.click(screen.getByRole("button", { name: "Thêm ngày" }));
  await user.type(screen.getByLabelText("Lý do đổi ngày nghỉ"), "Lịch 2027");
  await user.click(screen.getByRole("button", { name: "Lưu ngày nghỉ" }));
  expect(posted()[0].body).toEqual({ days: { "2027-01-01": "Tết Dương lịch", "2027-02-05": "Tết" }, reason: "Lịch 2027", base: 2 });
});

test("lần đổi hẹn ngày thì ghi là sẽ áp dụng", async () => {
  open(config({ versions: [numberVersion({ status: "applied", effective_at: "2999-01-01T01:00:00Z" }), numberVersion({ no: 2, kind: "holidays", status: "applied", changes: [], effective_at: "2026-12-30T02:00:00Z" })] }));
  expect(await screen.findByText(/Sẽ áp dụng từ 08:00 01\/01\/2999/)).toBeInTheDocument();
  expect(screen.getByText(/đổi danh sách ngày nghỉ/)).toBeInTheDocument();
});
