import { useEffect, useState } from "react";
import { api, type Counts } from "./api";

const CHANGED = "workspace:work-changed";
const EVERY = 60_000;

/** Vừa làm xong một việc: các con số ở menu phải hỏi lại. */
export const changed = () => window.dispatchEvent(new Event(CHANGED));

/** Số việc đang chờ mình. Hỏi lại mỗi phút khi trang đang mở, và ngay khi vừa làm xong một việc. */
export function useCounts(): Counts | null {
  const [counts, setCounts] = useState<Counts | null>(null);
  useEffect(() => {
    let current = true;
    const ask = () => { if (!document.hidden) api.counts().then((c) => { if (current) setCounts(c); }).catch(() => undefined); };
    ask();
    const t = setInterval(ask, EVERY);
    window.addEventListener(CHANGED, ask);
    document.addEventListener("visibilitychange", ask);
    return () => { current = false; clearInterval(t); window.removeEventListener(CHANGED, ask); document.removeEventListener("visibilitychange", ask); };
  }, []);
  return counts;
}
