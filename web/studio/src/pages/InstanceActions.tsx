import { useState } from "react";
import { api, type BusinessOut } from "../api";
import { day } from "../format";
import { BackupList } from "./BackupList";
import { ConfirmByName } from "./ConfirmByName";

type Props = {
  business: BusinessOut;
  busy: boolean;
  /** Gọi API rồi cập nhật trang; trả về false khi hỏng. */
  act: (call: () => Promise<BusinessOut>) => Promise<boolean>;
};

export function InstanceActions({ business: b, busy, act }: Props) {
  const [open, setOpen] = useState<"remove" | "purge" | "restore" | null>(null);
  const { status, operation, url, purge_after, purged_at, upgrade_available } = b.instance;
  const off = busy || operation !== null;
  const close = () => setOpen(null);
  const run = async (call: () => Promise<BusinessOut>) => { if (await act(call)) close(); };
  const button = (label: string, onClick: () => void, { primary = false, disabled = false } = {}) => (
    <button key={label} className={primary ? "primary" : undefined} disabled={off || disabled} onClick={onClick}>{label}</button>
  );

  const remove = button("Gỡ", () => setOpen("remove"));
  const restore = button("Khôi phục", () => setOpen("restore"));
  const buttons: Record<string, React.ReactNode> = {
    draft: <>{button("Phát hành", () => run(() => api.publish(b.slug)), { primary: true })}{remove}</>,
    running: (
      <>
        {url && <a className="button primary" href={url} target="_blank" rel="noreferrer">Mở bản chạy</a>}
        {button("Nâng cấp", () => run(() => api.upgrade(b.slug)), { disabled: !upgrade_available })}
        {button("Tạm dừng", () => run(() => api.pause(b.slug)))}
        {restore}
        {remove}
      </>
    ),
    paused: <>{button("Chạy lại", () => run(() => api.resume(b.slug)), { primary: true })}{remove}</>,
    error: <>{button("Thử lại", () => run(() => api.retry(b.slug)), { primary: true })}{restore}{remove}</>,
    removed: (
      <>
        {button("Dựng lại", () => run(() => api.rebuild(b.slug)), { primary: true })}
        {b.can_purge && !purged_at && button("Xóa hẳn", () => setOpen("purge"),
          { disabled: !purge_after || new Date(purge_after) > new Date() })}
      </>
    ),
  };

  return (
    <>
      <div className="row" role="group" aria-label="Thao tác">{buttons[status]}</div>
      {status === "removed" && !operation && (
        <p className="muted">
          {purged_at
            ? `Dữ liệu đã được xóa hẳn ngày ${day(purged_at)}. Dựng lại sẽ bắt đầu với dữ liệu trống.`
            : purge_after && `Dữ liệu vẫn còn, dựng lại là dùng tiếp${b.can_purge ? `; xóa hẳn được từ ${day(purge_after)}` : ""}.`}
        </p>
      )}
      {!operation && open === "remove" && (
        <ConfirmByName name={b.name} action="Gỡ" busy={busy} onCancel={close}
          warning={status === "draft"
            ? "Bản nháp vẫn được giữ, có thể dựng lại."
            : "Bản chạy ngừng hoạt động. Dữ liệu được giữ 30 ngày, trong thời gian đó dựng lại được."}
          onConfirm={(typed) => run(() => api.remove(b.slug, typed))} />
      )}
      {!operation && open === "purge" && (
        <ConfirmByName name={b.name} action="Xóa hẳn" busy={busy} onCancel={close}
          warning="Xóa cả dữ liệu và bản sao lưu, không lấy lại được."
          onConfirm={(typed) => run(() => api.purge(b.slug, typed))} />
      )}
      {!operation && open === "restore" && (
        <BackupList slug={b.slug} name={b.name} busy={busy} onCancel={close}
          onRestore={(backup, typed) => run(() => api.restore(b.slug, backup, typed))} />
      )}
    </>
  );
}
