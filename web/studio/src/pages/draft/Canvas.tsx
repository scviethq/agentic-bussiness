import { Background, Controls, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps, type ReactFlowInstance } from "@xyflow/react";
import "@xyflow/react/style.css";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Doc, Flow, StepType } from "../../api";
import { Art, type Hue, type Scene } from "../../Art";
import { arrange, NODE, nodeLabel, outlets, targets, typeLabel, type Spot } from "./flow";

type Data = { title: string; kind: string; tag?: string; tone: string; scene?: Scene; outs: { id: string; label: string }[]; state: string };
type Block = Node<Data, "step" | "end"> | Node<{ title: string; height: number }, "lane">;

/** Nhìn màu và hình là biết bước này do người, quy tắc, phần mềm hay AI làm. */
const LOOK: Record<StepType, [Hue, Scene]> = { human_task: ["lilac", "vai-tro"], approval: ["peach", "vai-tro"], rule: ["butter", "quy-tac"], tool: ["sky", "phan-mem"], wait_event: ["sky", "ket-noi"], notify: ["rose", "man-hinh"], timer: ["mint", "luong"], parallel: ["mint", "luong"], subflow: ["mint", "luong"], agent: ["teal", "robot"] };

function StepBlock({ data, selected }: NodeProps<Node<Data>>) {
  return (
    <div className={`block ${data.tone} ${data.state} ${selected ? "on" : ""}`}>
      <Handle type="target" position={Position.Top} />
      {data.scene && <Art scene={data.scene} />}
      <div><span className="muted small">{data.kind}{data.tag && `, ${data.tag}`}</span>
      <b>{data.title}</b></div>
      {data.outs.map((o, i) => <Handle key={o.id} id={o.id} type="source" position={Position.Bottom} title={o.label || "đi tiếp"} style={{ left: `${((i + 1) * 100) / (data.outs.length + 1)}%` }} />)}
    </div>
  );
}
const LaneBand = ({ data }: NodeProps<Node<{ title: string; height: number }>>) => <div className="lane" style={{ height: data.height }}><b>{data.title}</b></div>;
const TYPES = { step: StepBlock, end: StepBlock, lane: LaneBand };

type Props = {
  flow: Flow; doc: Doc; spots: Record<string, Spot>; selected: string | null; wrong: Set<string>; path: { step: string; to: string }[] | null; asks: string | null;
  onSelect: (key: string) => void; onMove: (key: string, to: Spot) => void; onConnect: (from: string, outlet: string, to: string) => void;
};

/** Hình của luồng. Kéo khối chỉ đổi chỗ đứng; kéo dây là đổi đường đi. */
export default function Canvas({ flow, doc, spots, selected, wrong, path, asks, onSelect, onMove, onConnect }: Props) {
  const auto = useMemo(() => arrange(flow, doc), [flow, doc]);
  const been = useMemo(() => new Set(path?.flatMap((p) => [p.step, p.to])), [path]);
  const made = useMemo((): Block[] => {
    const at = (k: string) => spots[k] ?? auto.spots[k] ?? { x: 0, y: 0 }, state = (k: string) => [wrong.has(k) && "wrong", path && (been.has(k) || asks === k ? "been" : "skipped"), asks === k && "asks"].filter(Boolean).join(" ");
    const all = [...Object.keys(flow.steps), ...Object.keys(flow.ends)], bottom = Math.max(...all.map((k) => at(k).y)) + NODE.height + 24;
    return [
      ...auto.lanes.map((l): Block => ({ id: `lane|${l.id}`, type: "lane", position: { x: l.x, y: -56 }, data: { title: l.label, height: bottom + 56 }, width: l.width, draggable: false, selectable: false, focusable: false, zIndex: -1 })),
      ...Object.entries(flow.steps).map(([k, s]): Block => ({ id: k, type: "step", position: at(k), selected: k === selected, width: NODE.width, ariaLabel: nodeLabel(flow, k),
        data: { title: nodeLabel(flow, k), kind: typeLabel(s.type), tag: s.module_instance_id ? doc.module_instances[s.module_instance_id]?.code : s.role_id ? doc.roles[s.role_id]?.label : undefined, tone: `hue-${LOOK[s.type][0]}`, scene: LOOK[s.type][1], outs: [...outlets(s)].sort((x, y) => Number(!flow.ends[x.to] || flow.ends[x.to].result === "success") - Number(!flow.ends[y.to] || flow.ends[y.to].result === "success")), state: state(k) } })),
      ...Object.keys(flow.ends).map((k): Block => ({ id: k, type: "end", position: at(k), selected: k === selected, width: NODE.width, ariaLabel: nodeLabel(flow, k), data: { title: nodeLabel(flow, k), kind: "Kết thúc", tone: `end ${flow.ends[k].result}`, outs: [], state: state(k) } })),
    ];
  }, [flow, doc, spots, auto, selected, wrong, path, been, asks]);
  const [nodes, setNodes] = useState(made);
  useEffect(() => setNodes(made), [made]);
  // Hai đường cùng tới một chỗ thì vẽ một dây, ghi cả hai tên.
  const edges = useMemo((): Edge[] => Object.entries(flow.steps).flatMap(([k, s]) => {
    const roads = new Map<string, { id: string; label: string }[]>();
    for (const o of outlets(s)) roads.set(o.to, [...(roads.get(o.to) ?? []), o]);
    return [...roads].map(([to, all], i): Edge => {
      const gone = path?.some((p) => p.step === k && p.to === to), dead = flow.ends[to] && flow.ends[to].result !== "success";
      return { id: `${k}|${to}`, source: k, sourceHandle: all[0].id, target: to, label: all.map((o) => o.label).filter(Boolean).join(", ") || undefined, type: "smoothstep", pathOptions: { offset: 16 + i * 9, stepPosition: 0, borderRadius: 6 },
        animated: gone, className: [dead && "dead", path && (gone ? "been" : "skipped")].filter(Boolean).join(" "), markerEnd: { type: MarkerType.ArrowClosed } } as Edge;
    });
  }), [flow, path]);
  // Mở ra ở cỡ đọc được, từ đầu luồng; luồng dài thì kéo xuống xem tiếp.
  const box = useRef<HTMLDivElement>(null);
  function begin(view: ReactFlowInstance<Block>) {
    const at = (k: string) => spots[k] ?? auto.spots[k], all = Object.keys(auto.spots), left = Math.min(...all.map((k) => at(k).x)) - 40, right = Math.max(...all.map((k) => at(k).x)) + NODE.width + 40;
    const wide = box.current?.clientWidth ?? 800, zoom = Math.min(1, Math.max(0.8, wide / (right - left))), first = at(flow.first).x + NODE.width / 2;
    void view.setViewport({ zoom, x: (right - left) * zoom <= wide ? (wide - (left + right) * zoom) / 2 : Math.max(wide - right * zoom, Math.min(-left * zoom, wide / 2 - first * zoom)), y: 70 * zoom });
  }
  return (
    <div className="canvas" ref={box} role="region" aria-label="Hình của luồng">
      <ReactFlow<Block> nodes={nodes} edges={edges} nodeTypes={TYPES} onInit={begin} minZoom={0.2} maxZoom={1.5} deleteKeyCode={null} edgesFocusable={false} preventScrolling={false} zoomOnScroll={false}
        onNodesChange={(c) => setNodes((old) => c.applyTo(old))}
        onNodeClick={(_, n) => { if (n.type !== "lane") onSelect(n.id); }}
        onNodeDragStop={(_, n) => { if (n.type !== "lane") onMove(n.id, { x: Math.round(n.position.x), y: Math.round(n.position.y) }); }}
        isValidConnection={(c) => targets(flow, c.source!).includes(c.target!)}
        onConnect={(c) => onConnect(c.source!, c.sourceHandle!, c.target!)}>
        <Background /><Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
