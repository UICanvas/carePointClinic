import { FLAG_LABEL, formatDateTime } from "../format";
import type { Observation } from "../types";

export function ObservationTable({ observations }: { observations: Observation[] }) {
  if (observations.length === 0) return <p className="muted">No results recorded yet.</p>;
  return (
    <div className="table-wrap">
      <table>
        <caption className="sr-only">Results</caption>
        <thead><tr><th>Date</th><th>Measurement</th><th>Value</th><th>Status</th></tr></thead>
        <tbody>
          {observations.map((o) => {
            const label = FLAG_LABEL[o.flag];
            return (
              <tr key={o.id} className={o.critical ? "row-critical" : undefined}>
                <td>{formatDateTime(o.effective_at)}</td>
                <td>{o.display}</td>
                <td>{o.value} {o.unit}</td>
                <td><span className={`badge flag-${o.flag}`}><span aria-hidden="true">{label.symbol}</span> {label.text}</span></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
