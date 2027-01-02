import { useCallback, useEffect, useState } from "react";
import { api, type BusinessOut, type Me } from "../api";
import { Building, hueOf } from "../Art";
import { Design } from "./Design";
import { Files } from "./Files";
import { InstanceActions } from "./InstanceActions";
import { Members } from "./Members";
import { Numbers } from "./Numbers";
import { StatusBadge } from "./StatusBadge";
import { InviteAdmin } from "./InviteAdmin";
import { Timetable } from "./Timetable";
import { Trial } from "./Trial";

const POLL_MS = 2000;

export function BusinessDetail({ slug, me, onBack = () => {} }: { slug: string; me: Me; onBack?: () => void }) {
  const [b, setB] = useState<BusinessOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.getBusiness(slug).then((x) => { setB(x); setError(null); }).catch((e: Error) => setError(e.message));
  }, [slug]);

  useEffect(load, [load]);

  const working = !!b?.instance.operation;
  useEffect(() => {
    if (!working) return;
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, [working, load]);

  async function act(call: () => Promise<BusinessOut>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      setB(await call());
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="detail">
      <button className="link" onClick={onBack}>← Danh sách</button>
      {!b && !error && <p className="muted">Đang tải…</p>}
      {b && (
        <>
          <header className={`hero hue-${hueOf(b.slug)}`}><div><h1>{b.name}</h1>
          <dl className="facts">
            <dt>Tên miền con</dt><dd className="mono">{b.slug}</dd>
            <dt>Trạng thái</dt><dd><StatusBadge instance={b.instance} /></dd>
            <dt>Bản phát hành</dt><dd>{b.running_version ? `bản ${b.running_version}` : "chưa có"}</dd>
            <dt>Phiên bản phần mềm</dt>
            <dd>
              {b.instance.upgrade_available
                ? `${b.instance.bundle_version}, có bản mới ${b.instance.latest_version}`
                : b.instance.bundle_version}
            </dd>
          </dl></div><Building hue={hueOf(b.slug)} /></header>
          {b.instance.status_reason && (
            <pre className={b.instance.status === "error" ? "reason" : "reason note"}>{b.instance.status_reason}</pre>
          )}
          {working && <p className="muted">Trang tự cập nhật, có thể đóng lại trong lúc chờ.</p>}
          <InstanceActions business={b} busy={busy} act={act} />
          <Design business={b} busy={busy} act={act} />
          {b.running_version !== null && (
            <>
              <Numbers business={b} me={me} />
              <Files business={b} />
              <Timetable business={b} />
              <InviteAdmin business={b} />
            </>
          )}
          <Trial business={b} />
          <Members slug={slug} me={me} onLeft={onBack} />
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
    </main>
  );
}
