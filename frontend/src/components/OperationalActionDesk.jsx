import { useEffect, useState } from "react";
import { Bell, CheckCircle2, ClipboardList, Plus, RefreshCw, UserRound, Wrench } from "lucide-react";
import { useFleetRefresh } from "./useFleetRefresh";

const API = "/api";
const OPERATOR = "Demonstration operator";

function unwrap(data, key) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.[key])) return data[key];
  if (Array.isArray(data?.value)) return data.value;
  return [];
}

export default function OperationalActionDesk() {
  const [vehicles, setVehicles] = useState([]);
  const [maintenance, setMaintenance] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [form, setForm] = useState({ vehicle_id: "", maintenance_type: "", description: "", scheduled_for: "", cost: "0" });
  const [statusDrafts, setStatusDrafts] = useState({});
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function loadOperationalData() {
    try {
      setError("");
      const [vehicleResponse, maintenanceResponse, alertResponse] = await Promise.all([
        fetch(API + "/vehicles"),
        fetch(API + "/maintenance"),
        fetch(API + "/alerts?limit=20"),
      ]);
      if (!vehicleResponse.ok || !maintenanceResponse.ok || !alertResponse.ok) {
        throw new Error("Operational records could not be loaded.");
      }
      const [vehicleData, maintenanceData, alertData] = await Promise.all([
        vehicleResponse.json(),
        maintenanceResponse.json(),
        alertResponse.json(),
      ]);
      setVehicles(unwrap(vehicleData, "vehicles"));
      setMaintenance(unwrap(maintenanceData, "maintenance"));
      setAlerts(unwrap(alertData, "alerts"));
    } catch (err) {
      setError(err.message || "Operational records are unavailable.");
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadOperationalData);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    void loadOperationalData();
  }, []);

  async function postConfirmed(path, payload, confirmation, successText) {
    if (!window.confirm(confirmation)) return false;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(API + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...payload,
          manager_confirmed: true,
          performed_by: OPERATOR,
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "The requested action was rejected.");
      setNotice(successText || result.message || "Action recorded.");
      await loadOperationalData();
      window.dispatchEvent(new Event("fastfleet:refresh"));
      return true;
    } catch (err) {
      setError(err.message || "The requested action failed.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function scheduleMaintenance(event) {
    event.preventDefault();
    if (!form.vehicle_id || !form.maintenance_type.trim()) {
      setError("Select a vehicle and enter a maintenance task.");
      return;
    }
    const scheduledFor = form.scheduled_for
      ? new Date(form.scheduled_for).toISOString()
      : null;
    const saved = await postConfirmed(
      "/actions/maintenance",
      {
        vehicle_id: Number(form.vehicle_id),
        maintenance_type: form.maintenance_type.trim(),
        description: form.description.trim() || null,
        scheduled_for: scheduledFor,
        cost: Number(form.cost || 0),
      },
      "Confirm scheduling this maintenance task? The manager action will be stored in operation history.",
      "Maintenance task scheduled and recorded in operation history."
    );
    if (saved) setForm({ vehicle_id: "", maintenance_type: "", description: "", scheduled_for: "", cost: "0" });
  }

  async function assignTask(task) {
    const assignedTo = window.prompt("Assign this task to:", task.assigned_to || "");
    if (!assignedTo?.trim()) return;
    await postConfirmed(
      "/maintenance/" + task.id + "/assign",
      { assigned_to: assignedTo.trim() },
      "Confirm assigning “" + task.maintenance_type + "” to " + assignedTo.trim() + "?",
      "Maintenance task assigned."
    );
  }

  async function recordNote(task) {
    const note = window.prompt("Enter the service note to add to this task:");
    if (!note?.trim()) return;
    await postConfirmed(
      "/maintenance/" + task.id + "/notes",
      { note: note.trim() },
      "Confirm recording this service note in the maintenance history?",
      "Service note recorded."
    );
  }

  async function completeTask(task) {
    const note = window.prompt("Optional completion note:", "");
    if (note === null) return;
    await postConfirmed(
      "/maintenance/" + task.id + "/complete",
      { note: note.trim() || null },
      "Confirm marking “" + task.maintenance_type + "” complete? This will be recorded in history.",
      "Maintenance task marked complete."
    );
  }

  async function updateStatus(vehicle) {
    const status = statusDrafts[vehicle.id] || vehicle.status || "Active";
    if (status === vehicle.status) return;
    await postConfirmed(
      "/vehicles/" + vehicle.id + "/status",
      { status },
      "Confirm changing " + vehicle.vehicle_number + " status from " + (vehicle.status || "Unknown") + " to " + status + "?",
      "Vehicle status updated."
    );
  }

  async function acknowledge(alert) {
    await postConfirmed(
      "/alerts/" + alert.id + "/acknowledge",
      {},
      "Confirm acknowledging the " + alert.severity + " " + alert.alert_type + " alert for " + alert.vehicle_number + "?",
      "Alert acknowledged and recorded."
    );
  }

  const activeTasks = maintenance.filter((task) => String(task.status || "").toLowerCase() !== "completed");

  return (
    <section className="mr-panel ff-action-desk">
      <div className="mr-panel-heading">
        <div>
          <div className="mr-section-label">MANAGER CONFIRMED WORKFLOWS</div>
          <h2><ClipboardList size={19} /> Operational action desk</h2>
          <p>Every action below is saved by the backend and added to operation history.</p>
        </div>
        <button type="button" className="mr-refresh" onClick={loadOperationalData} disabled={loading || busy}>
          <RefreshCw size={14} /> Refresh actions
        </button>
      </div>

      <form className="ff-action-schedule" onSubmit={scheduleMaintenance}>
        <h3><Plus size={16} /> Schedule maintenance</h3>
        <div className="ff-action-form-grid">
          <label>Vehicle
            <select required value={form.vehicle_id} onChange={(event) => setForm({ ...form, vehicle_id: event.target.value })}>
              <option value="">Select a registered vehicle</option>
              {vehicles.map((vehicle) => <option key={vehicle.id} value={vehicle.id}>{vehicle.vehicle_number} · {vehicle.model}</option>)}
            </select>
          </label>
          <label>Task
            <input required minLength="2" maxLength="100" value={form.maintenance_type} onChange={(event) => setForm({ ...form, maintenance_type: event.target.value })} placeholder="e.g. Battery inspection" />
          </label>
          <label>Scheduled for
            <input type="datetime-local" value={form.scheduled_for} onChange={(event) => setForm({ ...form, scheduled_for: event.target.value })} />
          </label>
          <label>Estimated cost
            <input type="number" min="0" step="0.01" value={form.cost} onChange={(event) => setForm({ ...form, cost: event.target.value })} />
          </label>
          <label className="wide">Description
            <input maxLength="300" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} placeholder="Work to perform or context" />
          </label>
          <button type="submit" className="ff-action-primary" disabled={busy || !vehicles.length}>Confirm and schedule</button>
        </div>
        {!vehicles.length && !loading && <p className="ff-connected-empty">Register a vehicle before scheduling maintenance.</p>}
      </form>

      {error && <p className="ff-connected-error" role="alert">{error}</p>}
      {notice && <p className="ff-connected-success" role="status">{notice}</p>}

      <div className="ff-action-columns">
        <section className="ff-action-subpanel">
          <div className="ff-action-subheading"><h3><Wrench size={16} /> Open maintenance</h3><span>{activeTasks.length}</span></div>
          {loading ? <p className="ff-connected-empty">Loading maintenance records…</p> : !activeTasks.length ? <p className="ff-connected-empty">No open maintenance tasks.</p> : (
            <div className="ff-action-task-list">
              {activeTasks.slice(0, 8).map((task) => (
                <article className="ff-action-task" key={task.id}>
                  <div className="ff-action-task-copy">
                    <strong>{task.maintenance_type}</strong>
                    <span>{vehicles.find((vehicle) => vehicle.id === task.vehicle_id)?.vehicle_number || "Vehicle ID " + task.vehicle_id} · {task.status}</span>
                    <small>{task.assigned_to ? "Assigned to " + task.assigned_to : "Unassigned"}{task.scheduled_for ? " · " + new Date(task.scheduled_for).toLocaleString("en-IN") : ""}</small>
                    {task.description && <p>{task.description}</p>}
                  </div>
                  <div className="ff-action-buttons">
                    <button type="button" onClick={() => void assignTask(task)} disabled={busy}><UserRound size={14} /> Assign</button>
                    <button type="button" onClick={() => void recordNote(task)} disabled={busy}>Add note</button>
                    <button type="button" onClick={() => void completeTask(task)} disabled={busy}><CheckCircle2 size={14} /> Complete</button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="ff-action-subpanel">
          <div className="ff-action-subheading"><h3><Bell size={16} /> Unacknowledged alerts</h3><span>{alerts.length}</span></div>
          {!alerts.length ? <p className="ff-connected-empty">No unacknowledged telemetry alerts.</p> : (
            <div className="ff-action-task-list">
              {alerts.slice(0, 6).map((alert) => (
                <article className="ff-action-alert" key={alert.id}>
                  <div><strong>{alert.vehicle_number} · {alert.alert_type}</strong><p>{alert.message}</p><small>{alert.severity} · {alert.recorded_at ? new Date(alert.recorded_at).toLocaleString("en-IN") : "Reading time unavailable"}</small></div>
                  <button type="button" onClick={() => void acknowledge(alert)} disabled={busy}>Acknowledge</button>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="ff-action-vehicle-status">
        <div className="ff-action-subheading"><h3>Vehicle status</h3><span>{vehicles.length} registered</span></div>
        <div className="ff-action-status-list">
          {vehicles.slice(0, 10).map((vehicle) => (
            <div className="ff-action-status-row" key={vehicle.id}>
              <strong>{vehicle.vehicle_number}</strong>
              <span>{vehicle.status || "Unknown"}</span>
              <select aria-label={"New status for " + vehicle.vehicle_number} value={statusDrafts[vehicle.id] || vehicle.status || "Active"} onChange={(event) => setStatusDrafts({ ...statusDrafts, [vehicle.id]: event.target.value })}>
                {["Active", "Charging", "Idle", "Maintenance"].map((status) => <option key={status}>{status}</option>)}
              </select>
              <button type="button" onClick={() => void updateStatus(vehicle)} disabled={busy || (statusDrafts[vehicle.id] || vehicle.status) === vehicle.status}>Update</button>
            </div>
          ))}
        </div>
      </section>

      <p className="ff-action-disclaimer">This demonstration uses a confirmation prompt and backend confirmation flag. The workspace does not provide authenticated user roles; operation history records “{OPERATOR}”.</p>
    </section>
  );
}