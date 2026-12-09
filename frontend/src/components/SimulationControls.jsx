import { useCallback, useEffect, useState } from "react";
import { Activity, Play, RefreshCw, Save, Square } from "lucide-react";

const API = "/api";

export default function SimulationControls() {
  const [status, setStatus] = useState(null);
  const [intervalSeconds, setIntervalSeconds] = useState(60);
  const [intervalDirty, setIntervalDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const loadStatus = useCallback(async () => {
    try {
      const response = await fetch(API + "/simulation/status");
      if (!response.ok) throw new Error("Simulator status is unavailable.");
      const data = await response.json();
      setStatus(data);
      if (!intervalDirty) setIntervalSeconds(Number(data.interval_seconds) || 60);
      setError("");
    } catch (err) {
      setError(err.message || "Could not read simulator status.");
    }
  }, [intervalDirty]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial status comes from the simulator API.
    void loadStatus();
    const timer = window.setInterval(() => void loadStatus(), 5000);
    return () => window.clearInterval(timer);
  }, [loadStatus]);

  async function sendAction(path, options = {}) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await fetch(API + path, options);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || data.message || "Simulator action failed.");
      setMessage(data.message || "Simulator updated.");
      await loadStatus();
      window.dispatchEvent(new Event("fastfleet:refresh"));
      return true;
    } catch (err) {
      setError(err.message || "Simulator action failed.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveInterval(event) {
    event.preventDefault();
    const saved = await sendAction("/simulation/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ interval_seconds: Number(intervalSeconds) }),
    });
    if (saved) setIntervalDirty(false);
  }

  async function toggleSimulation() {
    const start = !status?.enabled;
    const confirmed = window.confirm(
      start
        ? "Start generating synthetic demonstration telemetry for registered vehicles?"
        : "Stop synthetic telemetry generation?"
    );
    if (!confirmed) return;
    await sendAction(start ? "/simulation/start" : "/simulation/stop", {
      method: "POST",
    });
  }

  async function generateOnce() {
    const confirmed = window.confirm(
      "Generate and store one synthetic telemetry reading for every registered vehicle?"
    );
    if (!confirmed) return;
    await sendAction("/battery/simulate", { method: "POST" });
  }

  return (
    <section className="ff-simulation-panel">
      <div className="ff-connected-heading">
        <div>
          <span className="ff-card-eyebrow">SYNTHETIC TELEMETRY / POSTGRESQL</span>
          <h2><Activity size={17} /> Fleet simulator</h2>
        </div>
        <span className={"ff-simulator-state " + (status?.enabled ? "running" : "stopped")}>
          {status?.enabled ? "Running" : "Stopped"}
        </span>
      </div>

      <p className="ff-simulation-description">
        Generates clearly labelled demonstration battery readings and stores them with vehicle IDs and timestamps. No physical hardware is connected.
      </p>

      <form className="ff-simulation-controls" onSubmit={saveInterval}>
        <label>
          Interval
          <span>
            <input
              type="number"
              min="5"
              max="3600"
              step="1"
              value={intervalSeconds}
              onChange={(event) => {
                setIntervalSeconds(event.target.value);
                setIntervalDirty(true);
              }}
              aria-label="Simulation interval in seconds"
            />
            sec
          </span>
        </label>
        <button type="submit" disabled={busy}>
          <Save size={14} /> Save interval
        </button>
        <button type="button" className="primary" onClick={toggleSimulation} disabled={busy || !status}>
          {status?.enabled ? <Square size={14} /> : <Play size={14} />}
          {status?.enabled ? "Stop" : "Start"}
        </button>
        <button type="button" onClick={generateOnce} disabled={busy}>
          <RefreshCw size={14} /> Generate once
        </button>
      </form>

      <div className="ff-simulation-metadata">
        <span>{status?.registered_vehicles ?? "?"} registered vehicles</span>
        <span>{status?.vehicles_with_fresh_telemetry ?? "?"} with fresh telemetry</span>
        <span>{status?.run_count ?? 0} completed cycles</span>
        <span>Last run: {status?.last_run_at ? new Date(status.last_run_at).toLocaleString("en-IN") : "Not run"}</span>
      </div>

      {status?.last_error && <p className="ff-connected-error">{status.last_error}</p>}
      {error && <p className="ff-connected-error">{error}</p>}
      {message && <p className="ff-connected-success">{message}</p>}
      <p className="ff-simulation-disclaimer">
        Synthetic demonstration data only; readings are not measurements from physical EVs.
      </p>
    </section>
  );
}
