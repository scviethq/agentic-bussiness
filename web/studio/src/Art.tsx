import type { ReactNode } from "react";

/* Hình khối 3D vẽ bằng SVG, tô theo ba mặt sáng, vừa, tối. Không tải ảnh, không dùng WebGL. */

type Tone = readonly [top: string, left: string, right: string];
const TONE = {
  teal: ["#8fe3d0", "#45bda7", "#26917f"], mint: ["#dcf7ee", "#b4e6d6", "#8fcfbc"], peach: ["#ffd0b0", "#fba777", "#e38552"],
  sky: ["#b9dcff", "#82b9f5", "#5a95d8"], lilac: ["#d9cdfb", "#b3a0ef", "#8f79d6"], butter: ["#ffe995", "#fbcf4f", "#e0ac2b"],
  rose: ["#ffc6cf", "#f795a5", "#dc7082"], snow: ["#ffffff", "#e9f1f4", "#cddbe1"], ink: ["#47706c", "#2c514d", "#1b3b38"],
} as const satisfies Record<string, Tone>;
export type Hue = keyof typeof TONE;

const at = (x: number, y: number, z: number): [number, number] => [60 + (x - y) * 8.66, 62 + (x + y) * 5 - z * 10];
const pts = (...p: [number, number, number][]) => p.map((q) => at(...q).map((n) => n.toFixed(1)).join(",")).join(" ");
const Face = ({ p, fill }: { p: string; fill: string }) => <polygon points={p} fill={fill} stroke={fill} strokeWidth={4.5} strokeLinejoin="round" />;

/** Khối hộp: góc sau ở (x, y, z), rộng w theo x, sâu d theo y, cao h. */
function Box({ x, y, z = 0, w, d, h, hue }: { x: number; y: number; z?: number; w: number; d: number; h: number; hue: Hue }) {
  const [a, b] = [x + w, y + d], t = z + h, [top, left, right] = TONE[hue];
  return (
    <>
      <Face p={pts([x, b, z], [a, b, z], [a, b, t], [x, b, t])} fill={left} />
      <Face p={pts([a, y, z], [a, b, z], [a, b, t], [a, y, t])} fill={right} />
      <Face p={pts([x, y, t], [a, y, t], [a, b, t], [x, b, t])} fill={top} />
    </>
  );
}
/** Miếng dán lên mặt trái (y cố định), mặt phải (x cố định) hoặc mặt trên (z cố định). */
const OnLeft = ({ x, y, z, w, h, fill }: { x: number; y: number; z: number; w: number; h: number; fill: string }) => <polygon points={pts([x, y, z], [x + w, y, z], [x + w, y, z + h], [x, y, z + h])} fill={fill} />;
const OnRight = ({ x, y, z, d, h, fill }: { x: number; y: number; z: number; d: number; h: number; fill: string }) => <polygon points={pts([x, y, z], [x, y + d, z], [x, y + d, z + h], [x, y, z + h])} fill={fill} />;
const OnTop = ({ x, y, z, w, d, fill }: { x: number; y: number; z: number; w: number; d: number; fill: string }) => <polygon points={pts([x, y, z], [x + w, y, z], [x + w, y + d, z], [x, y + d, z])} fill={fill} />;

function Ball({ x, y, z, r, hue }: { x: number; y: number; z: number; r: number; hue: Hue }) {
  const [cx, cy] = at(x, y, z), [top, left, right] = TONE[hue];
  return (
    <>
      <circle cx={cx} cy={cy} r={r} fill={left} />
      <path d={`M${cx - r * 0.5} ${cy + r * 0.866}A${r} ${r} 0 0 0 ${cx + r * 0.866} ${cy - r * 0.5}A${r * 1.25} ${r * 1.25} 0 0 1 ${cx - r * 0.5} ${cy + r * 0.866}Z`} fill={right} />
      <ellipse cx={cx - r * 0.32} cy={cy - r * 0.38} rx={r * 0.34} ry={r * 0.24} fill={top} transform={`rotate(-35 ${cx - r * 0.32} ${cy - r * 0.38})`} />
    </>
  );
}
/** Trụ đứng, tâm đáy ở (x, y, z), bán kính r và cao h tính bằng điểm ảnh. */
function Drum({ x, y, z = 0, r, h, hue }: { x: number; y: number; z?: number; r: number; h: number; hue: Hue }) {
  const [cx, cy] = at(x, y, z), [top, left, right] = TONE[hue], ry = r * 0.55;
  return (
    <>
      <path d={`M${cx - r} ${cy - h}V${cy}A${r} ${ry} 0 0 0 ${cx + r} ${cy}V${cy - h}Z`} fill={left} />
      <path d={`M${cx + r * 0.25} ${cy - h}V${cy + ry * 0.968}A${r} ${ry} 0 0 0 ${cx + r} ${cy}V${cy - h}Z`} fill={right} />
      <ellipse cx={cx} cy={cy - h} rx={r} ry={ry} fill={top} />
    </>
  );
}
const Person = ({ x, y, hue }: { x: number; y: number; hue: Hue }) => <><Drum x={x} y={y} r={13} h={20} hue={hue} /><Ball x={x} y={y} z={3.2} r={12} hue="peach" /></>;

const windows = (light: string, dark: string) => [0.7, 2.3, 3.9].flatMap((z) => [
  <OnLeft key={`a${z}`} x={-1.4} y={2} z={z} w={1} h={0.9} fill={light} />, <OnLeft key={`b${z}`} x={0.4} y={2} z={z} w={1} h={0.9} fill={light} />,
  <OnRight key={`c${z}`} x={2} y={-1.4} z={z} d={1} h={0.9} fill={dark} />, <OnRight key={`d${z}`} x={2} y={0.4} z={z} d={1} h={0.9} fill={dark} />]);
const building = (hue: Hue) => <><Box x={-3} y={-3} z={-0.6} w={6} d={6} h={0.6} hue="mint" /><Box x={-2} y={-2} w={4} d={4} h={5.4} hue={hue} />{windows("#fff", "#fff6d6")}<Box x={-1} y={-1} z={5.4} w={2} d={2} h={0.7} hue="snow" /></>;

const SCENES = {
  "to-chuc": <>
    <Box x={-3.4} y={-3.4} z={-0.6} w={6.8} d={6.8} h={0.6} hue="mint" />
    <Box x={-2.8} y={-2.8} w={3} d={3} h={5.6} hue="teal" /><OnLeft x={-2.3} y={0.2} z={3.6} w={0.8} h={0.9} fill="#fff" /><OnLeft x={-1} y={0.2} z={3.6} w={0.8} h={0.9} fill="#fff" />
    <Box x={0.6} y={-2.6} w={2.2} d={2.4} h={3.2} hue="peach" /><OnRight x={2.8} y={-2} z={1.7} d={1.1} h={0.8} fill="#fff6d6" />
    <Box x={-2.6} y={0.7} w={2.4} d={2.2} h={2.2} hue="sky" /><OnLeft x={-2} y={2.9} z={0.8} w={1.1} h={0.8} fill="#fff" />
    <Box x={0.9} y={0.9} w={1.8} d={1.8} h={1.3} hue="butter" /></>,
  "phan-mem": <>
    <Box x={-3} y={-3} z={-0.4} w={6} d={6} h={1.5} hue="lilac" /><OnLeft x={-2.3} y={3} z={0.1} w={2.2} h={0.5} fill="#fff" /><OnRight x={3} y={1.6} z={0.1} d={0.7} h={0.5} fill="#ffe995" />
    <Box x={-3} y={-3} z={1.7} w={6} d={6} h={1.5} hue="sky" /><OnLeft x={-2.3} y={3} z={2.2} w={2.2} h={0.5} fill="#fff" /><OnRight x={3} y={1.6} z={2.2} d={0.7} h={0.5} fill="#8fe3d0" />
    <Box x={-3} y={-3} z={3.8} w={6} d={6} h={1.5} hue="teal" /><OnLeft x={-2.3} y={3} z={4.3} w={2.2} h={0.5} fill="#fff" /><OnRight x={3} y={1.6} z={4.3} d={0.7} h={0.5} fill="#ffe995" /></>,
  "ket-noi": <>
    <Box x={-4} y={-1.5} w={3} d={3} h={3} hue="peach" />
    <Box x={-1} y={-0.9} z={0.9} w={0.9} d={0.5} h={0.5} hue="snow" /><Box x={-1} y={0.4} z={0.9} w={0.9} d={0.5} h={0.5} hue="snow" />
    <Box x={1} y={-1.5} w={3} d={3} h={3} hue="teal" /><OnTop x={1.9} y={-0.6} z={3} w={1.2} d={1.2} fill="#fff" />
    <OnTop x={-3.1} y={-0.6} z={3} w={1.2} d={1.2} fill="#fff" /></>,
  "du-lieu-ai": <>
    <path d="M44 32V4a16 16 0 0 1 32 0v28" fill="none" stroke="#a9bdc6" strokeWidth={10} /><path d="M42 30V4a16 16 0 0 1 21-15" fill="none" stroke="#e9f1f4" strokeWidth={4} strokeLinecap="round" />
    <Box x={-2.4} y={-2.4} w={4.8} d={4.8} h={3.6} hue="butter" />
    <OnLeft x={-0.5} y={2.4} z={1.1} w={1} h={1.9} fill="#1b3b38" /><OnRight x={2.4} y={-0.5} z={1.1} d={1} h={1.9} fill="#fff6d6" /></>,
  "vai-tro": <><Box x={-3.4} y={-3.4} z={-0.6} w={6.8} d={6.8} h={0.6} hue="mint" /><Person x={0} y={-2} hue="lilac" /><Person x={-1.9} y={0.4} hue="sky" /><Person x={1.6} y={1} hue="teal" /></>,
  "quy-tac": <>
    <Box x={-3.2} y={-3.2} z={-0.5} w={6.4} d={6.4} h={0.8} hue="teal" />
    <Box x={-2.7} y={-2.7} z={0.3} w={5.4} d={5.4} h={0.5} hue="snow" />
    {[-1.9, -0.3, 1.3].map((y, i) => <g key={y}><Box x={-2.1} y={y} z={0.8} w={1} d={1} h={0.9} hue={(["peach", "butter", "rose"] as const)[i]} /><OnTop x={-0.5} y={y + 0.25} z={0.8} w={2.6} d={0.5} fill="#8fcfbc" /></g>)}</>,
  "luong": <>
    <Box x={-4} y={-1.2} w={2.4} d={2.4} h={4.2} hue="peach" /><Box x={-1.2} y={-1.2} w={2.4} d={2.4} h={2.7} hue="butter" /><Box x={1.6} y={-1.2} w={2.4} d={2.4} h={1.2} hue="teal" />
    <Ball x={-2.8} y={0} z={5.1} r={8} hue="lilac" /></>,
  "man-hinh": <>
    <Box x={-1.8} y={-1.8} z={-0.4} w={3.6} d={3} h={0.5} hue="mint" /><Box x={-0.5} y={-0.8} w={1} d={0.6} h={1.3} hue="snow" />
    <Box x={-3.4} y={-0.8} z={1.3} w={6.8} d={0.8} h={4.6} hue="ink" /><OnLeft x={-3} y={0} z={1.75} w={6} h={3.7} fill="#eafaf5" />
    <OnLeft x={-2.6} y={0} z={4.3} w={2.6} h={0.6} fill="#45bda7" /><OnLeft x={-2.6} y={0} z={2.2} w={1.5} h={1.7} fill="#fba777" /><OnLeft x={-0.8} y={0} z={2.2} w={1.5} h={1.7} fill="#fbcf4f" /><OnLeft x={1} y={0} z={2.2} w={1.5} h={1.7} fill="#82b9f5" /></>,
  "mau": <>
    <Box x={-3} y={-2.6} z={-0.4} w={5} d={5.6} h={0.7} hue="sky" /><Box x={-2} y={-3} z={1.7} w={5} d={5.6} h={0.7} hue="butter" />
    <OnTop x={-1.3} y={-2.2} z={2.4} w={3.4} d={0.6} fill="#fff" /><OnTop x={-1.3} y={-0.8} z={2.4} w={3.4} d={0.6} fill="#fff" /><OnTop x={-1.3} y={0.6} z={2.4} w={2} d={0.6} fill="#fff" /></>,
  "van-hanh": <>
    <Box x={-2.6} y={-2.6} z={-0.5} w={5.2} d={5.2} h={0.7} hue="mint" />
    <Box x={-1.5} y={-1.5} z={0.2} w={3} d={3} h={6.6} hue="ink" />
    <Ball x={0.6} y={2.1} z={5.9} r={6.6} hue="rose" /><Ball x={0.6} y={2.1} z={3.9} r={6.6} hue="butter" /><Ball x={0.6} y={2.1} z={1.9} r={6.6} hue="teal" /></>,
  robot: <>
    <Box x={-1.7} y={-1.7} z={-0.9} w={3.4} d={3.4} h={2.1} hue="snow" /><OnLeft x={-0.8} y={1.7} z={-0.3} w={1.5} h={0.8} fill="#fbcf4f" />
    <Box x={-2.6} y={-2.6} z={1.5} w={5.2} d={5.2} h={3.7} hue="teal" />
    <OnLeft x={-2.1} y={2.6} z={2.1} w={4.3} h={2.4} fill="#173a36" />
    <OnLeft x={-1.4} y={2.6} z={2.9} w={0.8} h={1} fill="#9ff3df" /><OnLeft x={0.6} y={2.6} z={2.9} w={0.8} h={1} fill="#9ff3df" />
    <OnRight x={2.6} y={-0.8} z={2.6} d={1.6} h={1.5} fill="#ffd0b0" />
    <Box x={-0.2} y={-0.2} z={5.2} w={0.4} d={0.4} h={0.9} hue="snow" /><Ball x={0} y={0} z={6.5} r={5} hue="peach" /></>,
} satisfies Record<string, ReactNode>;
export type Scene = keyof typeof SCENES;

/** Khung nhìn vừa khít từng hình, để hình nào cũng nằm giữa. */
const VIEW: Record<Scene, string> = {
  "to-chuc": "-7 -27 134 134", "phan-mem": "-3 -26 127 127", "ket-noi": "7 -6 106 106", "du-lieu-ai": "-1 -24 122 122", "vai-tro": "-4 -9 128 128",
  "quy-tac": "0 2 121 121", "luong": "6 -16 109 109", "man-hinh": "9 -23 109 109", "mau": "3 -5 114 114", "van-hanh": "-1 -24 122 122", robot: "3 -21 114 114",
};

/** Hình trang trí, trình đọc màn hình bỏ qua. */
export const Art = ({ scene, className = "art" }: { scene: Scene; className?: string }) => <svg className={className} viewBox={VIEW[scene]} aria-hidden="true" focusable="false">{SCENES[scene]}</svg>;

const BLOCKS: Hue[] = ["teal", "peach", "sky", "lilac", "butter", "rose"];
/** Mỗi doanh nghiệp giữ một màu, tính từ tên miền con nên không đổi khi danh sách đổi. */
export const hueOf = (slug: string): Hue => BLOCKS[[...slug].reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 7) % BLOCKS.length];
export const Building = ({ hue, className = "art" }: { hue: Hue; className?: string }) => <svg className={className} viewBox="0 -17 120 120" aria-hidden="true" focusable="false">{building(hue)}</svg>;
export const SCENE_KEYS = Object.keys(SCENES) as Scene[];
