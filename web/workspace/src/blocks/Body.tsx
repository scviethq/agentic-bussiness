import type { ReactNode } from "react";
import type { BlockData, BlockSpec, Row } from "../api";
import { Board } from "./Board";
import { Calendar } from "./Calendar";
import { Chart } from "./Chart";
import { Compare, RecordCard } from "./Compare";
import { DataTable } from "./DataTable";
import { Gantt, type Drag } from "./Gantt";
import { Metric } from "./Metric";

/** Phần số liệu của một khối. Studio dùng lại đúng phần này để xem trước, nên không được gọi API ở đây. */
export function Body({ spec, data, range, actions, drag }: { spec: BlockSpec; data: Pick<BlockData, "rows" | "more">; range?: [string, string]; actions?: (row: Row) => ReactNode; drag?: Drag }) {
  const { show, kind } = spec, { rows, more } = data;
  if (kind === "metric") return <Metric show={show} row={rows[0] ?? {}} />;
  if (kind === "calendar") return <Calendar show={show} rows={rows} range={range} actions={actions} />;
  if (!rows.length) return <p className="muted">Không có dòng nào.</p>;
  if (kind === "chart") return <Chart show={show} rows={rows} />;
  if (kind === "compare") return <Compare show={show} rows={rows} more={more} />;
  if (kind === "gantt") return <Gantt show={show} rows={rows} range={range} actions={actions} drag={drag} />;
  if (kind === "board") return <Board show={show} rows={rows} actions={actions} />;
  if (kind === "record") return <RecordCard show={show} row={rows[0]} />;
  return <DataTable show={show} rows={rows} more={more} actions={actions} />;
}
