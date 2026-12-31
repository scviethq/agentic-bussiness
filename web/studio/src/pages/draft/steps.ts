import type { Doc, Finding } from "../../api";

export const STEPS = [["to-chuc", "Tổ chức"], ["phan-mem", "Phần mềm"], ["ket-noi", "Kết nối"], ["du-lieu-ai", "Dữ liệu gửi AI"], ["vai-tro", "Vai trò"], ["man-hinh", "Màn hình"]] as const;
export type Step = (typeof STEPS)[number][0];

const BY_CODE: Record<string, Step> = { K12: "du-lieu-ai", K13: "du-lieu-ai", K16: "phan-mem", K20: "ket-noi", K21: "ket-noi", K23: "ket-noi", K19b: "vai-tro" };
const BY_ID: Record<string, Step> = { ou: "to-chuc", sys: "phan-mem", mi: "phan-mem", obj: "du-lieu-ai", role: "vai-tro", duty: "vai-tro", xr: "vai-tro" };
const BY_WORD: [string, Step][] = [["org_units", "to-chuc"], ["business", "to-chuc"], ["module_instances", "phan-mem"], ["systems", "phan-mem"], ["data_objects", "du-lieu-ai"], ["roles", "vai-tro"]];

/** Trang sửa được lỗi này. Lỗi ở quy tắc, luồng thì chưa có trang, phải sửa bằng file. */
export function pageOf(f: Finding): Step | null {
  if (f.code in BY_CODE) return BY_CODE[f.code];
  const first = f.message.split(/[:\s]/)[0];
  if (/^(view_|views\b|role_\w+\.home\.)/.test(first)) return "man-hinh";
  if (/^(rule|wf|agent|test|params|workflows|rules|agents|tests|layout)[_.]?/.test(first)) return null;
  const word = BY_WORD.find(([w]) => first === w || first.startsWith(`${w}.`) || first.startsWith(`${w}/`) || first.startsWith(`/${w}`));
  if (word) return word[1];
  const id = first.match(/^(ou|sys|mi|obj|role|duty|xr)_/);
  return id ? BY_ID[id[1]] : null;
}

const LEVEL: Record<string, string> = { documented: "mới viết theo tài liệu", third_party: "mới viết theo tài liệu của bên thứ ba", sandbox: "mới thử với bản dựng tạm" };

/** Thay định danh trong câu báo lỗi bằng tên BA đã đặt. */
export function readable(message: string, doc: Doc): string {
  const plain = message.replace(/ mới ở mức (\w+), chưa thử thật/, (_, level: string) => ` ${LEVEL[level] ?? "chưa thử"}, chưa thử với hệ thống thật`);
  return plain.replace(/\b(view_[a-z0-9_]+)\.([a-z0-9_]+)/g, (all, id: string, part: string) => {
    const view = doc.views?.[id], name = view?.blocks[part]?.title ?? view?.methods?.[part]?.label;
    return name ? `${id}, “${name}”` : view ? id : all;
  }).replace(/\b(ou|sys|mi|obj|role|duty|wf|view)_[a-z0-9_]+/g, (id, kind: string) => {
    const name = kind === "ou" ? doc.org_units[id]?.name : kind === "sys" ? doc.systems[id]?.name : kind === "mi" ? doc.module_instances[id]?.code
      : kind === "obj" ? doc.data_objects?.[id]?.label ?? doc.data_objects?.[id]?.table : kind === "role" ? doc.roles[id]?.label
        : kind === "wf" ? doc.workflows?.[id]?.name : kind === "view" ? doc.views?.[id]?.label
          : Object.values(doc.roles).map((r) => r.duties?.[id]?.name).find(Boolean);
    return name ? `“${name}”` : id;
  });
}
