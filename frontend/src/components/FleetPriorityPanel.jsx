import { useEffect, useState } from "react";
import { AlertTriangle, ArrowUpRight, RefreshCw } from "lucide-react";
import { useFleetRefresh } from "./useFleetRefresh";

const API = "/api";

function labelForRisk(item) {
  if (item.risk_probability === null || item.risk_probability === undefined) {
    return "Risk unavailable";
  }
  return "Model estimate " + (Number(item.risk_probability) * 100).toFixed(1) + "%";
}

export default function FleetPriorityPanel({ onOpenMaintenance }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadPriority() {
    try {
      setError("");
      const response = await fetch(API + "/fleet/priority");
      if (!response.ok) throw new Error("Fleet priority data could not be loaded.");
      const data = await response.json();
      setItems(Array.isArray(data.priority_items) ? data.priority_items : []);
    } catch (err) {
      setError(err.message || "Fleet priority service is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadPriority);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    void loadPriority();
  }, []);

  return (
    <section className="ff-priority-panel">
      <div className="ff-connected-heading">
        <div>
          <span className="ff-card-eyebrow">FLEET PRIORITY / RULE-BASED TRIAGE</span>
          <h2>Vehicles needing attention</h2>
        </div>
        <button type="button" aria-label="Refresh fleet priority" onClick={loadPriority}>
          <RefreshCw size={15} />
        </button>
      </div>

      {loading && !items.length ? (
        <p className="ff-connected-empty">Loading current fleet risk signals…</p>
      ) : error ? (
        <p className="ff-connected-error">{error}</p>
      ) : !items.length ? (
        <p className="ff-connected-empty">No vehicles are registered yet.</p>
      ) : (
        <div className="ff-priority-list">
          {items.slice(0, 4).map((item) => (
            <article className="ff-priority-row" key={item.vehicle_id}>
              <div className="ff-priority-rank">{item.priority_rank}</div>
              <div className="ff-priority-copy">
                <div className="ff-priority-topline">
                  <strong>{item.vehicle_number}</strong>
                  <span className={"ff-urgency " + String(item.urgency).toLowerCase()}>
                    {item.urgency}
                  </span>
                </div>
                <small>
                  {labelForRisk(item)}
                  {item.anomaly_score !== null && item.anomaly_score !== undefined
                    ? " · anomaly score " + Number(item.anomaly_score).toFixed(1) + "/100"
                    : ""}
                  {" · "}
                  {item.telemetry_freshness?.state || "freshness unavailable"} telemetry
                </small>
                <p>{item.reasons?.slice(0, 2).join(" ")}</p>
                <div className="ff-priority-action">
                  <AlertTriangle size={14} />
                  <span>{item.recommended_action}</span>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      <div className="ff-priority-foot">
        <span>
          Ordinal triage only; no composite score. Random Forest estimates use synthetic training data, and anomaly scores are not probabilities.
        </span>
        <button type="button" onClick={onOpenMaintenance}>
          Review maintenance <ArrowUpRight size={14} />
        </button>
      </div>
    </section>
  );
}
