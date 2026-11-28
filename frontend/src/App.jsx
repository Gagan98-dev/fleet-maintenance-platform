
import { useEffect, useMemo, useState } from "react";
import {
  Activity, BatteryCharging, Bell, BarChart3, ChevronDown, Crosshair,
  MapPin, Menu, Minus, Plus, RefreshCw, Search, Wrench, Zap, X,
  Settings, LogOut, Building2, ShieldCheck, Users, Lock, User
} from "lucide-react";

import {
  CircleMarker, MapContainer, TileLayer,
  Tooltip as MapTooltip, useMap
} from "react-leaflet";

import "leaflet/dist/leaflet.css";
import "./App.css";

import BatteryIntelligence from "./pages/BatteryIntelligence";
import ChargingOperations from "./pages/ChargingOperations";
import EnergyPerformance from "./pages/EnergyPerformance";
import MaintenanceRisk from "./pages/MaintenanceRisk";
import FleetUtilisation from "./pages/FleetUtilisation";
import RecentOperations from "./pages/RecentOperations";

const API = "/api";

const demoVehicles = [
  { position: [12.9716, 77.5946], soc: 78, soh: 91, temperature: 34, speed: 42, odometer: "42,180", route: "R-13", depot: "Whitefield" },
  { position: [13.1007, 77.5963], soc: 65, soh: 86, temperature: 32, speed: 0, odometer: "26,596", route: "R-08", depot: "Yelahanka" },
  { position: [13.0285, 77.5197], soc: 47, soh: 88, temperature: 36, speed: 31, odometer: "31,204", route: "R-21", depot: "Peenya" },
  { position: [12.9698, 77.7500], soc: 83, soh: 94, temperature: 31, speed: 0, odometer: "18,420", route: "R-02", depot: "Whitefield" },
  { position: [12.9250, 77.5830], soc: 72, soh: 96, temperature: 34, speed: 38, odometer: "18,420", route: "R-05", depot: "Jayanagar" },
  { position: [13.0358, 77.5970], soc: 64, soh: 94, temperature: 31, speed: 0, odometer: "12,110", route: "R-05", depot: "Hebbal" },
  { position: [12.9352, 77.6245], soc: 71, soh: 92, temperature: 32, speed: 0, odometer: "9,802", route: "R-17", depot: "Koramangala" },
  { position: [13.0100, 77.5400], soc: 54, soh: 90, temperature: 35, speed: 0, odometer: "51,003", route: "R-11", depot: "Peenya" },
];

function MapRecenter({ center }) {
  const map = useMap();

  useEffect(() => {
    if (center) map.setView(center, 11);
  }, [center, map]);

  return null;
}

const dropdownStyle = {
  position: "absolute",
  top: "calc(100% + 10px)",
  right: 0,
  width: "245px",
  padding: "13px",
  background: "#faf7f0",
  border: "1px solid #d8cfc1",
  borderRadius: "8px",
  boxShadow: "0 8px 25px rgba(48,41,35,.15)",
  zIndex: 3000,
  color: "#302923",
};

const dropdownButtonStyle = {
  display: "block",
  width: "100%",
  padding: "11px",
  border: 0,
  borderRadius: "5px",
  background: "transparent",
  color: "#302923",
  textAlign: "left",
  cursor: "pointer",
  fontSize: "13px",
};

function App() {
  const [page, setPage] = useState("dashboard");
  const [vehicles, setVehicles] = useState([]);
  const [, setDrivers] = useState([]);
  const [maintenance, setMaintenance] = useState([]);
  const [apiStatus, setApiStatus] = useState("loading");
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const [search, setSearch] = useState("");
  const [mapSearch, setMapSearch] = useState("");
  const [filter, setFilter] = useState("ALL");
  const [selected, setSelected] = useState(null);
  const [range, setRange] = useState("30D");
  const [mobileMenu, setMobileMenu] = useState(false);

  // Administrator and workspace controls.
  // This is a frontend demonstration login, not secure authentication.
  const [loggedIn, setLoggedIn] = useState(true);
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState("");

  const [company, setCompany] = useState("Metro Logistics Pvt. Ltd.");
  const [companyOpen, setCompanyOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  async function loadData() {
    try {
      const [v, d, m] = await Promise.all([
        fetch(`${API}/vehicles`).then(r => {
          if (!r.ok) throw new Error("Vehicles API");
          return r.json();
        }),
        fetch(`${API}/drivers`).then(r => {
          if (!r.ok) throw new Error("Drivers API");
          return r.json();
        }),
        fetch(`${API}/maintenance`).then(r => {
          if (!r.ok) throw new Error("Maintenance API");
          return r.json();
        }),
      ]);

      setVehicles(Array.isArray(v) ? v : Array.isArray(v.value) ? v.value : []);
      setDrivers(Array.isArray(d) ? d : Array.isArray(d.value) ? d.value : []);
      setMaintenance(Array.isArray(m) ? m : Array.isArray(m.value) ? m.value : []);

      setApiStatus("connected");
      setLastUpdated(new Date());
    } catch (error) {
      console.error("Backend connection error:", error);
      setApiStatus("offline");
    }
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Backend data loads asynchronously.
    loadData();
  }, []);

  const activeCount = vehicles.filter(
    v => (v.status || "").toLowerCase() === "active"
  ).length;

  const pendingCount = maintenance.filter(
    m => (m.status || "Pending").toLowerCase() !== "completed"
  ).length;

  const totalCost = maintenance.reduce(
    (sum, m) => sum + (Number(m.cost) || 0), 0
  );

  const mapVehicles = useMemo(() => {
    return vehicles.map((v, i) => {
      const sample = demoVehicles[i % demoVehicles.length];

      return {
        ...sample,
        id: v.id,
        vehicle_number: v.vehicle_number || "Unknown vehicle",
        model: v.model || "Unknown model",
        vehicle_type: v.vehicle_type || "Vehicle",
        status: v.status || "Active",
        driver:
          typeof v.driver === "object"
            ? v.driver?.name || "Unassigned"
            : v.driver || "Unassigned",
      };
    });
  }, [vehicles]);

  const filteredMapVehicles = useMemo(() => {
    return mapVehicles.filter(v => {
      const type = (v.vehicle_type || "").toLowerCase();

      const typeMatch =
        filter === "ALL" ||
        (filter === "TWO-WHEELERS" && (type.includes("two") || type.includes("motorcycle"))) ||
        (filter === "THREE-WHEELERS" && (type.includes("three") || type.includes("auto"))) ||
        (filter === "CARS" && type.includes("car")) ||
        (filter === "VANS" && type.includes("van")) ||
        (filter === "BUSES" && type.includes("bus")) ||
        (filter === "TRUCKS" && (type.includes("truck") || type.includes("lorry")));

      const query = mapSearch.toLowerCase();

      const searchMatch =
        `${v.vehicle_number} ${v.model} ${v.driver}`
          .toLowerCase()
          .includes(query);

      return typeMatch && searchMatch;
    });
  }, [mapVehicles, filter, mapSearch]);

  const selectedMapVehicle =
    filteredMapVehicles.find(v => v.id === selected?.id) ||
    filteredMapVehicles[0] ||
    null;

  const visibleVehicles = vehicles.filter(v =>
    `${v.vehicle_number || ""} ${v.model || ""} ${v.driver || ""}`
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  const formatDate = lastUpdated.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

  const notifications = [
    ...(pendingCount > 0
      ? [{
          title: "Maintenance attention required",
          detail: `${pendingCount} maintenance records are not completed.`,
          type: "Maintenance",
        }]
      : []),
    ...(apiStatus === "offline"
      ? [{
          title: "Backend connection unavailable",
          detail: "Check whether your FastAPI server is running.",
          type: "System",
        }]
      : []),
    {
      title: "Fleet records",
      detail: `${vehicles.length} registered vehicles are currently available.`,
      type: "Fleet",
    },
  ];

  function handleLogin(e) {
    e.preventDefault();

    if (!loginEmail.trim() || !loginPassword.trim()) {
      setLoginError("Please enter your email and password.");
      return;
    }

    // Demonstration only: no server-side identity verification.
    setLoggedIn(true);
    setLoginError("");
    setLoginPassword("");
  }

  function handleLogout() {
    setLoggedIn(false);
    setProfileOpen(false);
    setPage("dashboard");
    setLoginPassword("");
  }

  // Demonstration login screen.
  if (!loggedIn) {
    return (
      <div style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "25px",
        background: "#f2ebdf",
        fontFamily: "DM Sans, Arial, sans-serif",
      }}>
        <form onSubmit={handleLogin} style={{
          width: "100%",
          maxWidth: "420px",
          padding: "38px",
          background: "#faf7f0",
          border: "1px solid #ded4c7",
          borderRadius: "12px",
          boxShadow: "0 15px 45px rgba(48,41,35,.10)",
        }}>
          <div style={{
            width: "48px",
            height: "48px",
            borderRadius: "10px",
            display: "grid",
            placeItems: "center",
            background: "#542638",
            color: "#fff",
            marginBottom: "22px",
          }}>
            <Zap size={24} />
          </div>

          <small style={{ color: "#8b7968", letterSpacing: "2px" }}>
            EV FASTFLEET
          </small>

          <h1 style={{
            color: "#542638",
            fontFamily: "Georgia, serif",
            fontSize: "30px",
            margin: "12px 0 8px",
          }}>
            Administrator login
          </h1>

          <p style={{ color: "#75695d", fontSize: "13px", lineHeight: 1.6 }}>
            Sign in to access your fleet operations workspace.
          </p>

          <label style={{ display: "block", marginTop: "25px", fontSize: "13px", color: "#51483e" }}>
            Email address
          </label>

          <input
            type="email"
            value={loginEmail}
            onChange={e => setLoginEmail(e.target.value)}
            placeholder="admin@example.com"
            style={{
              width: "100%",
              padding: "13px",
              marginTop: "8px",
              border: "1px solid #d8cfc1",
              borderRadius: "6px",
              background: "#fff",
              boxSizing: "border-box",
            }}
          />

          <label style={{ display: "block", marginTop: "18px", fontSize: "13px", color: "#51483e" }}>
            Password
          </label>

          <input
            type="password"
            value={loginPassword}
            onChange={e => setLoginPassword(e.target.value)}
            placeholder="Enter password"
            style={{
              width: "100%",
              padding: "13px",
              marginTop: "8px",
              border: "1px solid #d8cfc1",
              borderRadius: "6px",
              background: "#fff",
              boxSizing: "border-box",
            }}
          />

          {loginError && (
            <p style={{ color: "#a12d42", fontSize: "13px" }}>{loginError}</p>
          )}

          <button type="submit" style={{
            width: "100%",
            padding: "14px",
            marginTop: "24px",
            border: 0,
            borderRadius: "6px",
            background: "#542638",
            color: "#fff",
            fontWeight: 600,
            cursor: "pointer",
          }}>
            Sign in to FastFleet
          </button>

          <p style={{
            fontSize: "11px",
            lineHeight: 1.6,
            color: "#8b7968",
            marginTop: "20px",
          }}>
            Demonstration login: enter any non-empty email and password.
            This screen does not provide secure authentication.
          </p>
        </form>
      </div>
    );
  }

  return (
    <div className="ff-app">
      <aside className={`ff-sidebar ${mobileMenu ? "open" : ""}`}>
        <div className="ff-brand">
          <div className="ff-brand-mark"><Zap size={21} /></div>
          <div>
            <strong>EV FASTFLEET</strong>
            <span>INTELLIGENT OPERATIONS</span>
          </div>
          <button
            className="ff-close-menu"
            onClick={() => setMobileMenu(false)}
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <div className="ff-nav-label">WORKSPACE</div>

        {[
          ["dashboard", Activity, "Dashboard"],
          ["map", MapPin, "Fleet Map"],
          ["battery", BatteryCharging, "Battery Intelligence"],
          ["charging", Zap, "Charging Operations"],
          ["energy", Activity, "Energy Performance"],
          ["maintenance", Wrench, "Maintenance & Risk"],
          ["utilisation", BarChart3, "Fleet Utilisation"],
          ["operations", Activity, "Recent Operations"],
          ["admin", ShieldCheck, "Admin Panel"],
        ].map(([id, Icon, label]) => (
          <button
            key={id}
            className={`ff-nav-item ${page === id ? "active" : ""}`}
            onClick={() => {
              setPage(id);
              setMobileMenu(false);
            }}
          >
            <Icon size={17} />
            {label}
            {id === "map" && <span className="ff-map-tag">MAP</span>}
          </button>
        ))}

        <div className="ff-sidebar-bottom">
          <div className="ff-help">
            <span className="ff-help-icon">?</span>
            <div><b>Need a hand?</b><small>Fleet workspace</small></div>
          </div>

          <button
            className="ff-user"
            onClick={() => setProfileOpen(!profileOpen)}
            style={{ cursor: "pointer", width: "100%", textAlign: "left" }}
          >
            <div className="ff-avatar">G</div>
            <div><b>Fleet Admin</b><small>Administrator</small></div>
            <ChevronDown size={14} />
          </button>

          <small className="ff-workspace-foot">
            EV FASTFLEET · WORKSPACE
          </small>
        </div>
      </aside>

      <main className="ff-main">
        <header className="ff-topbar">
          <button
            className="ff-menu-button"
            onClick={() => setMobileMenu(true)}
            aria-label="Open menu"
          >
            <Menu />
          </button>

          <div className="ff-mobile-title">EV FASTFLEET</div>

          <div className="ff-top-title">
            <strong>EV FASTFLEET</strong>
            <span>Intelligent Operations for Electric Fleets.</span>
          </div>

          <div className="ff-top-actions">

            {/* Logistics workspace selector */}
            <div style={{ position: "relative" }}>
              <button
                className="ff-company"
                onClick={() => {
                  setCompanyOpen(!companyOpen);
                  setNotificationsOpen(false);
                  setProfileOpen(false);
                }}
                style={{ cursor: "pointer" }}
              >
                <Building2 size={15} />
                {company}
                <ChevronDown size={14} />
              </button>

              {companyOpen && (
                <div style={dropdownStyle}>
                  <strong style={{ display: "block", padding: "7px", color: "#542638" }}>
                    Select workspace
                  </strong>

                  {[
                    "Metro Logistics Pvt. Ltd.",
                    "FastFleet Demo Workspace",
                  ].map(name => (
                    <button
                      key={name}
                      style={{
                        ...dropdownButtonStyle,
                        background: company === name ? "#e8ede3" : "transparent",
                      }}
                      onClick={() => {
                        setCompany(name);
                        setCompanyOpen(false);
                      }}
                    >
                      {name}
                    </button>
                  ))}

                  <small style={{ display: "block", padding: "8px", color: "#83776b" }}>
                    Demonstration workspace selection.
                  </small>
                </div>
              )}
            </div>

            <label className="ff-search">
              <Search size={16} />
              <input
                value={search}
                onChange={e => setSearch(e.target.value)}
                placeholder="Search registration, vehicle or driver..."
              />
            </label>

            <div className="ff-ranges">
              {["24H", "7D", "30D", "90D"].map(r => (
                <button
                  key={r}
                  className={range === r ? "selected" : ""}
                  onClick={() => setRange(r)}
                >
                  {r}
                </button>
              ))}
            </div>

            {/* Notifications */}
            <div style={{ position: "relative" }}>
              <button
                className="ff-icon-button"
                aria-label="Notifications"
                onClick={() => {
                  setNotificationsOpen(!notificationsOpen);
                  setCompanyOpen(false);
                  setProfileOpen(false);
                }}
              >
                <Bell size={18} />
                <i>{notifications.length}</i>
              </button>

              {notificationsOpen && (
                <div style={{ ...dropdownStyle, width: "300px" }}>
                  <strong style={{ display: "block", padding: "8px", color: "#542638" }}>
                    Notifications
                  </strong>

                  {notifications.map((n, i) => (
                    <div key={i} style={{
                      padding: "12px 8px",
                      borderTop: "1px solid #e8dfd3",
                    }}>
                      <b style={{ fontSize: "13px" }}>{n.title}</b>
                      <p style={{
                        margin: "5px 0",
                        fontSize: "12px",
                        lineHeight: 1.5,
                        color: "#75695d",
                      }}>
                        {n.detail}
                      </p>
                      <small style={{ color: "#8b7968" }}>{n.type}</small>
                    </div>
                  ))}

                  <small style={{ display: "block", padding: "8px", color: "#83776b" }}>
                    Notifications are based on available backend records.
                  </small>
                </div>
              )}
            </div>

            {/* Administrator profile */}
            <div style={{ position: "relative" }}>
              <button
                className="ff-profile"
                onClick={() => {
                  setProfileOpen(!profileOpen);
                  setCompanyOpen(false);
                  setNotificationsOpen(false);
                }}
                aria-label="Administrator profile"
                style={{ cursor: "pointer" }}
              >
                G
              </button>

              {profileOpen && (
                <div style={{ ...dropdownStyle, width: "210px" }}>
                  <div style={{ padding: "8px", borderBottom: "1px solid #e8dfd3" }}>
                    <b style={{ color: "#542638" }}>Fleet Admin</b>
                    <small style={{ display: "block", marginTop: "4px", color: "#83776b" }}>
                      Administrator
                    </small>
                  </div>

                  <button
                    style={dropdownButtonStyle}
                    onClick={() => {
                      setPage("admin");
                      setProfileOpen(false);
                    }}
                  >
                    <User size={14} style={{ marginRight: "8px", verticalAlign: "middle" }} />
                    Admin profile
                  </button>

                  <button
                    style={dropdownButtonStyle}
                    onClick={() => {
                      setPage("admin");
                      setProfileOpen(false);
                    }}
                  >
                    <Settings size={14} style={{ marginRight: "8px", verticalAlign: "middle" }} />
                    Account settings
                  </button>

                  <button
                    style={{ ...dropdownButtonStyle, color: "#a12d42" }}
                    onClick={handleLogout}
                  >
                    <LogOut size={14} style={{ marginRight: "8px", verticalAlign: "middle" }} />
                    Sign out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* ADMIN PANEL */}
        {page === "admin" ? (
          <section className="ff-dashboard" style={{ padding: "30px" }}>
            <div className="ff-section-heading">
              <div>
                <small>09 / ADMINISTRATION</small>
                <h1>Administrator panel</h1>
                <p>Manage and monitor your FastFleet workspace.</p>
              </div>
              <span className="ff-demo-pill">ADMINISTRATOR</span>
            </div>

            <div className="ff-dashboard-grid" style={{ marginTop: "25px" }}>
              <section className="ff-command-card">
                <div className="ff-command-top">
                  <span>ADMIN PROFILE</span>
                  <ShieldCheck size={20} />
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "15px", margin: "25px 0" }}>
                  <div className="ff-avatar" style={{ width: "55px", height: "55px", fontSize: "22px" }}>G</div>
                  <div>
                    <h2 style={{ margin: 0 }}>Fleet Admin</h2>
                    <p style={{ margin: "5px 0", color: "#83776b" }}>Administrator</p>
                  </div>
                </div>

                <div className="ff-cost-line">
                  <span>Current workspace</span>
                  <b>{company}</b>
                </div>

                <div className="ff-cost-line">
                  <span>System connection</span>
                  <b>{apiStatus === "connected" ? "Connected" : apiStatus === "loading" ? "Loading" : "Offline"}</b>
                </div>

                <button
                  onClick={handleLogout}
                  style={{
                    marginTop: "22px",
                    padding: "12px 18px",
                    border: 0,
                    borderRadius: "5px",
                    background: "#542638",
                    color: "#fff",
                    cursor: "pointer",
                  }}
                >
                  <LogOut size={15} style={{ verticalAlign: "middle", marginRight: "7px" }} />
                  Sign out
                </button>
              </section>

              <section className="ff-command-card">
                <div className="ff-command-top">
                  <span>WORKSPACE SUMMARY</span>
                  <Building2 size={20} />
                </div>

                <div className="ff-mini-stats" style={{ marginTop: "25px" }}>
                  <div>
                    <small>VEHICLES</small>
                    <strong>{vehicles.length}</strong>
                    <span>Registered vehicles</span>
                  </div>
                  <div>
                    <small>ACTIVE</small>
                    <strong>{activeCount}</strong>
                    <span>Active vehicles</span>
                  </div>
                  <div>
                    <small>MAINTENANCE</small>
                    <strong>{pendingCount}</strong>
                    <span>Tasks requiring attention</span>
                  </div>
                </div>

                <div className="ff-cost-line">
                  <span>Recorded maintenance cost</span>
                  <b>₹{totalCost.toLocaleString("en-IN")}</b>
                </div>

                <button
                  onClick={loadData}
                  style={{
                    marginTop: "22px",
                    padding: "12px 18px",
                    border: "1px solid #542638",
                    borderRadius: "5px",
                    background: "transparent",
                    color: "#542638",
                    cursor: "pointer",
                  }}
                >
                  <RefreshCw size={14} style={{ verticalAlign: "middle", marginRight: "7px" }} />
                  Refresh workspace data
                </button>
              </section>
            </div>

            <section className="ff-data-card" style={{ marginTop: "25px", padding: "22px" }}>
              <div className="ff-card-heading">
                <div>
                  <small>ADMINISTRATOR INFORMATION</small>
                  <h3>Workspace settings</h3>
                  <p>Current demonstration configuration.</p>
                </div>
                <Settings size={20} />
              </div>

              <div className="ff-cost-line">
                <span>Workspace</span>
                <b>{company}</b>
              </div>
              <div className="ff-cost-line">
                <span>Application</span>
                <b>EV FastFleet</b>
              </div>
              <div className="ff-cost-line">
                <span>Backend</span>
                <b>{apiStatus === "connected" ? "Connected" : "Check connection"}</b>
              </div>
              <div className="ff-cost-line">
                <span>Authentication</span>
                <b>Frontend demonstration only</b>
              </div>

              <p style={{ fontSize: "12px", color: "#83776b", marginTop: "15px" }}>
                Secure user accounts, role permissions, and persistent multi-company
                management require backend authentication and database support.
              </p>
            </section>
          </section>

        ) : page === "dashboard" ? (
          <section className="ff-dashboard">
            <div className="ff-section-heading">
              <div>
                <small>01 / FLEET COMMAND</small>
                <h1>Fleet command dashboard</h1>
                <p>Your fleet at a glance, with operational intelligence.</p>
              </div>
              <div className="ff-demo-meta">
                <span className="ff-demo-pill">DEMONSTRATION DATA</span>
                <span>BACKEND VEHICLES · {vehicles.length} RECORDS</span>
              </div>
            </div>

            <div className="ff-dashboard-grid">
              <section className="ff-command-card">
                <div className="ff-command-top">
                  <span>FLEET OVERVIEW</span>
                  <span className="ff-demo-pill">ILLUSTRATIVE TELEMETRY</span>
                </div>

                <div className="ff-operational-row">
                  <div className="ff-big-number">{activeCount}</div>
                  <div className="ff-operational-copy">
                    <h2>Operational <em>EVs</em></h2>
                    <p>{vehicles.length ? Math.round(activeCount / vehicles.length * 100) : 0}% of registered vehicles active</p>
                    <small>Based on backend vehicle status</small>
                  </div>
                  <div className="ff-total">
                    <small>TOTAL FLEET</small>
                    <strong>{vehicles.length}</strong>
                    <span>Registered vehicles</span>
                  </div>
                </div>

                <div className="ff-fleet-squares">
                  {vehicles.map(v => (
                    <span
                      key={v.id}
                      className={(v.status || "").toLowerCase() === "active" ? "operational" : "maintenance"}
                    />
                  ))}
                </div>

                <div className="ff-legend">
                  <span><i style={{ background: "#542638" }} /> Operational <b>{activeCount}</b></span>
                  <span><i style={{ background: "#b18b64" }} /> Pending maintenance <b>{pendingCount}</b></span>
                </div>

                <p className="ff-square-note">
                  Each square represents one registered backend vehicle.
                </p>

                <div className="ff-mini-stats">
                  <div><small>CHARGING</small><strong>—</strong><span>Telemetry not connected</span></div>
                  <div><small>IDLE</small><strong>—</strong><span>Telemetry not connected</span></div>
                  <div><small>MAINTENANCE</small><strong>{pendingCount}</strong><span>Pending records</span></div>
                </div>
              </section>

              <div className="ff-right-stack">
                <section className="ff-alert-card">
                  <div className="ff-card-eyebrow">
                    <span>CRITICAL ALERTS</span>
                    <small>DEMO</small>
                  </div>
                  <div className="ff-alert-total">
                    <strong>—</strong>
                    <span>Live alert integration not connected</span>
                  </div>
                  <div className="ff-alert-list">
                    <div className="ff-alert-row">
                      <i />
                      <div><b>Maintenance attention</b><p>{pendingCount} records are not completed</p></div>
                      <time>Backend</time>
                    </div>
                  </div>
                </section>

                <section className="ff-insights-card">
                  <div className="ff-card-eyebrow">
                    <span>AI FLEET INSIGHTS</span>
                    <small>PLANNED</small>
                  </div>
                  <ul>
                    <li>Battery health analysis can be expanded with real EV telemetry.</li>
                    <li>Maintenance history can support future predictive models.</li>
                    <li>Charging and energy analytics are available in their respective modules.</li>
                  </ul>
                  <small className="ff-demo-disclaimer">
                    These are proposed capabilities, not active AI predictions.
                  </small>
                </section>
              </div>
            </div>

            <div className="ff-lower-grid">
              <section className="ff-data-card">
                <div className="ff-card-heading">
                  <div>
                    <small>FLEET REGISTER</small>
                    <h3>Registered vehicles</h3>
                    <p>Live records from your FastAPI backend</p>
                  </div>
                  <span className="ff-count-pill">{vehicles.length} records</span>
                </div>

                <div className="ff-table-wrap">
                  <table>
                    <thead>
                      <tr><th>VEHICLE</th><th>MODEL</th><th>DRIVER</th><th>STATUS</th></tr>
                    </thead>
                    <tbody>
                      {visibleVehicles.slice(0, 5).map(v => (
                        <tr key={v.id}>
                          <td><b>{v.vehicle_number}</b></td>
                          <td>{v.model}</td>
                          <td>{v.driver || "Unassigned"}</td>
                          <td><span className="ff-status">{v.status || "Active"}</span></td>
                        </tr>
                      ))}
                      {visibleVehicles.length === 0 && (
                        <tr><td colSpan="4" className="ff-empty">
                          {vehicles.length ? "No matching vehicles." : "No vehicle records returned by the backend yet."}
                        </td></tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="ff-data-card ff-maintenance-card">
                <div className="ff-card-heading">
                  <div>
                    <small>SERVICE SCHEDULE</small>
                    <h3>Upcoming maintenance</h3>
                    <p>Based on saved maintenance records</p>
                  </div>
                  <Wrench size={19} />
                </div>

                {maintenance.slice(0, 4).map(m => (
                  <div className="ff-maint-row" key={m.id}>
                    <span><Wrench size={15} /></span>
                    <div>
                      <b>{m.maintenance_type || "Service"}</b>
                      <small>{m.description || "Scheduled maintenance"}</small>
                    </div>
                    <em>{m.status || "Pending"}</em>
                  </div>
                ))}

                {!maintenance.length && <div className="ff-empty-maint">No maintenance records yet.</div>}

                <div className="ff-cost-line">
                  <span>Total recorded maintenance cost</span>
                  <b>₹{totalCost.toLocaleString("en-IN")}</b>
                </div>
              </section>
            </div>

            <div className={`ff-connection ${apiStatus}`}>
              <span />
              {apiStatus === "connected"
                ? `Backend connected · Updated ${formatDate}`
                : apiStatus === "loading"
                  ? "Connecting to FastAPI..."
                  : "Backend unavailable"}
              <button onClick={loadData}><RefreshCw size={13} /> Refresh data</button>
            </div>
          </section>

        ) : page === "map" ? (
          <section className="ff-map-page">
            <div className="ff-map-heading">
              <div>
                <small>02</small>
                <h1>Fleet Map <em>overview</em></h1>
                <p>Backend vehicle records with illustrative Bengaluru locations. No live GPS is connected.</p>
              </div>
              <div className="ff-demo-pill">DEMO LOCATIONS</div>
            </div>

            <div className="ff-map-toolbar">
              <div className="ff-filter-list">
                {["ALL", "TWO-WHEELERS", "THREE-WHEELERS", "CARS", "VANS", "BUSES", "TRUCKS"].map(f => (
                  <button
                    key={f}
                    className={filter === f ? "active" : ""}
                    onClick={() => {
                      setFilter(f);
                      setSelected(null);
                    }}
                  >
                    {f}
                  </button>
                ))}
              </div>

              <span>{filteredMapVehicles.length} OF {mapVehicles.length} VEHICLES SHOWN</span>

              <label className="ff-map-search">
                <Search size={15} />
                <input
                  value={mapSearch}
                  onChange={e => setMapSearch(e.target.value)}
                  placeholder="Find vehicle or driver"
                />
              </label>
            </div>

            <div className="ff-map-layout">
              <div className="ff-map-canvas">
                <MapContainer
                  center={[12.9716, 77.5946]}
                  zoom={11}
                  scrollWheelZoom={true}
                  zoomControl={false}
                >
                  <MapRecenter center={selectedMapVehicle?.position || [12.9716, 77.5946]} />

                  <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />

                  {filteredMapVehicles.map(v => (
                    <CircleMarker
                      key={v.id}
                      center={v.position}
                      radius={selectedMapVehicle?.id === v.id ? 9 : 6}
                      pathOptions={{
                        color: selectedMapVehicle?.id === v.id ? "#542638" : "#f8f4eb",
                        weight: selectedMapVehicle?.id === v.id ? 3 : 2,
                        fillColor: (v.status || "").toLowerCase().includes("maint") ? "#b18b64" : "#82988c",
                        fillOpacity: 1,
                      }}
                      eventHandlers={{ click: () => setSelected(v) }}
                    >
                      <MapTooltip>{v.vehicle_number}</MapTooltip>
                    </CircleMarker>
                  ))}
                </MapContainer>

                <div className="ff-map-controls">
                  <button onClick={() => document.querySelector(".leaflet-control-zoom-in")?.click()}><Plus size={17} /></button>
                  <button onClick={() => document.querySelector(".leaflet-control-zoom-out")?.click()}><Minus size={17} /></button>
                  <button onClick={() => setSelected(filteredMapVehicles[0] || null)}><Crosshair size={16} /></button>
                </div>

                <div className="ff-map-legend">
                  {["Vehicles", "Demo locations", "Operational", "Charging", "Idle", "Maintenance"].map(l => (
                    <span key={l} className="legend-status">{l}</span>
                  ))}
                </div>
              </div>

              <aside className="ff-selected-panel">
                {selectedMapVehicle ? (
                  <>
                    <small>SELECTED BACKEND VEHICLE</small>
                    <h3>{selectedMapVehicle.vehicle_number}</h3>
                    <p><b>{selectedMapVehicle.model}</b> · {selectedMapVehicle.vehicle_type}</p>
                    <span className="ff-critical-badge"><i /> {selectedMapVehicle.status}</span>

                    <div className="ff-soc-label">
                      <small>DEMO STATE OF CHARGE</small>
                      <strong>{selectedMapVehicle.soc}<sup>%</sup></strong>
                      <span>Illustrative value only</span>
                    </div>

                    <div className="ff-battery-bars">
                      {Array.from({ length: 10 }, (_, i) => (
                        <i key={i} className={i < Math.round(selectedMapVehicle.soc / 10) ? "filled" : ""} />
                      ))}
                    </div>

                    <div className="ff-vehicle-details">
                      <div><small>DRIVER</small><b>{selectedMapVehicle.driver}</b></div>
                      <div><small>ROUTE</small><b>{selectedMapVehicle.route}</b></div>
                      <div><small>DEMO SOH</small><b>{selectedMapVehicle.soh}%</b></div>
                      <div><small>DEMO PACK TEMP</small><b>{selectedMapVehicle.temperature}°C</b></div>
                      <div><small>DEMO SPEED</small><b>{selectedMapVehicle.speed} km/h</b></div>
                      <div><small>DEMO ODOMETER</small><b>{selectedMapVehicle.odometer}</b></div>
                      <div><small>DEMO DEPOT</small><b>{selectedMapVehicle.depot}</b></div>
                      <div><small>UPDATED</small><b>Sample data</b></div>
                    </div>

                    <div className="ff-panel-buttons">
                      <button onClick={() => setPage("dashboard")}>Dashboard</button>
                      <button onClick={() => alert("Dispatch actions are not connected yet.")}>Dispatch</button>
                    </div>

                    <p className="ff-map-note">
                      Vehicle identity and driver are from your backend.
                      Coordinates and telemetry are illustrative. Actual GPS/BMS integration is not connected.
                    </p>
                  </>
                ) : (
                  <div className="ff-empty">
                    {mapVehicles.length === 0 ? "No vehicles are registered in the backend yet." : "No vehicles match this filter or search."}
                  </div>
                )}
              </aside>
            </div>
          </section>

        ) : page === "battery" ? (
          <BatteryIntelligence />
        ) : page === "charging" ? (
          <ChargingOperations />
        ) : page === "energy" ? (
          <EnergyPerformance />
        ) : page === "maintenance" ? (
          <MaintenanceRisk />
        ) : page === "utilisation" ? (
          <FleetUtilisation />
        ) : page === "operations" ? (
          <RecentOperations />
        ) : (
          <MaintenanceRisk />
        )}
      </main>
    </div>
  );
}

export default App;
