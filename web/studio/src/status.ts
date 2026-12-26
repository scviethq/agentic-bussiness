export const STATUS_LABEL: Record<string, string> = {
  draft: "Nháp",
  provisioning: "Đang tạo",
  running: "Đang chạy",
  upgrading: "Đang nâng cấp",
  paused: "Tạm dừng",
  removed: "Đã gỡ",
  error: "Lỗi",
};

export function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status;
}
