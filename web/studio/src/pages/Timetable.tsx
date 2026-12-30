import { useId } from "react";
import { api, type BusinessOut, type ScheduleOut } from "../api";
import { when } from "../format";
import { useAsked } from "./useAsked";

type State = NonNullable<ScheduleOut["state"]>;
const WAITING = { ai: "Chờ AI, chưa tự chạy", person: "Người tự làm trên màn hình", input: "Cần người nhập lúc bắt đầu, chưa tự chạy" };
const ENDED: Record<string, string> = {
  starting: "Đang bắt đầu", running: "Đang chạy", exception: "Bị kẹt, cần người xử lý", done: "Hoàn tất", stopped: "Dừng lại", cancelled: "Đã hủy",
};

function Next({ duty }: { duty: State["duties"][number] }) {
  if (duty.waiting_for) return <span className="muted">{WAITING[duty.waiting_for]}</span>;
  return (
    <>
      {duty.next_at ? when(duty.next_at) : "Giờ khai trong bản thiết kế không đọc được"}
      {duty.units_differ && <><br /><span className="muted small">Có đơn vị đặt giờ riêng, xem ở Con số của doanh nghiệp</span></>}
    </>
  );
}

export function Timetable({ business }: { business: BusinessOut }) {
  const title = useId();
  const { got, error } = useAsked(business, api.schedule);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!got?.state) return null; // vì sao chưa xem được thì phần Con số đã nói
  const { duties, past } = got.state;

  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Lịch chạy</h2>
      {duties.length === 0 && <p className="muted">Bản đang chạy không có việc nào theo lịch.</p>}
      {duties.length > 0 && (
        <table>
          <thead><tr><th>Việc</th><th>Lần tới</th></tr></thead>
          <tbody>
            {duties.map((d) => (
              <tr key={d.duty_id}><td>{d.name}<br /><span className="muted small">{d.role}</span></td><td><Next duty={d} /></td></tr>
            ))}
          </tbody>
        </table>
      )}
      {past.length > 0 && (
        <details>
          <summary>Các lần gần nhất ({past.length})</summary>
          <ul className="plain">
            {past.map((p) => (
              <li key={p.duty_id + p.unit + p.planned_at}>
                {when(p.planned_at)}, {p.name}, {p.unit}<br />
                <span className={p.skipped_reason || p.status === "exception" ? "bad" : "muted"}>
                  {p.skipped_reason ? `Không chạy: ${p.skipped_reason}` : ENDED[p.status ?? ""] ?? p.status}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
