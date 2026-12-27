import type { InstanceOut } from "../api";
import { instanceLabel } from "../status";

export function StatusBadge({ instance }: { instance: InstanceOut }) {
  return <span className={`badge badge-${instance.operation ? "busy" : instance.status}`}>{instanceLabel(instance)}</span>;
}
