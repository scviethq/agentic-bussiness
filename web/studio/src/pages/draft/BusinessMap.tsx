import { Background, Controls, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/style.css";
import { useEffect, useMemo, useState } from "react";
import { Art } from "../../Art";
import type { Edit } from "../../api";
import { when } from "./Roles";
import type { Draft } from "./useDraft";

type Data = { title: string; lines: string[]; kind: "flow" | "system" };
const Card = ({ data }: NodeProps<Node<Data>>) => (
  <div className={`block hue-${data.kind === "system" ? "sky" : "peach"}`}><Handle type="target" position={Position.Top} isConnectable={false} /><Art scene={data.kind === "flow" ? "luong" : "phan-mem"} /><div>{data.kind === "flow" && <span className="muted small">Luồng</span>}<b>{data.title}</b>{data.lines.map((l) => <span key={l} className="small">{l}</span>)}</div><Handle type="source" position={Position.Bottom} isConnectable={false} /></div>
);
const TYPES = { card: Card };
const WIDE = 220, GAP = 40;

/** Cả doanh nghiệp trên một hình: luồng nào đi qua phần mềm nào. */
export default function BusinessMap({ draft, onOpen }: { draft: Draft; onOpen: (flow: string) => void }) {
  const { workflows = {}, systems, module_instances: modules, layout = {} } = draft.doc;
  const made = useMemo((): Node<Data>[] => [
    ...Object.entries(workflows).map(([k, w], i) => ({ id: k, type: "card", width: WIDE, position: layout[k] ?? { x: 48 + i * (WIDE + GAP), y: 80 }, ariaLabel: w.name, data: { title: w.name, lines: [when(w.start)], kind: "flow" as const } })),
    ...Object.entries(systems).map(([k, s], i) => ({ id: k, type: "card", width: WIDE, position: layout[k] ?? { x: 48 + i * (WIDE + GAP), y: 420 }, ariaLabel: s.name, data: { title: s.name, lines: Object.values(modules).filter((m) => m.system_id === k).map((m) => m.label ?? m.code), kind: "system" as const } })),
  ], [workflows, systems, modules, layout]);
  const edges = useMemo((): Edge[] => Object.entries(workflows).flatMap(([k, w]) => {
    const ids = [...Object.values(w.steps).map((s) => s.module_instance_id), w.start.event?.module_instance_id].flatMap((m) => (m && modules[m] ? [modules[m]] : []));
    const child = [...new Set(Object.values(w.steps).flatMap((s) => (s.workflow_id && workflows[s.workflow_id] ? [s.workflow_id] : [])))];
    return [...[...new Set(ids.map((m) => m.system_id))].map((s): Edge => ({ id: `${k}|${s}`, source: k, target: s, label: [...new Set(ids.filter((m) => m.system_id === s).map((m) => m.code))].join(", ") })), ...child.map((c): Edge => ({ id: `${k}|${c}`, source: k, target: c, label: "gọi" }))];
  }), [workflows, modules]);
  const [nodes, setNodes] = useState(made);
  useEffect(() => setNodes(made), [made]);
  const keep = (key: string, x: number, y: number) => { const value = { x: Math.round(x), y: Math.round(y) }, edit: Edit = { section: "layout", key, before: layout[key] ?? null, value }; if (JSON.stringify(layout[key]) !== JSON.stringify(value)) void draft.save([edit]); };
  return (
    <div className="canvas" role="region" aria-label="Bản đồ doanh nghiệp">
      <ReactFlow nodes={nodes} edges={edges} nodeTypes={TYPES} fitView minZoom={0.2} deleteKeyCode={null} nodesConnectable={false} edgesFocusable={false} preventScrolling={false} zoomOnScroll={false}
        onNodesChange={(c) => setNodes((old) => c.applyTo(old))} onNodeDoubleClick={(_, n) => { if (n.id in workflows) onOpen(n.id); }} onNodeDragStop={(_, n) => keep(n.id, n.position.x, n.position.y)}>
        <Background /><Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
