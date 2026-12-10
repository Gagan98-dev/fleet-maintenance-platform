
import { useEffect, useMemo, useState } from "react";
import {
  Activity, BatteryCharging, Bell, BarChart3, ChevronDown, Crosshair,
  MapPin, Menu, Minus, Plus, RefreshCw, Search, Wrench, Zap, X,
  Settings, LogOut, Building2, ShieldCheck, Sparkles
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
import FleetAlertsPanel from "./components/FleetAlertsPanel";
import FleetAssistant from "./components/FleetAssistant";
import FleetPriorityPanel from "./components/FleetPriorityPanel";
import SimulationControls from "./components/SimulationControls";
import AdminPanel from "./pages/AdminPanel";
import { LoginScreen, PasswordChangeScreen } from "./components/AccountAccess";
import { clearAccessToken, setAccessToken } from "./apiClient";
import { useFleetRefresh, useSimulationMonitor } from "./components/useFleetRefresh";

const API = "/api";

// Illustrative Bengaluru locations for demonstration only.
// Real backend GPS coordinates are always used when available.
const BENGALURU_DEMO_LOCATIONS = [
  { name: "Whitefield", lat: 12.9698, lng: 77.7500 },
  { name: "Yelahanka", lat: 13.1007, lng: 77.5963 },
  { name: "Peenya", lat: 13.0329, lng: 77.5273 },
  { name: "Jayanagar", lat: 12.9250, lng: 77.5838 },
  { name: "Hebbal", lat: 13.0358, lng: 77.5970 },
  { name: "Koramangala", lat: 12.9352, lng: 77.6245 },
  { name: "Electronic City", lat: 12.8452, lng: 77.6602 },
  { name: "Marathahalli", lat: 12.9591, lng: 77.6974 },
  { name: "KR Puram", lat: 13.0075, lng: 77.6959 },
  { name: "Indiranagar", lat: 12.9784, lng: 77.6408 },
  { name: "Rajajinagar", lat: 12.9916, lng: 77.5550 },
  { name: "Malleshwaram", lat: 13.0031, lng: 77.5643 },
  { name: "BTM Layout", lat: 12.9166, lng: 77.6101 },
  { name: "HSR Layout", lat: 12.9116, lng: 77.6389 },
  { name: "Banashankari", lat: 12.9255, lng: 77.5468 },
  { name: "Basavanagudi", lat: 12.9406, lng: 77.5681 },
  { name: "Vijayanagar", lat: 12.9719, lng: 77.5380 },
  { name: "Bellandur", lat: 12.9257, lng: 77.6760 },
  { name: "Sarjapur Road", lat: 12.9116, lng: 77.6833 },
  { name: "Bommanahalli", lat: 12.9010, lng: 77.6175 },
  { name: "RT Nagar", lat: 13.0227, lng: 77.5950 },
  { name: "Sahakara Nagar", lat: 13.0621, lng: 77.5800 },
  { name: "Hennur", lat: 13.0358, lng: 77.6447 },
  { name: "Thanisandra", lat: 13.0569, lng: 77.6320 },
  { name: "Kengeri", lat: 12.9177, lng: 77.4838 },
  { name: "Nagarbhavi", lat: 12.9591, lng: 77.5122 },
  { name: "Mysore Road", lat: 12.9507, lng: 77.5350 },
  { name: "Domlur", lat: 12.9609, lng: 77.6387 },
  { name: "MG Road", lat: 12.9756, lng: 77.6066 },
  { name: "Frazer Town", lat: 12.9987, lng: 77.6140 },
  { name: "Jakkur", lat: 13.0785, lng: 77.6069 },
  { name: "Hoodi", lat: 12.9912, lng: 77.7150 },
  { name: "Kadubeesanahalli", lat: 12.9352, lng: 77.6950 },
  { name: "Varthur", lat: 12.9406, lng: 77.7460 },
  { name: "Mahadevapura", lat: 12.9913, lng: 77.6870 },
  { name: "CV Raman Nagar", lat: 12.9850, lng: 77.6630 },
  { name: "Kalyan Nagar", lat: 13.0235, lng: 77.6430 },
  { name: "JP Nagar", lat: 12.9077, lng: 77.5850 },
  { name: "Arekere", lat: 12.8870, lng: 77.5960 },
  { name: "Uttarahalli", lat: 12.9068, lng: 77.5520 },
  { name: "Padmanabhanagar", lat: 12.9150, lng: 77.5590 },
  { name: "Nandini Layout", lat: 13.0100, lng: 77.5360 },
  { name: "Yeshwanthpur", lat: 13.0280, lng: 77.5400 },
  { name: "Dasarahalli", lat: 13.0460, lng: 77.5120 },
  { name: "Hoskote Road", lat: 13.0700, lng: 77.7800 },
  { name: "Kadugodi", lat: 12.9950, lng: 77.7580 },
  { name: "Brookefield", lat: 12.9660, lng: 77.7170 },
  { name: "Electronic City Phase 2", lat: 12.8390, lng: 77.6770 },
  { name: "Bommasandra", lat: 12.8160, lng: 77.6900 },
  { name: "Bannerghatta Road", lat: 12.8950, lng: 77.6010 },
];

function MapRecenter({ center, positions }) {
  const map = useMap();

  useEffect(() => {
    if (positions?.length > 1) {
      map.fitBounds(positions, {
        padding: [35, 35],
        maxZoom: 12,
      });
    } else if (center) {
      map.setView(center, 12);
    }
  }, [center, positions, map]);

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
  const [batteryOverview, setBatteryOverview] = useState(null);
  const [apiStatus, setApiStatus] = useState("loading");
  const [lastUpdated, setLastUpdated] = useState(new Date());

  const [search, setSearch] = useState("");
  const [mapSearch, setMapSearch] = useState("");
  const [filter, setFilter] = useState("ALL");
  const [selected, setSelected] = useState(null);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);

  const [loggedIn, setLoggedIn] = useState(false);
  const [authUser, setAuthUser] = useState(null);

  const [company, setCompany] = useState("Metro Logistics Pvt. Ltd.");
  const [companyOpen, setCompanyOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);

  async function loadData() {
    if (!loggedIn || authUser?.must_change_password) return;

    try {
      const [v, d, m, batteryResponse] = await Promise.all([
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
        fetch(`${API}/battery/overview`).catch(() => null),
      ]);

      setVehicles(Array.isArray(v) ? v : Array.isArray(v.value) ? v.value : []);
      setDrivers(Array.isArray(d) ? d : Array.isArray(d.value) ? d.value : []);
      setMaintenance(Array.isArray(m) ? m : Array.isArray(m.value) ? m.value : []);

      if (batteryResponse?.ok) {
        setBatteryOverview(await batteryResponse.json());
      }

      setApiStatus("connected");
      setLastUpdated(new Date());
    } catch (error) {
      console.error("Backend connection error:", error);
      setApiStatus("offline");
    }
  }

  useFleetRefresh(loadData);
  useSimulationMonitor(loggedIn && !authUser?.must_change_password);

  useEffect(() => {
    if (loggedIn) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- Backend data loads asynchronously.
      loadData();
    }
  }, [loggedIn, authUser?.must_change_password]);

  useEffect(() => {
    const expireSession = () => {
      clearAccessToken();
      setLoggedIn(false);
      setAuthUser(null);
      setPage("dashboard");
    };

    window.addEventListener("fastfleet:session-expired", expireSession);
    return () => window.removeEventListener("fastfleet:session-expired", expireSession);
  }, []);

  const activeCount = vehicles.filter(
    v => (v.status || "").toLowerCase() === "active"
  ).length;

  const chargingCount = vehicles.filter(
    v => (v.status || "").toLowerCase() === "charging"
  ).length;

  const idleCount = vehicles.filter(
    v => (v.status || "").toLowerCase() === "idle"
  ).length;

  const pendingCount = maintenance.filter(
    m => (m.status || "Pending").toLowerCase() !== "completed"
  ).length;

  const totalCost = maintenance.reduce(
    (sum, m) => sum + (Number(m.cost) || 0), 0
  );

  const mapVehicles = useMemo(() => {
    const batteryByVehicle = new Map(
      (Array.isArray(batteryOverview?.vehicles) ? batteryOverview.vehicles : [])
        .map((item) => [item.vehicle_id, item])
    );

    return vehicles.map((vehicle, index) => {
      const rawLatitude = vehicle.latitude ?? vehicle.lat;
      const rawLongitude = vehicle.longitude ?? vehicle.lng;

      const latitude = Number(rawLatitude);
      const longitude = Number(rawLongitude);

      const hasValidCoordinates =
        rawLatitude !== null &&
        rawLatitude !== undefined &&
        String(rawLatitude).trim() !== "" &&
        rawLongitude !== null &&
        rawLongitude !== undefined &&
        String(rawLongitude).trim() !== "" &&
        Number.isFinite(latitude) &&
        Number.isFinite(longitude) &&
        latitude >= -90 &&
        latitude <= 90 &&
        longitude >= -180 &&
        longitude <= 180;

      const demoLocation =
        BENGALURU_DEMO_LOCATIONS[index % BENGALURU_DEMO_LOCATIONS.length];

      const telemetry = batteryByVehicle.get(vehicle.id);

      return {
        ...vehicle,

        position: hasValidCoordinates
          ? [latitude, longitude]
          : [demoLocation.lat, demoLocation.lng],

        isDemoLocation: !hasValidCoordinates,
        demoLocation: hasValidCoordinates ? null : demoLocation.name,

        latestTelemetry: telemetry?.data_available ? telemetry : null,

        driver: typeof vehicle.driver === "object"
          ? vehicle.driver?.name || "Unassigned"
          : vehicle.driver || "Unassigned",
      };
    });
  }, [vehicles, batteryOverview]);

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
        `${v.vehicle_number} ${v.model} ${v.driver} ${v.demoLocation || ""}`
          .toLowerCase()
          .includes(query);

      return typeMatch && searchMatch;
    });
  }, [mapVehicles, filter, mapSearch]);

  const selectedMapVehicle =
    filteredMapVehicles.find(v => v.id === selected?.id) ||
    filteredMapVehicles[0] ||
    null;

  const mapPositions = useMemo(
    () => filteredMapVehicles.map(v => v.position).filter(Boolean),
    [filteredMapVehicles]
  );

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

  const pageTitle = {
    dashboard: "Fleet Command Dashboard",
    map: "Live Fleet Map",
    battery: "Battery Intelligence Centre",
    charging: "Charging Operations",
    energy: "Energy Performance",
    maintenance: "Maintenance & Risk Monitoring",
    utilisation: "Fleet Utilisation",
    operations: "Recent Operations",
    admin: "Administrator panel",
  }[page] || "Fleet Operations";

  function acceptLogin(payload) {
    setAccessToken(payload.access_token);
    setAuthUser(payload.user);
    setLoggedIn(true);
    setPage("dashboard");
  }

  async function handleLogout() {
    try {
      await fetch(API + "/auth/logout", { method: "POST" });
    } catch {
      // Clear the local in-memory token even when the server is unreachable.
    } finally {
      clearAccessToken();
      setLoggedIn(false);
      setAuthUser(null);
      setPage("dashboard");
    }
  }

  if (!loggedIn) return <LoginScreen onLogin={acceptLogin} />;

  if (authUser?.must_change_password) {
    return <PasswordChangeScreen user={authUser} onChanged={setAuthUser} />;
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

        <div className="ff-nav-label">FLEET OPERATIONS</div>

        {[
          ["dashboard", Activity, "Dashboard"],
          ["map", MapPin, "Fleet Map"],
          ["battery", BatteryCharging, "Battery Intelligence"],
          ["charging", Zap, "Charging Operations"],
          ["energy", Activity, "Energy Performance"],
          ["maintenance", Wrench, "Maintenance & Risk"],
          ["utilisation", BarChart3, "Fleet Utilisation"],
          ["operations", Activity, "Recent Operations"],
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
          {authUser?.role === "Admin" && (
            <button
              type="button"
              className="ff-nav-item ff-admin-link"
              aria-current={page === "admin" ? "page" : undefined}
              onClick={() => {
                setPage("admin");
                setMobileMenu(false);
              }}
            >
              <ShieldCheck size={17} />
              Admin panel
            </button>
          )}
          <small className="ff-workspace-foot">DEMONSTRATION WORKSPACE</small>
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

          <div className="ff-mobile-title">{pageTitle}</div>

          <div className="ff-top-title">
            <strong>{pageTitle}</strong>
            <span>
              {page === "admin" ? "Administration" : "Fleet operations"} / {pageTitle}
            </span>
          </div>

          <div className="ff-top-actions">
            {/* Logistics workspace selector */}
            <div style={{ position: "relative" }}>
              <button
                className="ff-company"
                onClick={() => {
                  setCompanyOpen(!companyOpen);
                  setNotificationsOpen(false);
                }}
                style={{ cursor: "pointer" }}
              >
                <Building2 size={15} />
                {company}
                <ChevronDown size={14} />
              </button>

              {companyOpen && (
                <div style={dropdownStyle}>
                  <strong style={{
                    display: "block",
                    padding: "7px",
                    color: "#542638",
                  }}>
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

                  <small style={{
                    display: "block",
                    padding: "8px",
                    color: "#83776b",
                  }}>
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

            <button
              type="button"
              className="ff-assistant-launch"
              aria-label={"Sign out " + (authUser?.full_name || "user")}
              onClick={() => void handleLogout()}
              style={{
                background: "transparent",
                color: "#542638",
                border: "1px solid #d8cfc1",
              }}
            >
              <LogOut size={16} />
              <span>Sign out</span>
            </button>

            <button
              type="button"
              className="ff-assistant-launch"
              aria-label="Open fleet assistant"
              aria-expanded={assistantOpen}
              aria-controls="ff-assistant-drawer"
              onClick={() => setAssistantOpen(true)}
            >
              <Sparkles size={16} />
              <span>Assistant</span>
            </button>

            {/* Notifications */}
            <div style={{ position: "relative" }}>
              <button
                className="ff-icon-button"
                aria-label="Notifications"
                onClick={() => {
                  setNotificationsOpen(!notificationsOpen);
                  setCompanyOpen(false);
                }}
              >
                <Bell size={18} />
                <i>{notifications.length}</i>
              </button>

              {notificationsOpen && (
                <div style={{ ...dropdownStyle, width: "300px" }}>
                  <strong style={{
                    display: "block",
                    padding: "8px",
                    color: "#542638",
                  }}>
                    Notifications
                  </strong>

                  {notifications.map((n, i) => (
                    <div
                      key={i}
                      style={{
                        padding: "12px 8px",
                        borderTop: "1px solid #e8dfd3",
                      }}
                    >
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

                  <small style={{
                    display: "block",
                    padding: "8px",
                    color: "#83776b",
                  }}>
                    Notifications are based on available backend records.
                  </small>
                </div>
              )}
            </div>
          </div>
        </header>

        <FleetAssistant
          open={assistantOpen}
          onClose={() => setAssistantOpen(false)}
          onOpenMaintenance={() => {
            setPage("maintenance");
            setAssistantOpen(false);
          }}
        />

        {page === "admin" ? (
          <AdminPanel authUser={authUser} />

        ) : page === "dashboard" ? (
          <section className="ff-dashboard">
            <div className="ff-section-heading">
              <div>
                <small>01 / FLEET COMMAND</small>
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
                  <span className="ff-demo-pill">DATABASE VEHICLE STATUS</span>
                </div>

                <div className="ff-operational-row">
                  <div className="ff-big-number">{activeCount}</div>
                  <div className="ff-operational-copy">
                    <h2>Operational <em>EVs</em></h2>
                    <p>
                      {vehicles.length
                        ? Math.round(activeCount / vehicles.length * 100)
                        : 0}% of registered vehicles active
                    </p>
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
                      className={(v.status || "").toLowerCase() === "active"
                        ? "operational"
                        : "maintenance"}
                    />
                  ))}
                </div>

                <div className="ff-legend">
                  <span>
                    <i style={{ background: "#542638" }} />
                    Operational <b>{activeCount}</b>
                  </span>
                  <span>
                    <i style={{ background: "#b18b64" }} />
                    Pending maintenance <b>{pendingCount}</b>
                  </span>
                </div>

                <p className="ff-square-note">
                  Each square represents one registered backend vehicle.
                </p>

                <div className="ff-mini-stats">
                  <div>
                    <small>CHARGING</small>
                    <strong>{chargingCount}</strong>
                    <span>Vehicle status records</span>
                  </div>
                  <div>
                    <small>IDLE</small>
                    <strong>{idleCount}</strong>
                    <span>Vehicle status records</span>
                  </div>
                  <div>
                    <small>MAINTENANCE</small>
                    <strong>{pendingCount}</strong>
                    <span>Pending records</span>
                  </div>
                </div>
              </section>

              <div className="ff-right-stack">
                <FleetAlertsPanel />
                <FleetPriorityPanel onOpenMaintenance={() => setPage("maintenance")} />
              </div>
            </div>

            <SimulationControls />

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
                      <tr>
                        <th>VEHICLE</th>
                        <th>MODEL</th>
                        <th>DRIVER</th>
                        <th>STATUS</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleVehicles.slice(0, 5).map(v => (
                        <tr key={v.id}>
                          <td><b>{v.vehicle_number}</b></td>
                          <td>{v.model}</td>
                          <td>{v.driver || "Unassigned"}</td>
                          <td>
                            <span className="ff-status">{v.status || "Active"}</span>
                          </td>
                        </tr>
                      ))}

                      {visibleVehicles.length === 0 && (
                        <tr>
                          <td colSpan="4" className="ff-empty">
                            {vehicles.length
                              ? "No matching vehicles."
                              : "No vehicle records returned by the backend yet."}
                          </td>
                        </tr>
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

                {!maintenance.length && (
                  <div className="ff-empty-maint">No maintenance records yet.</div>
                )}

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
              <button onClick={loadData}>
                <RefreshCw size={13} /> Refresh data
              </button>
            </div>
          </section>

        ) : page === "map" ? (
          <section className="ff-map-page">
            <div className="ff-map-heading">
              <div>
                <small>02</small>
                <p>
                  Illustrative Bengaluru locations assigned to fleet records.
                  Real GPS coordinates are used when available.
                </p>
              </div>
              <div className="ff-demo-pill">DEMO LOCATIONS</div>
            </div>

            <div className="ff-map-toolbar">
              <div className="ff-filter-list">
                {[
                  "ALL",
                  "TWO-WHEELERS",
                  "THREE-WHEELERS",
                  "CARS",
                  "VANS",
                  "BUSES",
                  "TRUCKS",
                ].map(f => (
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

              <span>
                {filteredMapVehicles.length} OF {mapVehicles.length} VEHICLES FILTERED
              </span>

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
                  <MapRecenter
                    center={selectedMapVehicle?.position || [12.9716, 77.5946]}
                    positions={mapPositions}
                  />

                  <TileLayer
                    attribution="&copy; OpenStreetMap contributors"
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />

                  {filteredMapVehicles.filter(v => v.position).map(v => (
                    <CircleMarker
                      key={v.id}
                      center={v.position}
                      radius={selectedMapVehicle?.id === v.id ? 9 : 6}
                      pathOptions={{
                        color: selectedMapVehicle?.id === v.id
                          ? "#542638"
                          : "#f8f4eb",
                        weight: selectedMapVehicle?.id === v.id ? 3 : 2,
                        fillColor: (v.status || "").toLowerCase().includes("maint")
                          ? "#b18b64"
                          : "#82988c",
                        fillOpacity: 1,
                      }}
                      eventHandlers={{
                        click: () => setSelected(v),
                      }}
                    >
                      <MapTooltip>
                        <strong>{v.vehicle_number}</strong>
                        <br />
                        {v.isDemoLocation
                          ? `${v.demoLocation} · Demo location`
                          : "Stored GPS coordinates"}
                      </MapTooltip>
                    </CircleMarker>
                  ))}
                </MapContainer>

                <div className="ff-map-controls">
                  <button
                    onClick={() =>
                      document.querySelector(".leaflet-control-zoom-in")?.click()
                    }
                    aria-label="Zoom in"
                  >
                    <Plus size={17} />
                  </button>
                  <button
                    onClick={() =>
                      document.querySelector(".leaflet-control-zoom-out")?.click()
                    }
                    aria-label="Zoom out"
                  >
                    <Minus size={17} />
                  </button>
                  <button
                    onClick={() => {
                      setSelected(filteredMapVehicles[0] || null);
                    }}
                    aria-label="Show all fleet locations"
                  >
                    <Crosshair size={16} />
                  </button>
                </div>

                <div className="ff-map-legend">
                  {[
                    "Bengaluru demo locations",
                    "Operational",
                    "Charging",
                    "Idle",
                    "Maintenance",
                  ].map(l => (
                    <span key={l} className="legend-status">{l}</span>
                  ))}
                </div>
              </div>

              <aside className="ff-selected-panel">
                {selectedMapVehicle ? (
                  <>
                    <small>SELECTED BACKEND VEHICLE</small>
                    <h3>{selectedMapVehicle.vehicle_number}</h3>
                    <p>
                      <b>{selectedMapVehicle.model}</b>
                      {" · "}
                      {selectedMapVehicle.vehicle_type}
                    </p>

                    <span className="ff-critical-badge">
                      <i /> {selectedMapVehicle.status}
                    </span>

                    <div className="ff-soc-label">
                      <small>LAST STORED STATE OF CHARGE</small>
                      <strong>
                        {selectedMapVehicle.latestTelemetry
                          ? Number(selectedMapVehicle.latestTelemetry.soc).toFixed(1)
                          : "?"}
                        <sup>
                          {selectedMapVehicle.latestTelemetry ? "%" : ""}
                        </sup>
                      </strong>
                      <span>
                        {selectedMapVehicle.latestTelemetry?.source ||
                          "No battery reading stored"}
                      </span>
                    </div>

                    <div className="ff-vehicle-details">
                      <div>
                        <small>DRIVER</small>
                        <b>{selectedMapVehicle.driver}</b>
                      </div>

                      <div>
                        <small>STATUS</small>
                        <b>{selectedMapVehicle.status || "Unknown"}</b>
                      </div>

                      <div>
                        <small>STATE OF HEALTH</small>
                        <b>
                          {selectedMapVehicle.latestTelemetry
                            ? Number(selectedMapVehicle.latestTelemetry.soh).toFixed(1) + "%"
                            : "Unavailable"}
                        </b>
                      </div>

                      <div>
                        <small>PACK TEMPERATURE</small>
                        <b>
                          {selectedMapVehicle.latestTelemetry
                            ? Number(selectedMapVehicle.latestTelemetry.temperature).toFixed(1) + "\u00b0C"
                            : "Unavailable"}
                        </b>
                      </div>

                      <div>
                        <small>VOLTAGE</small>
                        <b>
                          {selectedMapVehicle.latestTelemetry
                            ? Number(selectedMapVehicle.latestTelemetry.voltage).toFixed(1) + " V"
                            : "Unavailable"}
                        </b>
                      </div>

                      <div>
                        <small>READING RECORDED</small>
                        <b>
                          {selectedMapVehicle.latestTelemetry?.recorded_at
                            ? new Date(
                                selectedMapVehicle.latestTelemetry.recorded_at
                              ).toLocaleString("en-IN")
                            : "No reading"}
                        </b>
                      </div>

                      <div>
                        <small>TELEMETRY FRESHNESS</small>
                        <b>
                          {selectedMapVehicle.latestTelemetry?.freshness === "fresh"
                            ? "Fresh"
                            : selectedMapVehicle.latestTelemetry?.freshness === "stale"
                              ? "Stale"
                              : "Unknown"}
                        </b>
                      </div>

                      <div>
                        <small>LOCATION</small>
                        <b>
                          {selectedMapVehicle.isDemoLocation
                            ? `${selectedMapVehicle.demoLocation} (Demo)`
                            : "Stored GPS coordinates"}
                        </b>
                      </div>
                    </div>

                    <div className="ff-panel-buttons">
                      <button onClick={() => setPage("dashboard")}>
                        Dashboard
                      </button>
                      <button onClick={() => setPage("maintenance")}>
                        Review maintenance
                      </button>
                    </div>

                    <p className="ff-map-note">
                      Vehicle identity, status and available battery readings
                      come from backend records. Locations marked Demo are
                      illustrative Bengaluru positions assigned for fleet
                      visualisation; they are not live GPS readings. GPS
                      hardware is not connected.
                    </p>
                  </>
                ) : (
                  <div className="ff-empty">
                    {mapVehicles.length === 0
                      ? "No vehicles are registered in the backend yet."
                      : "No vehicles match this filter or search."}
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
