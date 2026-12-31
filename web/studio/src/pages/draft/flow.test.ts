import { expect, test } from "vitest";
import example from "../../../../../schemas/blueprint/v1/examples/minh-phat.json?raw";
import type { Doc, Flow, StepType } from "../../api";
import { KNOWN } from "../../testing";
import { arrange, inOrder, insert, needed, nodeLabel, outlets, reach, removeStep, setOutlet, sources, STEP_TYPES, targets } from "./flow";

const DOC = JSON.parse(example) as Doc, FLOWS = Object.entries(DOC.workflows!), ORDER = DOC.workflows!.wf_wholesale_order;
const AT = { doc: DOC, known: KNOWN };

/** Mọi đường đều tới nơi có thật, không bước nào mồ côi, không có vòng. */
function sound(f: Flow) {
  for (const [k, s] of Object.entries(f.steps)) {
    for (const o of outlets(s)) {
      expect(o.to in f.steps || o.to in f.ends, `${k} nối tới ${o.to}`).toBe(true);
      expect(reach(f, o.to).has(k), `vòng ở ${k}`).toBe(false);
    }
    if (s.join) expect(s.join in f.steps || s.join in f.ends).toBe(true);
  }
  expect([...reach(f, f.first)].sort()).toEqual(Object.keys(f.steps).sort());
}

test.each(FLOWS)("%s: thứ tự đi, tự xếp chỗ và làn đủ mọi khối", (_, f) => {
  expect(inOrder(f)[0]).toBe(f.first);
  expect(inOrder(f).sort()).toEqual(Object.keys(f.steps).sort());
  const { spots, lanes } = arrange(f, DOC);
  expect(Object.keys(spots).sort()).toEqual([...Object.keys(f.steps), ...Object.keys(f.ends)].sort());
  expect(new Set(Object.values(spots).map((s) => `${s.x},${s.y}`)).size).toBe(Object.keys(spots).length);
  expect(lanes.length).toBeGreaterThan(0);
});

test.each(FLOWS.flatMap(([id, f]) => Object.entries(f.steps).flatMap(([k, s]) => outlets(s).map((o) => [id, k, o.id] as const))))("%s: chèn vào %s, đường %s rồi bỏ đi thì như cũ", (id, step, outlet) => {
  const f = DOC.workflows![id];
  for (const type of STEP_TYPES.map(([t]) => t).filter((t) => t !== "wait_event" && t !== "tool")) {
    const got = insert(f, step, outlet, type as StepType, AT, id);
    if (typeof got === "string") throw new Error(got);
    sound(got.flow);
    if (type !== "parallel") expect(removeStep(got.flow, got.key).steps).toEqual(f.steps);
  }
});

test.each(FLOWS.flatMap(([id, f]) => Object.keys(f.steps).map((k) => [id, k] as const)))("%s: bỏ %s thì không còn đường nào trỏ vào chỗ trống", (id, key) => {
  const f = removeStep(DOC.workflows![id], key);
  for (const s of Object.values(f.steps)) for (const o of outlets(s)) expect(o.to in f.steps || o.to in f.ends).toBe(true);
});

test("chèn vào đầu luồng, và chèn vào trước điểm gộp của các nhánh", () => {
  const top = insert(ORDER, null, "", "timer", AT);
  if (typeof top === "string") throw new Error(top);
  expect(top.flow.first).toBe(top.key);
  sound(top.flow);
  const both = insert(ORDER, "tell", "next", "parallel", AT);
  if (typeof both === "string") throw new Error(both);
  const after = insert(both.flow, both.key, "join", "timer", AT);
  if (typeof after === "string") throw new Error(after);
  sound(after.flow);
  expect(after.flow.steps[both.key].branches!.map((b) => after.flow.steps[b].next)).toEqual([after.key, after.key]);
});

test("đặt lại một đường ra thì các đường khác giữ nguyên", () => {
  const s = ORDER.steps.decide;
  expect(setOutlet(s, "case:auto", "approve").next).toEqual({ field: "action", cases: { auto: "approve" }, default: "approve" });
  expect(setOutlet(ORDER.steps.approve, "on:expired", "order").on).toEqual({ approved: "order", rejected: "stopped", expired: "order" });
});

test("chỉ mời nối tới chỗ không tạo thành vòng", () => {
  const to = targets(ORDER, "quote");
  expect(to).not.toContain("review");
  expect(to).not.toContain("quote");
  expect(to).toEqual(expect.arrayContaining(["order", "stuck"]));
});

test("dữ liệu mời chọn chỉ lấy từ bước chắc chắn đã xong", () => {
  const refs = sources(ORDER, "quote", { quote: ["read", "review"] }, DOC, KNOWN).map((s) => s.ref);
  expect(refs).toEqual(expect.arrayContaining(["$start.message", "$review.customer_id", "$params.approval_deadline"]));
  expect(refs.some((r) => r.startsWith("$approve"))).toBe(false);
});

test("biết bước sau cần gì ở bước này", () => {
  expect(needed(ORDER, "reserve")).toEqual(["all_reserved"]);
  expect(needed(ORDER, "quote")).toEqual(["total"]);
  expect(nodeLabel(ORDER, "stuck")).toBe("Chờ người xử lý");
});
