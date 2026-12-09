import { useEffect, useState } from "react";
import { Bell, Check, RefreshCw } from "lucide-react";
import { useFleetRefresh } from "./useFleetRefresh";

const API = "/api";

export default function FleetAlertsPanel() {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function loadAlerts() {
    try {
      setError("");
      const response = await fetch(API + "/alerts?limit=10");
      if (!response.ok) throw new Error("Fleet alerts could not be loaded.");
      const data = await response.json();
      setAlerts(Array.isArray(data.alerts) ? data.alerts : []);
    } catch (err) {
      setError(err.message || "Fleet alert service is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  async function acknowledge(alert) {
    const confirmed = window.confirm(
      "Acknowledge " + alert.alert_type + " for " + alert.vehicle_number + "? This will be recorded in operation history."
    );
    if (!confirmed) return;

    try {
      setMessage("");
      const response = await fetch(API + "/alerts/" + alert.id + "/acknowledge", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          manager_confirmed: true,
          performed_by: "Demonstration operator",
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Alert could not be acknowledged.");
      setMessage("Alert acknowledged and added to operation history.");
      await loadAlerts();
      window.dispatchEvent(new Event("fastfleet:refresh"));
    } catch (err) {
      setError(err.message || "Alert acknowledgement failed.");
    }
  }

  useFleetRefresh(loadAlerts);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    void loadAlerts();
  }, []);

  return (
    <section className="ff-alert-card ff-connected-alerts">
      <div className="ff-connected-heading">
        <div>
          <span className="ff-card-eyebrow">CURRENT DATABASE ALERTS</span>
          <h2><Bell size={17} /> Fleet alerts</h2>
        </div>
        <button type="button" aria-label="Refresh fleet alerts" onClick={loadAlerts}>
          <RefreshCw size={15} />
        </button>
      </div>

      {loading && !alerts.length ? (
        <p className="ff-connected-empty">Checking persisted telemetry alerts…</p>
      ) : error ? (
        <p className="ff-connected-error">{error}</p>
      ) : !alerts.length ? (
        <p className="ff-connected-empty">No unacknowledged battery alerts are present in the database.</p>
      ) : (
        <div className="ff-live-alert-list">
          {alerts.slice(0, 4).map((alert) => (
            <article className="ff-live-alert" key={alert.id}>
              <div>
                <span className={"ff-alert-severity " + String(alert.severity).toLowerCase()}>
                  {alert.severity}
                </span>
                <strong>{alert.vehicle_number} · {alert.alert_type}</strong>
                <p>{alert.message}</p>
                <small>
                  {alert.recorded_at
                    ? "Reading " + new Date(alert.recorded_at).toLocaleString("en-IN")
                    : "Reading time unavailable"}
                </small>
              </div>
              <button type="button" onClick={() => acknowledge(alert)}>
                <Check size={14} /> Acknowledge
              </button>
            </article>
          ))}
        </div>
      )}

      {message && <p className="ff-connected-success">{message}</p>}
      <p className="ff-alert-disclaimer">
        Alerts reflect stored telemetry. Synthetic readings are demonstrations, not physical hardware signals.
      </p>
    </section>
  );
}
