
import { useEffect, useMemo, useState } from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  BarChart,
  Bar,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import {
  Zap,
  IndianRupee,
  Gauge,
  TrendingDown,
  CalendarDays,
  RefreshCw,
  AlertCircle,
} from "lucide-react";
import "./EnergyPerformance.css";
import { useFleetRefresh } from "../components/useFleetRefresh";

const API = "/api";

function Metric({ icon: Icon, label, value, detail }) {
  return (
    <div className="ep-metric">
      <div className="ep-metric-icon">
        <Icon size={19} />
      </div>
      <div className="ep-metric-label">{label}</div>
      <div className="ep-metric-value">{value}</div>
      <div className="ep-metric-detail">{detail}</div>
    </div>
  );
}

function formatNumber(value, digits = 2) {
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString("en-IN", {
        minimumFractionDigits: 0,
        maximumFractionDigits: digits,
      })
    : "—";
}

function formatCurrency(value) {
  const number = Number(value);
  return Number.isFinite(number)
    ? `₹${number.toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })}`
    : "—";
}

function getSessions(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.value)) return data.value;
  if (Array.isArray(data?.sessions)) return data.sessions;
  return [];
}

export default function EnergyPerformance() {
  const [analytics, setAnalytics] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadEnergyData() {
    try {
      setLoading(true);
      setError("");

      const [energyResponse, sessionsResponse] = await Promise.all([
        fetch(`${API}/analytics/energy`),
        fetch(`${API}/charging/sessions?limit=50`),
      ]);

      if (!energyResponse.ok) {
        throw new Error("Unable to load energy analytics.");
      }

      if (!sessionsResponse.ok) {
        throw new Error("Unable to load charging session records.");
      }

      const energyData = await energyResponse.json();
      const sessionData = await sessionsResponse.json();

      setAnalytics(energyData);
      setSessions(getSessions(sessionData));
    } catch (err) {
      setError(err.message || "Unable to connect to the backend.");
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadEnergyData);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadEnergyData();
  }, []);

  const chartData = useMemo(() => {
    return sessions.map((session, index) => ({
      name: session.vehicle_number || `Session ${index + 1}`,
      energy: Number(session.energy_kwh || 0),
      cost: Number(session.cost || 0),
      status: session.status || "Unknown",
      vehicle: session.vehicle_model || "Vehicle",
      station: session.station_code || "—",
    }));
  }, [sessions]);

  const vehicleBreakdown = useMemo(() => {
    const grouped = {};

    sessions.forEach((session) => {
      const name = session.vehicle_model || "Other";
      if (!grouped[name]) {
        grouped[name] = {
          vehicle: name,
          sessions: 0,
          energy: 0,
          cost: 0,
        };
      }

      grouped[name].sessions += 1;
      grouped[name].energy += Number(session.energy_kwh || 0);
      grouped[name].cost += Number(session.cost || 0);
    });

    return Object.values(grouped);
  }, [sessions]);

  const totalSessions = Number(analytics?.total_charging_sessions || 0);
  const totalEnergy = Number(analytics?.total_energy_delivered_kwh || 0);
  const completedEnergy = Number(
    analytics?.completed_session_energy_kwh || 0
  );
  const activeEnergy = Number(analytics?.active_session_energy_kwh || 0);
  const totalCost = Number(analytics?.total_charging_cost || 0);
  const averageEnergy = Number(
    analytics?.average_energy_per_session_kwh || 0
  );

  return (
    <div className="ep-page">
      <div className="ep-heading">
        <div className="ep-eyebrow">05 / OPERATIONAL ANALYTICS</div>

        <p>
          Understand fleet energy consumption, charging expenditure and
          vehicle efficiency.
        </p>
      </div>

      <div className="ep-period-row">
        <div className="ep-period-tabs">
          <span className="ep-period-label">
            <CalendarDays size={15} />
            CURRENT DATA
          </span>
        </div>

        <button
          type="button"
          className="ep-refresh"
          onClick={loadEnergyData}
          disabled={loading}
        >
          <RefreshCw size={15} />
          {loading ? "Refreshing..." : "Refresh data"}
        </button>
      </div>

      {error && (
        <div className="ep-note">
          <AlertCircle size={17} />
          <span>{error}</span>
        </div>
      )}

      <div className="ep-metrics">
        <Metric
          icon={Zap}
          label="TOTAL ENERGY DELIVERED"
          value={loading ? "..." : `${formatNumber(totalEnergy)} kWh`}
          detail={`${formatNumber(completedEnergy)} kWh completed`}
        />

        <Metric
          icon={IndianRupee}
          label="TOTAL CHARGING COST"
          value={loading ? "..." : formatCurrency(totalCost)}
          detail="Recorded charging expenditure"
        />

        <Metric
          icon={Gauge}
          label="AVERAGE ENERGY / SESSION"
          value={loading ? "..." : `${formatNumber(averageEnergy)} kWh`}
          detail={`${totalSessions} recorded sessions`}
        />

        <Metric
          icon={TrendingDown}
          label="ACTIVE SESSION ENERGY"
          value={loading ? "..." : `${formatNumber(activeEnergy)} kWh`}
          detail="Energy in active charging sessions"
        />
      </div>

      <div className="ep-chart-grid">
        <section className="ep-panel">
          <div className="ep-panel-heading">
            <div>
              <h2>Charging energy & cost</h2>
              <p>Energy delivered and cost for each recorded session</p>
            </div>
          </div>

          {loading ? (
            <div className="ep-empty">Loading charging records...</div>
          ) : chartData.length === 0 ? (
            <div className="ep-empty">
              No charging sessions are available yet.
            </div>
          ) : (
            <div className="ep-chart">
              <ResponsiveContainer width="100%" height={300}>
                <ComposedChart
                  data={chartData}
                  margin={{ top: 15, right: 15, left: 0, bottom: 10 }}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="name"
                    tick={{ fontSize: 11 }}
                    interval={0}
                    angle={-10}
                    textAnchor="end"
                    height={55}
                  />
                  <YAxis
                    yAxisId="energy"
                    tick={{ fontSize: 11 }}
                    label={{
                      value: "Energy (kWh)",
                      angle: -90,
                      position: "insideLeft",
                      fontSize: 11,
                    }}
                  />
                  <YAxis
                    yAxisId="cost"
                    orientation="right"
                    tick={{ fontSize: 11 }}
                    tickFormatter={(value) => `₹${value}`}
                  />
                  <Tooltip
                    formatter={(value, name) => [
                      name === "Cost"
                        ? formatCurrency(value)
                        : `${formatNumber(value)} kWh`,
                      name,
                    ]}
                  />
                  <Legend />
                  <Bar
                    yAxisId="energy"
                    dataKey="energy"
                    name="Energy"
                    fill="#6d8981"
                    radius={[5, 5, 0, 0]}
                  />
                  <Line
                    yAxisId="cost"
                    dataKey="cost"
                    name="Cost"
                    stroke="#542638"
                    strokeWidth={2}
                    dot={{ r: 4 }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="ep-panel">
          <div className="ep-panel-heading">
            <div>
              <h2>Energy by vehicle</h2>
              <p>Recorded energy consumption per vehicle model</p>
            </div>
          </div>

          {loading ? (
            <div className="ep-empty">Loading vehicle data...</div>
          ) : vehicleBreakdown.length === 0 ? (
            <div className="ep-empty">No vehicle energy records available.</div>
          ) : (
            <div className="ep-chart">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart
                  data={vehicleBreakdown}
                  layout="vertical"
                  margin={{ top: 10, right: 20, left: 10, bottom: 10 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis
                    type="category"
                    dataKey="vehicle"
                    width={105}
                    tick={{ fontSize: 11 }}
                  />
                  <Tooltip
                    formatter={(value) => [
                      `${formatNumber(value)} kWh`,
                      "Energy",
                    ]}
                  />
                  <Bar
                    dataKey="energy"
                    name="Energy"
                    fill="#b18b64"
                    radius={[0, 5, 5, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>
      </div>

      <section className="ep-panel ep-table">
        <div className="ep-panel-heading">
          <div>
            <h2>Vehicle energy breakdown</h2>
            <p>Charging records retrieved from the FastFleet backend</p>
          </div>
        </div>

        <div className="ep-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Vehicle model</th>
                <th>Sessions</th>
                <th>Energy delivered</th>
                <th>Charging cost</th>
              </tr>
            </thead>

            <tbody>
              {vehicleBreakdown.map((item) => (
                <tr key={item.vehicle}>
                  <td>{item.vehicle}</td>
                  <td>{item.sessions}</td>
                  <td>{formatNumber(item.energy)} kWh</td>
                  <td>{formatCurrency(item.cost)}</td>
                </tr>
              ))}

              {!loading && vehicleBreakdown.length === 0 && (
                <tr>
                  <td colSpan="4">No charging records available.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="ep-panel ep-table">
        <div className="ep-panel-heading">
          <div>
            <h2>Charging session records</h2>
            <p>Individual sessions and their charging stations</p>
          </div>
        </div>

        <div className="ep-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Vehicle</th>
                <th>Station</th>
                <th>Energy</th>
                <th>Cost</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              {sessions.map((session) => (
                <tr key={session.id}>
                  <td>
                    {session.vehicle_number || session.vehicle_model || "—"}
                  </td>
                  <td>{session.station_code || "—"}</td>
                  <td>{formatNumber(session.energy_kwh)} kWh</td>
                  <td>{formatCurrency(session.cost)}</td>
                  <td>{session.status || "—"}</td>
                </tr>
              ))}

              {!loading && sessions.length === 0 && (
                <tr>
                  <td colSpan="5">No charging sessions available.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <div className="ep-note">
        <Zap size={17} />
        <span>
          Energy and charging costs are based on simulated demonstration
          records from the FastFleet backend, not live EV measurements.
          Vehicle efficiency and energy optimisation metrics are not yet
          available.
        </span>
      </div>
    </div>
  );
}
