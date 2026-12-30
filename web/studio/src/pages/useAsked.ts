import { useCallback, useEffect, useState } from "react";
import type { BusinessOut } from "../api";

/** Hỏi bản chạy khi mở trang, và hỏi lại mỗi khi bản chạy vừa đổi trạng thái, phiên bản hay bản phát hành. */
export function useAsked<T>(b: BusinessOut, ask: (slug: string) => Promise<T>) {
  const [got, setGot] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { status, operation, bundle_version } = b.instance;
  /** Đọc lại mà giữ nguyên lời báo lỗi đang hiện: lời ấy nói về lần bấm vừa rồi. */
  const reload = useCallback(() => ask(b.slug).then(setGot).catch((e: Error) => setError(e.message)), [ask, b.slug]);
  useEffect(() => { setError(null); void reload(); }, [reload, status, operation, bundle_version, b.running_version]);
  return { got, setGot, error, setError, reload };
}
