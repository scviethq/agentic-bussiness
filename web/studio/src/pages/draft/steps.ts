import type { Doc, Finding } from "../../api";

export const STEPS = [["to-chuc", "Tổ chức"], ["phan-mem", "Phần mềm"], ["ket-noi", "Kết nối"], ["du-lieu-ai", "Dữ liệu gửi AI"], ["vai-tro", "Vai trò"], ["quy-tac", "Quy tắc"], ["luong", "Luồng"], ["man-hinh", "Màn hình"], ["mau", "So với mẫu"]] as const;
export type Step = (typeof STEPS)[number][0];

const BY_CODE: Record<string, Step> = { K02: "luong", K03: "luong", K17: "luong", K12: "du-lieu-ai", K13: "du-lieu-ai", K16: "phan-mem", K20: "ket-noi", K21: "ket-noi", K23: "ket-noi", K19b: "vai-tro", K04: "quy-tac", K10: "quy-tac", K24: "quy-tac", K27: "quy-tac", K28: "quy-tac" };
const BY_ID: Record<string, Step> = { ou: "to-chuc", sys: "phan-mem", mi: "phan-mem", obj: "du-lieu-ai", role: "vai-tro", duty: "vai-tro", xr: "vai-tro", rule: "quy-tac", chk: "quy-tac" };
const BY_WORD: [string, Step][] = [["org_units", "to-chuc"], ["business", "to-chuc"], ["module_instances", "phan-mem"], ["systems", "phan-mem"], ["data_objects", "du-lieu-ai"], ["roles", "vai-tro"], ["rules", "quy-tac"], ["params", "quy-tac"], ["param_checks", "quy-tac"]];

/** Trang sửa được lỗi này; trống là phải sửa bằng file. */
export function pageOf(f: Finding, doc?: Doc): Step | null {
  if (f.code === "K25") return Object.values(doc?.tests ?? {}).some((t) => "rule_id" in t && f.message.startsWith(`Kịch bản “${t.name}”`)) ? "quy-tac" : "luong";
  if (f.code in BY_CODE) return BY_CODE[f.code];
  const first = f.message.split(/[:\s]/)[0];
  if (/^(view_|views\b|role_\w+\.home\.)/.test(first)) return "man-hinh";
  if (/^(wf|agent|workflows|agents|layout)([_.]|$)/.test(first)) return "luong";
  if (/^tests?([_.]|$)/.test(first)) return null;
  const word = BY_WORD.find(([w]) => first === w || first.startsWith(`${w}.`) || first.startsWith(`${w}/`) || first.startsWith(`/${w}`));
  if (word) return word[1];
  const id = first.match(/^(ou|sys|mi|obj|role|duty|xr|rule|chk)_/);
  return id ? BY_ID[id[1]] : null;
}

const LEVEL: Record<string, string> = { documented: "mới viết theo tài liệu", third_party: "mới viết theo tài liệu của bên thứ ba", sandbox: "mới thử với bản dựng tạm" };

/** Thay định danh trong câu báo lỗi bằng tên BA đã đặt. */
export function readable(message: string, doc: Doc): string {
  const plain = message.replace(/ mới ở mức (\w+), chưa thử thật/, (_, level: string) => ` ${LEVEL[level] ?? "chưa thử"}, chưa thử với hệ thống thật`);
  const flow = plain.match(/\bwf_[a-z0-9_]+/)?.[0], steps = doc.workflows?.[flow ?? ""]?.steps ?? {}, named = (k: string) => (steps[k]?.name ? `“${steps[k].name}”` : k);
  return plain.replace(/\b(wf_[a-z0-9_]+)\.([a-z][a-z0-9_]*)/g, (_, id: string, step: string) => `${id}, bước ${named(step)}`).replace(/\bbước ([a-z][a-z0-9_]*)/g, (_, k: string) => `bước ${named(k)}`).replace(/\b(view_[a-z0-9_]+)\.([a-z0-9_]+)/g, (all, id: string, part: string) => {
    const view = doc.views?.[id], name = view?.blocks[part]?.title ?? view?.methods?.[part]?.label;
    return name ? `${id}, “${name}”` : view ? id : all;
  }).replace(/\$params\.([a-z0-9_]+)/g, (all, id: string) => (doc.params?.[id] ? `“${doc.params[id].label}”` : all)).replace(/\b(ou|sys|mi|obj|role|duty|wf|view|rule|agent)_[a-z0-9_]+/g, (id, kind: string) => {
    const name = kind === "ou" ? doc.org_units[id]?.name : kind === "sys" ? doc.systems[id]?.name : kind === "mi" ? doc.module_instances[id]?.code
      : kind === "obj" ? doc.data_objects?.[id]?.label ?? doc.data_objects?.[id]?.table : kind === "role" ? doc.roles[id]?.label
        : kind === "wf" ? doc.workflows?.[id]?.name : kind === "view" ? doc.views?.[id]?.label : kind === "rule" ? doc.rules?.[id]?.name : kind === "agent" ? doc.agents?.[id]?.label
          : Object.values(doc.roles).map((r) => r.duties?.[id]?.name).find(Boolean);
    return name ? `“${name}”` : id;
  });
}
