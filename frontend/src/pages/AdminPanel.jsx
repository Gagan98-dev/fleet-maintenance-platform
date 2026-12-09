import { useCallback, useEffect, useState } from "react";
import { Activity, Clipboard, RefreshCw, ShieldCheck, Users, Wrench } from "lucide-react";
import "./AdminPanel.css";

const tabs = ["Overview", "Users", "Role permissions", "Audit log", "System settings", "Fleet administration"];
const statuses = ["Active", "Charging", "Idle", "Maintenance"];
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "Request failed.");
  return body;
}
const date = (value) => value ? new Date(value).toLocaleString() : "—";
const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export default function AdminPanel({ authUser }) {
  const [tab, setTab] = useState("Overview");
  const [data, setData] = useState({ overview: null, users: [], roles: [], audit: [], system: null, vehicles: [], drivers: [], stations: [] });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [reset, setReset] = useState(null);
  const [userForm, setUserForm] = useState({ email: "", full_name: "", role: "Operator", password: "" });
  const [vehicleForm, setVehicleForm] = useState({ vehicle_number: "", model: "", vehicle_type: "Car" });
  const [driverForm, setDriverForm] = useState({ name: "", phone: "" });
  const [driverEdits, setDriverEdits] = useState({});
  const [stationForm, setStationForm] = useState({ station_code: "", location: "", charger_type: "DC Fast Charger", power_kw: 60 });

  const refresh = useCallback(async () => {
    setError("");
    try {
      const paths = ["/api/admin/overview", "/api/admin/users", "/api/admin/roles", "/api/admin/audit-logs?limit=100", "/api/admin/system", "/api/vehicles", "/api/drivers", "/api/charging/stations"];
      const result = await Promise.all(paths.map((path) => api(path)));
      setData({ overview: result[0], users: result[1].items || [], roles: result[2].roles || [], audit: result[3].items || [], system: result[4], vehicles: result[5] || [], drivers: result[6] || [], stations: result[7] || [] });
      setDriverEdits(Object.fromEntries((result[6] || []).map((driver) => [driver.id, { name: driver.name, phone: driver.phone || "" }])));
    } catch (e) { setError(e.message); }
  }, []);
  useEffect(() => { void refresh(); }, [refresh]);

  async function change(action, success) {
    setBusy(true); setError(""); setNotice("");
    try { const result = await action(); setNotice(success || result?.message || "Saved."); await refresh(); return result; }
    catch (e) { setError(e.message); return null; }
    finally { setBusy(false); }
  }
  const submitUser = async (event) => {
    event.preventDefault();
    const result = await change(() => api("/api/admin/users", json("POST", userForm)), "Account created. The user must change the initial password.");
    if (result) setUserForm({ email: "", full_name: "", role: "Operator", password: "" });
  };
  const updateUser = (user, body) => change(() => api("/api/admin/users/" + user.id, json("PUT", body)), "Account updated.");
  const issueReset = async (user) => {
    const result = await change(() => api("/api/admin/users/" + user.id + "/password-reset", { method: "POST" }), "");
    if (result) { setReset({ token: result.reset_token, email: user.email, expires: result.expires_at }); setNotice(result.message); }
  };
  const submitVehicle = async (event) => {
    event.preventDefault();
    const result = await change(() => api("/api/vehicles", json("POST", vehicleForm)), "Vehicle registered.");
    if (result) setVehicleForm({ vehicle_number: "", model: "", vehicle_type: "Car" });
  };
  const submitDriver = async (event) => {
    event.preventDefault();
    const result = await change(() => api("/api/drivers", json("POST", { ...driverForm, status: "Available" })), "Driver registered.");
    if (result) setDriverForm({ name: "", phone: "" });
  };
  const saveDriver = (driver) => change(
    () => api("/api/drivers/" + driver.id, json("PUT", driverEdits[driver.id])),
    "Driver record updated.",
  );
  const submitStation = async (event) => {
    event.preventDefault();
    const result = await change(() => api("/api/charging/stations", json("POST", stationForm)), "Charging station created.");
    if (result) setStationForm({ station_code: "", location: "", charger_type: "DC Fast Charger", power_kw: 60 });
  };
  const updateSimulator = (body, success) => change(() => api("/api/admin/simulator", json("PUT", body)), success);

  if (authUser?.role !== "Admin") return <section className="ff-admin"><article className="ff-admin-card"><h2>Administrator access required</h2><p>Your account is not authorized to view this panel.</p></article></section>;

  const o = data.overview;
  return <section className="ff-admin">
    <header className="ff-admin-heading"><div><small>WORKSPACE ADMINISTRATION</small><h1>Administration</h1><p>Account and fleet controls enforced by the backend.</p></div><button className="ff-admin-button secondary" onClick={() => void refresh()} disabled={busy}><RefreshCw size={15}/> Refresh</button></header>
    <nav className="ff-admin-tabs" aria-label="Administration sections">{tabs.map((name) => <button key={name} className={tab === name ? "selected" : ""} onClick={() => setTab(name)}>{name}</button>)}</nav>
    {error && <p className="ff-admin-message error" role="alert">{error}</p>}
    {notice && <p className="ff-admin-message success" role="status">{notice}</p>}

    {tab === "Overview" && <div className="ff-admin-grid">
      <article className="ff-admin-card wide"><h2><ShieldCheck/> Workspace summary</h2><p>Counts from current backend records. Telemetry and predictive outputs are synthetic demonstration data.</p>
        <div className="ff-admin-stats">{[
          ["Accounts", o?.users.total], ["Vehicles", o?.fleet.vehicles], ["Drivers", o?.fleet.drivers],
          ["Maintenance records", o?.fleet.maintenance_records], ["Charging stations", o?.fleet.charging_stations],
        ].map(([label, value]) => <div key={label}><small>{label}</small><b>{value ?? "…"}</b></div>)}</div></article>
      <article className="ff-admin-card"><h2><Users/> Accounts by role</h2>{["Admin", "Manager", "Operator"].map((role) => <p className="ff-admin-row" key={role}>{role}<b>{data.users.filter((user) => user.role === role).length}</b></p>)}</article>
      <article className="ff-admin-card"><h2><Activity/> Runtime health</h2><p className="ff-admin-row">Database<b>{data.system?.database_connected ? "Connected" : "Unavailable"}</b></p><p className="ff-admin-row">Signing key<b>{data.system?.authentication_secret_configured ? "Configured" : "Missing"}</b></p><p className="ff-admin-row">Assistant<b>{data.system?.assistant_mode === "database_grounded_local" ? "Rule-based" : "Configured provider"}</b></p></article>
    </div>}

    {tab === "Users" && <div className="ff-admin-stack">
      <article className="ff-admin-card"><h2><Users/> Create account</h2><p>Initial passwords are hashed; the user must change the password after first sign-in.</p>
        <form className="ff-admin-form" onSubmit={submitUser}>
          <label>Full name<input required minLength={2} value={userForm.full_name} onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}/></label>
          <label>Email<input required type="email" value={userForm.email} onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}/></label>
          <label>Initial password (12+ characters)<input required minLength={12} type="password" value={userForm.password} onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}/></label>
          <label>Role<select value={userForm.role} onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}><option>Operator</option><option>Manager</option><option>Admin</option></select></label>
          <button className="ff-admin-button" disabled={busy}>Create account</button>
        </form>
      </article>
      <article className="ff-admin-card"><h2><ShieldCheck/> Existing accounts</h2><div className="ff-admin-scroll"><table><thead><tr><th>Account</th><th>Role</th><th>Status</th><th>Last login</th><th>Actions</th></tr></thead><tbody>
        {data.users.map((user) => <tr key={user.id}><td><b>{user.full_name}</b><small>{user.email}</small>{user.must_change_password && <small className="warning">Password change required</small>}</td>
          <td><select value={user.role} disabled={busy || user.id === authUser.id} onChange={(e) => void updateUser(user, { role: e.target.value })}><option>Admin</option><option>Manager</option><option>Operator</option></select></td>
          <td>{user.is_active ? "Active" : "Disabled"}</td><td>{date(user.last_login_at)}</td><td className="actions">
            <button className="ff-admin-button secondary" disabled={busy || user.id === authUser.id} onClick={() => void updateUser(user, { is_active: !user.is_active })}>{user.is_active ? "Disable" : "Activate"}</button>
            <button className="ff-admin-button secondary" disabled={busy || !user.is_active} onClick={() => void issueReset(user)}>Issue reset</button>
          </td></tr>)}
      </tbody></table></div>
      {reset && <div className="ff-admin-reset"><b>One-time reset token for {reset.email}</b><code>{reset.token}</code><p>Deliver privately. Expires {date(reset.expires)}; this token will not be shown again.</p><button className="ff-admin-button secondary" onClick={() => navigator.clipboard?.writeText(reset.token)}><Clipboard size={14}/> Copy token</button><button className="ff-admin-button secondary" onClick={() => setReset(null)}>Clear token</button></div>}
      </article>
    </div>}

    {tab === "Role permissions" && <article className="ff-admin-card"><h2><ShieldCheck/> Backend-enforced roles</h2><p>The account role is read from PostgreSQL on each request; the browser cannot elevate its role.</p><div className="ff-admin-scroll"><table><thead><tr><th>Role</th><th>Permissions</th></tr></thead><tbody>{data.roles.map((role) => <tr key={role.name}><td><b>{role.name}</b></td><td><ul>{role.permissions.map((permission) => <li key={permission}>{permission}</li>)}</ul></td></tr>)}</tbody></table></div></article>}

    {tab === "Audit log" && <article className="ff-admin-card"><h2><Activity/> Recent audit history</h2><p>Up to 100 latest events. Request bodies and credentials are excluded.</p><div className="ff-admin-scroll"><table><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Details</th></tr></thead><tbody>{data.audit.map((item) => <tr key={item.id}><td>{date(item.created_at)}</td><td>{item.actor_email || "System"}</td><td><b>{item.action}</b></td><td>{item.target_type || "—"}{item.target_id ? " · " + item.target_id : ""}</td><td><code>{JSON.stringify(item.details || {})}</code></td></tr>)}</tbody></table></div>{!data.audit.length && <p>No audit entries yet.</p>}</article>}

    {tab === "System settings" && <div className="ff-admin-stack">
      <article className="ff-admin-card"><h2><Activity/> Runtime configuration</h2><p>Configuration status only. Secret values cannot be viewed or changed here.</p>
        {data.system && <div className="ff-admin-settings">
          <p>Database <b>{data.system.database_connected ? "Connected" : "Unavailable"}</b></p>
          <p>Signing secret <b>{data.system.authentication_secret_configured ? "Configured" : "Missing"}</b></p>
          <p>Token lifetime <b>{data.system.token_ttl_minutes ?? "Invalid"} min</b></p>
          <p>Allowed origins <b>{data.system.cors_allowed_origins.join(", ")}</b></p>
          <p>Assistant mode <b>{data.system.assistant_mode}</b></p>
        </div>}
      </article>
      <article className="ff-admin-card"><h2><Activity/> Synthetic telemetry simulator</h2><p>{data.system?.simulator.simulation_allowed === false ? "Synthetic simulation is disabled in production. It stays idle even if an old database setting is enabled." : "Loading this page does not generate a cycle. Starting the simulator will persist new synthetic readings."}</p>
        <p className="ff-admin-row">Status<b>{data.system?.simulator.enabled ? "Running" : "Stopped"}</b></p>
        <form className="ff-admin-form compact" onSubmit={(e) => { e.preventDefault(); void updateSimulator({ interval_seconds: Number(new FormData(e.currentTarget).get("interval")) }, "Interval saved."); }}>
          <label>Interval in seconds<input name="interval" type="number" min="5" max="3600" defaultValue={data.system?.simulator.interval_seconds || 60}/></label><button className="ff-admin-button" disabled={busy}>Save interval</button>
        </form>
        <button className="ff-admin-button" disabled={busy || data.system?.simulator.enabled || data.system?.simulator.simulation_allowed === false} onClick={() => void updateSimulator({ enabled: true }, "Synthetic simulator started.")}>Start simulation</button>
        <button className="ff-admin-button secondary" disabled={busy || !data.system?.simulator.enabled} onClick={() => void updateSimulator({ enabled: false }, "Synthetic simulator stopped.")}>Stop simulation</button>
      </article>
      <article className="ff-admin-card"><h2><ShieldCheck/> Deployment controls</h2><p>Keep PostgreSQL private, use TLS at the public ingress, and set the signing key and exact CORS origins in the backend environment. The local assistant is rule-based and cannot execute operational actions.</p></article>
    </div>}

    {tab === "Fleet administration" && <div className="ff-admin-stack">
      <article className="ff-admin-card"><h2><Wrench/> Vehicles</h2><p>Vehicle records are retained; deletion is not offered in this panel.</p>
        <form className="ff-admin-form" onSubmit={submitVehicle}><label>Registration<input required value={vehicleForm.vehicle_number} onChange={(e) => setVehicleForm({ ...vehicleForm, vehicle_number: e.target.value })}/></label><label>Model<input required value={vehicleForm.model} onChange={(e) => setVehicleForm({ ...vehicleForm, model: e.target.value })}/></label><label>Type<select value={vehicleForm.vehicle_type} onChange={(e) => setVehicleForm({ ...vehicleForm, vehicle_type: e.target.value })}><option>Car</option><option>Van</option><option>Bus</option><option>Truck</option><option>Two-wheeler</option><option>Three-wheeler</option></select></label><button className="ff-admin-button" disabled={busy}>Add vehicle</button></form>
        <div className="ff-admin-scroll"><table><thead><tr><th>Vehicle</th><th>Model</th><th>Driver</th><th>Status</th></tr></thead><tbody>{data.vehicles.map((vehicle) => <tr key={vehicle.id}><td><b>{vehicle.vehicle_number}</b></td><td>{vehicle.model}</td><td>{vehicle.driver || "Unassigned"}</td><td><select value={vehicle.status} disabled={busy} onChange={(e) => void change(() => api("/api/vehicles/" + vehicle.id, json("PUT", { status: e.target.value })), "Vehicle status updated.")}>{statuses.map((value) => <option key={value}>{value}</option>)}</select></td></tr>)}</tbody></table></div>
      </article>
      <article className="ff-admin-card"><h2><Users/> Drivers</h2><p>Phone details are limited to Admin and Manager roles.</p>
        <form className="ff-admin-form" onSubmit={submitDriver}><label>Name<input required value={driverForm.name} onChange={(e) => setDriverForm({ ...driverForm, name: e.target.value })}/></label><label>Phone<input value={driverForm.phone} onChange={(e) => setDriverForm({ ...driverForm, phone: e.target.value })}/></label><button className="ff-admin-button" disabled={busy}>Add driver</button></form>
        <div className="ff-admin-scroll"><table><thead><tr><th>Name</th><th>Phone</th><th>Status</th><th>Action</th></tr></thead><tbody>{data.drivers.map((driver) => <tr key={driver.id}><td><input aria-label={"Driver name " + driver.id} value={driverEdits[driver.id]?.name || ""} onChange={(e) => setDriverEdits({ ...driverEdits, [driver.id]: { ...driverEdits[driver.id], name: e.target.value } })}/></td><td><input aria-label={"Driver phone " + driver.id} value={driverEdits[driver.id]?.phone || ""} onChange={(e) => setDriverEdits({ ...driverEdits, [driver.id]: { ...driverEdits[driver.id], phone: e.target.value } })}/></td><td>{driver.status}</td><td><button className="ff-admin-button secondary" disabled={busy} onClick={() => void saveDriver(driver)}>Save</button></td></tr>)}</tbody></table></div>
      </article>
      <article className="ff-admin-card"><h2><Activity/> Charging stations</h2>
        <form className="ff-admin-form" onSubmit={submitStation}><label>Code<input required value={stationForm.station_code} onChange={(e) => setStationForm({ ...stationForm, station_code: e.target.value })}/></label><label>Location<input required value={stationForm.location} onChange={(e) => setStationForm({ ...stationForm, location: e.target.value })}/></label><label>Charger type<input value={stationForm.charger_type} onChange={(e) => setStationForm({ ...stationForm, charger_type: e.target.value })}/></label><label>Power (kW)<input type="number" min="0.1" max="1000" step="0.1" value={stationForm.power_kw} onChange={(e) => setStationForm({ ...stationForm, power_kw: Number(e.target.value) })}/></label><button className="ff-admin-button" disabled={busy}>Add station</button></form>
        <div className="ff-admin-scroll"><table><thead><tr><th>Code</th><th>Location</th><th>Power</th><th>Status</th></tr></thead><tbody>{data.stations.map((station) => <tr key={station.id}><td>{station.station_code}</td><td>{station.location}</td><td>{station.power_kw} kW</td><td><select value={station.status} disabled={busy} onChange={(e) => void change(() => api("/api/charging/stations/" + station.id, json("PUT", { status: e.target.value })), "Station status updated.")}><option>Available</option><option>Occupied</option><option>Maintenance</option><option>Offline</option></select></td></tr>)}</tbody></table></div>
      </article>
    </div>}
  </section>;
}
