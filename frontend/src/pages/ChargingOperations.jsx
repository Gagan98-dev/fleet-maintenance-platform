
import { useEffect, useMemo, useState } from "react";
import { RefreshCw, Zap } from "lucide-react";
import "./ChargingOperations.css";
import { useFleetRefresh } from "../components/useFleetRefresh";

const API = "/api";

function getArray(data, keys = []) {
  if (Array.isArray(data)) return data;

  // FastFleet backend returns lists inside { value: [...], Count: 3 }
  if (Array.isArray(data?.value)) return data.value;

  for (const key of keys) {
    if (Array.isArray(data?.[key])) return data[key];
  }

  return [];
}

function firstValue(object, keys, fallback = null) {
  for (const key of keys) {
    if (object?.[key] !== undefined && object[key] !== null) {
      return object[key];
    }
  }

  return fallback;
}

function numberValue(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function formatNumber(value, digits = 1) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return "—";
  }

  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: digits,
  });
}

function formatCurrency(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return "—";
  }

  return `₹${Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
  })}`;
}

function getVehicleName(session) {
  return (
    session?.vehicle_number ||
    session?.registration_number ||
    session?.vehicle_name ||
    session?.vehicle_model ||
    "Unknown vehicle"
  );
}

function getStationName(session) {
  return (
    session?.station_location ||
    session?.station_code ||
    session?.station_name ||
    session?.charging_station_name ||
    "Unknown station"
  );
}

function getSessionStatus(session) {
  return String(session?.status || "Unknown").toLowerCase();
}

function ChargingOperations() {
  const [stations, setStations] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [overview, setOverview] = useState({});
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);

  async function loadChargingData() {
    setLoading(true);
    setError("");

    try {
      const [stationResponse, sessionResponse, overviewResponse] =
        await Promise.all([
          fetch(`${API}/charging/stations`),
          fetch(`${API}/charging/sessions?limit=500`),
          fetch(`${API}/charging/overview`),
        ]);

      if (!stationResponse.ok) {
        throw new Error("Could not load charging stations.");
      }

      if (!sessionResponse.ok) {
        throw new Error("Could not load charging sessions.");
      }

      if (!overviewResponse.ok) {
        throw new Error("Could not load charging overview.");
      }

      const [stationData, sessionData, overviewData] = await Promise.all([
        stationResponse.json(),
        sessionResponse.json(),
        overviewResponse.json(),
      ]);

      setStations(
        getArray(stationData, ["stations", "items", "data"])
      );

      setSessions(
        getArray(sessionData, ["sessions", "items", "data"])
      );

      setOverview(
        overviewData && typeof overviewData === "object"
          ? overviewData
          : {}
      );

      setLastUpdated(new Date());
    } catch (err) {
      console.error("Charging API error:", err);
      setError(err.message || "Unable to load charging information.");
    } finally {
      setLoading(false);
    }
  }

  async function simulateCharging() {
    setSimulating(true);
    setError("");

    try {
      const response = await fetch(`${API}/charging/simulate`, {
        method: "POST",
      });

      if (!response.ok) {
        throw new Error("Charging simulation could not be completed.");
      }

      await loadChargingData();
    } catch (err) {
      console.error("Charging simulation error:", err);
      setError(err.message || "Unable to run charging simulation.");
    } finally {
      setSimulating(false);
    }
  }

  useFleetRefresh(loadChargingData);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadChargingData();
  }, []);

  const normalizedStations = useMemo(
    () =>
      stations.map((station) => {
        const totalPorts = numberValue(
          firstValue(station, ["total_ports", "port_count", "capacity"], 0)
        );

        const availablePorts = numberValue(
          firstValue(
            station,
            ["available_ports", "free_ports", "ports_available"],
            0
          )
        );

        const occupiedPorts = numberValue(
          firstValue(
            station,
            ["occupied_ports", "ports_occupied"],
            Math.max(0, totalPorts - availablePorts)
          )
        );

        return {
          ...station,
          displayName:
            station.name ||
            station.station_name ||
            station.location ||
            `Station ${station.id ?? ""}`,
          power: firstValue(
            station,
            ["power_kw", "charging_power_kw", "capacity_kw", "rate_kw"],
            null
          ),
          totalPorts,
          availablePorts,
          occupiedPorts,
          status: station.status || "Unknown",
        };
      }),
    [stations]
  );

  const normalizedSessions = useMemo(
    () =>
      sessions.map((session) => {
        const startSoc = firstValue(
          session,
          ["start_soc", "initial_soc", "soc_start", "starting_soc"],
          null
        );

        const currentSoc = firstValue(
          session,
          ["current_soc", "end_soc", "soc", "soc_end"],
          null
        );

        const energy = firstValue(
          session,
          ["energy_kwh", "energy_consumed_kwh", "kwh", "energy"],
          null
        );

        const power = firstValue(
          session,
          ["power_kw", "charging_power_kw", "rate_kw", "charging_rate"],
          null
        );

        const cost = firstValue(
          session,
          ["cost", "total_cost", "charging_cost", "amount"],
          null
        );

        const duration = firstValue(
          session,
          ["duration_minutes", "duration_min", "elapsed_minutes"],
          null
        );

        const startTime = firstValue(
          session,
          ["started_at", "start_time", "created_at", "session_start"],
          null
        );

        const status = getSessionStatus(session);

        return {
          ...session,
          displayVehicle: getVehicleName(session),
          displayStation: getStationName(session),
          startSoc,
          currentSoc,
          energy,
          power,
          cost,
          duration,
          startTime,
          status,
        };
      }),
    [sessions]
  );

  const activeSessions = normalizedSessions.filter((session) =>
    ["charging", "active", "in_progress", "in progress", "ongoing"].includes(
      session.status
    )
  );

  const completedSessions = normalizedSessions.filter((session) =>
    ["completed", "complete", "finished"].includes(session.status)
  );

  // Exact field names returned by the FastFleet charging overview API.
  const totalEnergy = firstValue(
    overview,
    [
      "total_energy_delivered_kwh",
      "total_energy_kwh",
      "energy_consumed_kwh",
      "total_energy",
    ],
    null
  );

  const totalCost = firstValue(
    overview,
    ["total_charging_cost", "total_cost", "charging_cost"],
    null
  );

  const overviewActive = firstValue(
    overview,
    ["active_sessions", "sessions_in_progress", "in_progress"],
    null
  );

  const overviewFreePorts = firstValue(
    overview,
    ["available_ports", "free_ports", "ports_available"],
    null
  );

  const overviewDuration = firstValue(
    overview,
    ["average_duration_minutes", "avg_session_duration", "average_duration"],
    null
  );

  const calculatedEnergy = normalizedSessions.reduce(
    (sum, session) => sum + numberValue(session.energy),
    0
  );

  const calculatedCost = normalizedSessions.reduce(
    (sum, session) => sum + numberValue(session.cost),
    0
  );

  const knownDurations = normalizedSessions
    .map((session) => Number(session.duration))
    .filter((value) => Number.isFinite(value) && value > 0);

  const averageDuration = knownDurations.length
    ? knownDurations.reduce((sum, value) => sum + value, 0) /
      knownDurations.length
    : null;

  const freePortsFromStations = normalizedStations.reduce(
    (sum, station) => sum + station.availablePorts,
    0
  );

  const timelineStations = normalizedStations.map((station) => ({
    ...station,
    stationSessions: normalizedSessions.filter(
      (session) =>
        session.station_id === station.id ||
        session.station_code === station.station_code
    ),
  }));

  return (
    <div className="fleet-page charging-page">
      <div className="page-heading">
        <span>04</span>
        <div className="page-heading-copy">
          <p>Charging sessions, station availability and recorded spend.</p>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "12px",
          marginBottom: "20px",
        }}
      >
        <div style={{ fontSize: "11px", color: "#81776d" }}>
          <strong style={{ color: "#542638" }}>
            BACKEND STATIONS · {stations.length}
          </strong>
          {"  "} | {"  "}
          BACKEND SESSIONS · {sessions.length}
          {lastUpdated && (
            <>
              {"  "} | {"  "}
              UPDATED {lastUpdated.toLocaleTimeString("en-IN")}
            </>
          )}
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            onClick={loadChargingData}
            disabled={loading || simulating}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "7px",
              padding: "9px 12px",
              border: "1px solid #d8cdbb",
              borderRadius: "6px",
              background: "#faf7f0",
              color: "#542638",
              cursor: "pointer",
              fontSize: "11px",
              fontWeight: 600,
            }}
          >
            <RefreshCw size={13} />
            {loading ? "LOADING..." : "REFRESH"}
          </button>

          <button
            onClick={simulateCharging}
            disabled={loading || simulating}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "7px",
              padding: "9px 12px",
              border: "1px solid #542638",
              borderRadius: "6px",
              background: "#542638",
              color: "#fff",
              cursor: "pointer",
              fontSize: "11px",
              fontWeight: 600,
            }}
          >
            <Zap size={13} />
            {simulating ? "SIMULATING..." : "RUN DEMO SIMULATION"}
          </button>
        </div>
      </div>

      {error && (
        <div
          style={{
            padding: "13px",
            marginBottom: "18px",
            background: "#f8e9e7",
            color: "#853b50",
            borderRadius: "7px",
            fontSize: "13px",
          }}
        >
          <strong>Charging API issue:</strong> {error}
        </div>
      )}

      <div className="charging-summary">
        <div>
          <small>IN PROGRESS NOW</small>
          <strong>
            {formatNumber(
              overviewActive !== null ? overviewActive : activeSessions.length,
              0
            )}
            <span>
              {" "}
              sessions ·{" "}
              {formatNumber(
                overviewFreePorts !== null
                  ? overviewFreePorts
                  : freePortsFromStations,
                0
              )}{" "}
              ports free
            </span>
          </strong>
        </div>

        <div>
          <small>ENERGY CONSUMED</small>
          <strong>
            {formatNumber(
              totalEnergy !== null ? totalEnergy : calculatedEnergy,
              2
            )}
            <span> kWh</span>
          </strong>
        </div>

        <div>
          <small>CHARGING COST</small>
          <strong>
            {formatCurrency(
              totalCost !== null ? totalCost : calculatedCost
            )}
          </strong>
        </div>

        <div>
          <small>AVG SESSION DURATION</small>
          <strong>
            {formatNumber(
              overviewDuration !== null
                ? overviewDuration
                : averageDuration,
              0
            )}
            <span> min</span>
          </strong>
        </div>
      </div>

      <div className="charging-main">
        <div className="fleet-card sessions-card">
          <h4>CHARGING SESSIONS</h4>

          <div className="charging-table-wrap">
            <table className="charging-table sessions-table">
              <thead>
                <tr>
                  <th>VEHICLE</th>
                  <th>STATION</th>
                  <th>kW</th>
                  <th>SOC</th>
                  <th>STATUS</th>
                  <th>ENERGY</th>
                </tr>
              </thead>

              <tbody>
                {normalizedSessions.map((session, index) => (
                  <tr key={session.id ?? index}>
                    <td>{session.displayVehicle}</td>
                    <td>{session.displayStation}</td>
                    <td>
                      {session.power !== null
                        ? formatNumber(session.power, 1)
                        : "—"}
                    </td>
                    <td>
                      {session.startSoc !== null ||
                      session.currentSoc !== null
                        ? `${session.startSoc ?? "—"} → ${session.currentSoc ?? "—"}%`
                        : "—"}
                    </td>
                    <td>
                      <span className="charging-progress">
                        {session.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td>
                      {session.energy !== null
                        ? `${formatNumber(session.energy, 2)} kWh`
                        : "—"}
                    </td>
                  </tr>
                ))}

                {!normalizedSessions.length && (
                  <tr>
                    <td colSpan="6" className="ff-empty">
                      {loading
                        ? "Loading charging sessions..."
                        : "No charging sessions are stored in the backend yet. Run the demo simulation to generate sample sessions."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="fleet-card station-card">
          <h4>STATION AVAILABILITY</h4>

          <div className="station-list">
            {normalizedStations.map((station, index) => (
              <div className="station-row" key={station.id ?? index}>
                <div className="station-info">
                  <strong>{station.displayName}</strong>
                  <small>
                    {station.power !== null
                      ? `${station.power} kW`
                      : station.station_type || station.connector_type || "Charging station"}
                  </small>
                </div>

                <div className="station-slots">
                  <span className={station.status.toLowerCase() === "occupied" ? "occupied" : ""} />
                </div>

                <strong className="station-free">
                  {station.status}
                </strong>
              </div>
            ))}

            {!normalizedStations.length && (
              <p className="ff-empty">
                {loading
                  ? "Loading charging stations..."
                  : "No charging stations returned by the backend."}
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="charging-bottom">
        <div className="fleet-card timeline-card">
          <h4>CHARGING ACTIVITY BY STATION</h4>

          <div className="timeline-list">
            {timelineStations.map((station, index) => {
              const count = station.stationSessions.length;
              const percentage = normalizedSessions.length
                ? (count / normalizedSessions.length) * 100
                : 0;

              return (
                <div className="timeline-row" key={station.id ?? index}>
                  <span className="timeline-name">
                    {station.displayName}
                  </span>

                  <div className="timeline-track">
                    <div style={{ width: `${percentage}%` }} />
                  </div>

                  <small>{count}</small>
                </div>
              );
            })}

            {!timelineStations.length && (
              <p className="ff-empty">
                Station activity will appear when station records are available.
              </p>
            )}
          </div>

          <p
            style={{
              fontSize: "10px",
              color: "#81776d",
              marginTop: "15px",
            }}
          >
            Session counts grouped by station. Historical hourly activity
            requires timestamped session history.
          </p>
        </div>

        <div className="fleet-card history-card">
          <h4>COMPLETED SESSION HISTORY</h4>

          <div className="charging-table-wrap">
            <table className="charging-table history-table">
              <thead>
                <tr>
                  <th>VEHICLE</th>
                  <th>STATION</th>
                  <th>TIME</th>
                  <th>kWh</th>
                  <th>COST</th>
                </tr>
              </thead>

              <tbody>
                {completedSessions.map((session, index) => (
                  <tr key={session.id ?? index}>
                    <td>{session.displayVehicle}</td>
                    <td>{session.displayStation}</td>
                    <td>
                      {session.startTime
                        ? new Date(session.startTime).toLocaleTimeString(
                            "en-IN",
                            {
                              hour: "2-digit",
                              minute: "2-digit",
                            }
                          )
                        : "—"}
                    </td>
                    <td>
                      {session.energy !== null
                        ? formatNumber(session.energy, 2)
                        : "—"}
                    </td>
                    <td>{formatCurrency(session.cost)}</td>
                  </tr>
                ))}

                {!completedSessions.length && (
                  <tr>
                    <td colSpan="5" className="ff-empty">
                      {loading
                        ? "Loading session history..."
                        : "No completed charging sessions found."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <p
        style={{
          marginTop: "18px",
          fontSize: "10px",
          color: "#81776d",
          lineHeight: 1.6,
        }}
      >
        Charging station and session information is retrieved from the FastFleet
        backend. Simulation-generated sessions are demonstration data, not live
        measurements from physical charging equipment.
      </p>
    </div>
  );
}

export default ChargingOperations;
