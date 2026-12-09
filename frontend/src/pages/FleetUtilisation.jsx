
import { useEffect, useMemo, useState } from "react";
import {
  RefreshCw,
  Truck,
  Activity,
  BatteryCharging,
  AlertCircle,
} from "lucide-react";
import "./FleetUtilisation.css";
import { useFleetRefresh } from "../components/useFleetRefresh";

const API = "/api";

function formatNumber(value, digits = 1) {
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString("en-IN", {
        maximumFractionDigits: digits,
      })
    : "—";
}

function formatCurrency(value) {
  const number = Number(value);
  return Number.isFinite(number)
    ? `₹${number.toLocaleString("en-IN", {
        maximumFractionDigits: 2,
      })}`
    : "—";
}

function FleetUtilisation() {
  const [utilisationData, setUtilisationData] = useState(null);
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadFleetData() {
    try {
      setLoading(true);
      setError("");

      const [utilisationResponse, performanceResponse] =
        await Promise.all([
          fetch(`${API}/analytics/utilisation`),
          fetch(`${API}/analytics/vehicle-performance`),
        ]);

      if (!utilisationResponse.ok || !performanceResponse.ok) {
        throw new Error("Unable to load fleet analytics.");
      }

      const utilisation = await utilisationResponse.json();
      const performance = await performanceResponse.json();

      setUtilisationData(utilisation);
      setVehicles(
        Array.isArray(performance.vehicles)
          ? performance.vehicles
          : []
      );
    } catch (err) {
      setError(err.message || "Unable to connect to the backend.");
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadFleetData);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadFleetData();
  }, []);

  const totalVehicles = Number(
    utilisationData?.total_vehicles || 0
  );

  const activeVehicles = Number(
    utilisationData?.active_vehicles || 0
  );

  const chargingVehicles = Number(
    utilisationData?.charging_vehicles || 0
  );

  const maintenanceVehicles = Number(
    utilisationData?.maintenance_vehicles || 0
  );

  const idleVehicles = Number(
    utilisationData?.idle_vehicles || 0
  );

  const utilisation = Number(
    utilisationData?.fleet_utilisation_percentage || 0
  );

  const vehicleCategories = useMemo(() => {
    const grouped = {};

    vehicles.forEach((vehicle) => {
      const category = vehicle.model || "Other";

      if (!grouped[category]) {
        grouped[category] = {
          category,
          total: 0,
          active: 0,
          energy: 0,
          cost: 0,
        };
      }

      grouped[category].total += 1;

      if (
        String(vehicle.status || "").toLowerCase() === "active"
      ) {
        grouped[category].active += 1;
      }

      grouped[category].energy += Number(
        vehicle.energy_consumed_kwh || 0
      );

      grouped[category].cost += Number(
        vehicle.charging_cost || 0
      );
    });

    return Object.values(grouped);
  }, [vehicles]);

  const totalEnergy = vehicles.reduce(
    (sum, vehicle) =>
      sum + Number(vehicle.energy_consumed_kwh || 0),
    0
  );

  const totalChargingCost = vehicles.reduce(
    (sum, vehicle) =>
      sum + Number(vehicle.charging_cost || 0),
    0
  );

  return (
    <div className="fleet-utilisation-page">
      <div className="fu-heading">
        <div>
          <span className="fu-eyebrow">
            FLEET ANALYTICS / 07
          </span>

          <p>
            Monitor registered vehicles, operational status and
            vehicle-level performance.
          </p>
        </div>

        <button
          type="button"
          className="fu-refresh"
          onClick={loadFleetData}
          disabled={loading}
        >
          <RefreshCw size={15} />
          {loading ? "Refreshing..." : "Refresh"}
        </button>
      </div>

      {error && (
        <div className="fu-footnote">
          <AlertCircle size={16} />
          {error}
        </div>
      )}

      <div className="fu-summary-grid">
        <div className="fu-card">
          <span className="fu-card-label">
            TOTAL VEHICLES
          </span>
          <h3>{loading ? "..." : totalVehicles}</h3>
          <p>Registered fleet</p>
        </div>

        <div className="fu-card">
          <span className="fu-card-label">
            ACTIVE VEHICLES
          </span>
          <h3 className="fu-green">
            {loading ? "..." : activeVehicles}
          </h3>
          <p>Currently operational</p>
        </div>

        <div className="fu-card">
          <span className="fu-card-label">
            IDLE VEHICLES
          </span>
          <h3 className="fu-orange">
            {loading ? "..." : idleVehicles}
          </h3>
          <p>Not currently operational</p>
        </div>

        <div className="fu-card">
          <span className="fu-card-label">
            FLEET UTILISATION
          </span>
          <h3>
            {loading ? "..." : `${formatNumber(utilisation)}%`}
          </h3>

          <div className="fu-progress-track">
            <div
              className="fu-progress-fill"
              style={{
                width: `${Math.max(0, Math.min(100, utilisation))}%`,
              }}
            />
          </div>

          <p>Operational fleet percentage</p>
        </div>
      </div>

      <section className="fu-panel">
        <div className="fu-panel-heading">
          <div>
            <span className="fu-section-label">
              OPERATIONAL STATUS
            </span>
            <h3>Fleet Status Overview</h3>
          </div>

          <span className="fu-total-label">
            {totalVehicles} vehicles
          </span>
        </div>

        <div className="fu-category-list">
          {[
            {
              label: "Active",
              value: activeVehicles,
              color: "fu-category-fill",
            },
            {
              label: "Charging",
              value: chargingVehicles,
              color: "fu-category-fill",
            },
            {
              label: "Under Maintenance",
              value: maintenanceVehicles,
              color: "fu-category-fill",
            },
            {
              label: "Idle",
              value: idleVehicles,
              color: "fu-category-fill",
            },
          ].map((item) => (
            <div className="fu-category-row" key={item.label}>
              <div className="fu-category-info">
                <span>{item.label}</span>
                <strong>{item.value} vehicles</strong>
              </div>

              <div className="fu-progress-track">
                <div
                  className={item.color}
                  style={{
                    width: `${
                      totalVehicles
                        ? (item.value / totalVehicles) * 100
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="fu-summary-grid">
        <div className="fu-card">
          <span className="fu-card-label">
            <BatteryCharging size={14} /> ENERGY CONSUMED
          </span>
          <h3>{loading ? "..." : `${formatNumber(totalEnergy)} kWh`}</h3>
          <p>From recorded charging sessions</p>
        </div>

        <div className="fu-card">
          <span className="fu-card-label">
            <Activity size={14} /> CHARGING EXPENDITURE
          </span>
          <h3>{loading ? "..." : formatCurrency(totalChargingCost)}</h3>
          <p>Recorded charging cost</p>
        </div>
      </div>

      <section className="fu-panel">
        <div className="fu-panel-heading">
          <div>
            <span className="fu-section-label">
              VEHICLE DISTRIBUTION
            </span>
            <h3>Registered Vehicle Models</h3>
          </div>

          <span className="fu-total-label">
            {vehicleCategories.length} models
          </span>
        </div>

        <div className="fu-category-list">
          {vehicleCategories.map((item) => (
            <div className="fu-category-row" key={item.category}>
              <div className="fu-category-info">
                <span>{item.category}</span>
                <strong>{item.total} vehicles</strong>
              </div>

              <div className="fu-progress-track">
                <div
                  className="fu-category-fill"
                  style={{
                    width: `${
                      totalVehicles
                        ? (item.total / totalVehicles) * 100
                        : 0
                    }%`,
                  }}
                />
              </div>
            </div>
          ))}

          {!loading && vehicleCategories.length === 0 && (
            <p>No registered vehicle records available.</p>
          )}
        </div>
      </section>

      <section className="fu-panel">
        <div className="fu-panel-heading">
          <div>
            <span className="fu-section-label">
              PERFORMANCE DETAILS
            </span>
            <h3>Vehicle Performance</h3>
          </div>

          <span className="fu-total-label">
            Database records
          </span>
        </div>

        <div className="fu-table-wrapper">
          <table className="fu-table">
            <thead>
              <tr>
                <th>Vehicle</th>
                <th>Model</th>
                <th>Status</th>
                <th>Battery SOC</th>
                <th>Battery SOH</th>
                <th>Range</th>
                <th>Energy</th>
                <th>Charging Cost</th>
              </tr>
            </thead>

            <tbody>
              {vehicles.map((vehicle) => (
                <tr key={vehicle.vehicle_id}>
                  <td>{vehicle.vehicle_number}</td>
                  <td>{vehicle.model}</td>
                  <td>{vehicle.status}</td>

                  <td>
                    {vehicle.battery_data_available
                      ? `${formatNumber(vehicle.battery_soc)}%`
                      : "—"}
                  </td>

                  <td>
                    {vehicle.battery_data_available
                      ? `${formatNumber(vehicle.battery_soh)}%`
                      : "—"}
                  </td>

                  <td>
                    {vehicle.battery_data_available
                      ? `${formatNumber(vehicle.estimated_range_km)} km`
                      : "—"}
                  </td>

                  <td>
                    {formatNumber(vehicle.energy_consumed_kwh)} kWh
                  </td>

                  <td>
                    {formatCurrency(vehicle.charging_cost)}
                  </td>
                </tr>
              ))}

              {!loading && vehicles.length === 0 && (
                <tr>
                  <td colSpan="8">
                    No vehicle performance records available.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <p className="fu-footnote">
        <Truck size={15} />
        Fleet status and performance are retrieved from the FastFleet
        backend. Battery and energy readings include simulated
        demonstration telemetry, not live EV measurements. Historical
        weekly utilisation data is not currently available.
      </p>
    </div>
  );
}

export default FleetUtilisation;
