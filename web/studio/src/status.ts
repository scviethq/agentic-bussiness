import type { InstanceOut } from "./api";

const STATUS_LABEL: Record<string, string> = {
  draft: "Nháp",
  provisioning: "Đang tạo",
  running: "Đang chạy",
  upgrading: "Đang nâng cấp",
  paused: "Tạm dừng",
  removed: "Đã gỡ",
  error: "Lỗi",
};

const OPERATION_LABEL: Record<string, string> = {
  provision: "Đang tạo",
  pause: "Đang tạm dừng",
  resume: "Đang chạy lại",
  upgrade: "Đang nâng cấp",
  restore: "Đang khôi phục",
  remove: "Đang gỡ",
  purge: "Đang xóa hẳn",
  release: "Đang phát hành",
};

/** Đang có thao tác thì nói việc đang làm; rảnh thì nói trạng thái. */
export function instanceLabel({ status, operation }: Pick<InstanceOut, "status" | "operation">): string {
  if (operation) return OPERATION_LABEL[operation] ?? operation;
  return STATUS_LABEL[status] ?? status;
}
