import { useEffect, useId, useState, type FormEvent } from "react";
import { api, type BusinessOut, type TrialField, type TrialOffer, type TrialResult } from "../api";
import { clock } from "../format";

const UNIT: Partial<Record<TrialField["type"], string>> = { percent: " (%)", money: " (đồng)" };
const ENDED: Record<TrialResult["status"], string> = {
  done: "Hoàn tất", stopped: "Dừng lại", cancelled: "Không chạy tới cuối được, đã hủy",
};

/** Chạy một đơn từ đầu tới cuối trên bản chạy thật, bằng người và hàng thử. */
export function Trial({ business: b }: { business: BusinessOut }) {
  const title = useId();
  const [offer, setOffer] = useState<TrialOffer | null>(null);
  const [chosen, setChosen] = useState("");
  const [values, setValues] = useState<Record<string, string | boolean>>({});
  const [customer, setCustomer] = useState("");
  const [result, setResult] = useState<TrialResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { status, operation, bundle_version } = b.instance;

  useEffect(() => {
    setResult(null);
    api.trialOffer(b.slug).then((x) => { setOffer(x); setError(null); }).catch((e: Error) => setError(e.message));
  }, [b.slug, status, operation, bundle_version, b.running_version]);

  const flow = offer?.flows.find((f) => f.workflow_id === chosen) ?? offer?.flows[0];

  async function run(e: FormEvent) {
    e.preventDefault();
    if (!flow || busy) return;
    const given = flow.fields.flatMap(({ name, type }): [string, number | boolean][] => {
      const v = values[name];
      if (type === "boolean") return [[name, v === true]];
      return v ? [[name, Number(v)]] : [];
    });
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.runTrial(b.slug, flow.workflow_id, Object.fromEntries(given), customer.trim() || undefined));
    } catch (x) {
      setError((x as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="stack section" aria-labelledby={title}>
      <h2 id={title}>Chạy thử</h2>
      {offer && !offer.available && <p className="muted">{offer.reason}</p>}
      {offer?.available && flow && (
        <>
          <p className="muted">Dữ liệu thử, không phải của khách. Hệ thống bấm duyệt hộ để đơn đi tới cuối.</p>
          <form className="stack" onSubmit={run}>
            {offer.flows.length > 1 && (
              <label className="field"><span>Luồng</span>
                <select value={flow.workflow_id} onChange={(e) => { setChosen(e.target.value); setValues({}); setResult(null); }}>
                  {offer.flows.map((f) => <option key={f.workflow_id} value={f.workflow_id}>{f.name}</option>)}
                </select>
              </label>
            )}
            {offer.flows.length === 1 && <p>{flow.name}</p>}
            {flow.fields.map((f) => f.type === "boolean" ? (
              <label key={f.name} className="check">
                <input type="checkbox" checked={values[f.name] === true}
                  onChange={(e) => setValues({ ...values, [f.name]: e.target.checked })} />
                {f.label}
              </label>
            ) : (
              <label key={f.name} className="field"><span>{f.label}{UNIT[f.type]}</span>
                <input type="number" required={f.required} step={f.type === "money" ? 1 : "any"}
                  min={f.type === "percent" ? 0 : undefined} max={f.type === "percent" ? 100 : undefined}
                  value={String(values[f.name] ?? "")} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })} />
              </label>
            ))}
            {offer.customer_from_file && (
              <label className="field"><span>Mã khách trong file công nợ</span>
                <input required maxLength={100} value={customer} onChange={(e) => setCustomer(e.target.value)} />
                <span className="muted small">Khách thử không có trong file nên đơn của họ sẽ bị quy tắc nợ chặn.</span>
              </label>
            )}
            <div className="row">
              <button type="submit" className="primary" disabled={busy}>Chạy thử</button>
              {busy && <span className="muted">Đang chạy, thường mất vài giây…</span>}
            </div>
          </form>
        </>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {result && (
        <div className="stack">
          <h3>{ENDED[result.status]}</h3>
          <ol className="story">
            {result.lines.map((x, i) => (
              <li key={i}><time dateTime={x.at}>{clock(x.at)}</time><span>{x.step ? `${x.step}: ` : ""}{x.text}</span></li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
