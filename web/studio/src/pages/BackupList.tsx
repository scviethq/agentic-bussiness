import { useEffect, useState } from "react";
import { api, type Backup } from "../api";
import { fileSize, when } from "../format";
import { ConfirmByName } from "./ConfirmByName";
import { Panel } from "./Panel";

const LABEL: Record<string, string> = {
  "nang-cap": "Trước khi nâng cấp",
  "tam-dung": "Trước khi tạm dừng",
  go: "Trước khi gỡ",
  "khoi-phuc": "Trước khi khôi phục",
};

type Props = {
  slug: string;
  name: string;
  busy: boolean;
  onRestore: (backup: string, typedName: string) => void;
  onCancel: () => void;
};

export function BackupList({ slug, name, busy, onRestore, onCancel }: Props) {
  const [items, setItems] = useState<Backup[] | null>(null);
  const [chosen, setChosen] = useState<Backup | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.backups(slug).then(setItems).catch((e: Error) => setError(e.message));
  }, [slug]);

  if (chosen) {
    return (
      <ConfirmByName name={name} action="Khôi phục" busy={busy}
        warning={`Mọi thay đổi sau ${when(chosen.taken_at)} sẽ mất. Hệ thống sao lưu trước khi khôi phục. `
          + "Chứng từ đã ghi sang phần mềm nguồn thì vẫn còn ở đó, hãy đối chiếu lại."}
        onConfirm={(typed) => onRestore(chosen.name, typed)} onCancel={() => setChosen(null)} />
    );
  }
  return (
    <Panel title="Chọn bản sao lưu để khôi phục" onCancel={onCancel}>
      {error && <p className="error" role="alert">{error}</p>}
      {!items && !error && <p className="muted">Đang đọc danh sách…</p>}
      {items?.length === 0 && <p className="muted">Chưa có bản sao lưu nào</p>}
      {items && items.length > 0 && (
        <table>
          <thead><tr><th>Lúc</th><th>Loại</th><th>Cỡ</th><th></th></tr></thead>
          <tbody>
            {items.map((b) => (
              <tr key={b.name}>
                <td>{when(b.taken_at)}</td>
                <td>{b.label ? LABEL[b.label] ?? b.label : "Hằng ngày"}</td>
                <td>{fileSize(b.size)}</td>
                <td><button disabled={busy} onClick={() => setChosen(b)}>Chọn bản này</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="row"><button onClick={onCancel}>Thôi</button></div>
    </Panel>
  );
}
