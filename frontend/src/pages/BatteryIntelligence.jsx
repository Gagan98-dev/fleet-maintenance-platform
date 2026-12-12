
import { useEffect, useMemo, useState } from "react";
import {
  RefreshCw,
  BatteryCharging,
  AlertTriangle,
  ShieldCheck,
  Activity,
} from "lucide-react";
import "./BatteryIntelligence.css";
import { useFleetRefresh } from "../components/useFleetRefresh";

const API = "/api";

function getArray(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.vehicles)) return data.vehicles;
  if (Array.isArray(data?.readings)) return data.readings;
  if (Array.isArray(data?.items)) return data.items;
  if (Array.isArray(data?.predictions)) return data.predictions;
  return [];
}

function BatteryIntelligence() {
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [selectedId, setSelectedId] = useState(null);

  // Battery ML states
  const [anomalyData, setAnomalyData] = useState([]);
  const [anomalyModelInfo, setAnomalyModelInfo] = useState(null);
  const [anomalyError, setAnomalyError] = useState("");

  async function loadBatteryData() {
    setLoading(true);
    setError("");

    try {
      const [overviewResponse, telemetryResponse] = await Promise.all([
        fetch(`${API}/battery/overview`),
        fetch(`${API}/battery/telemetry?limit=100`),
      ]);

      if (!overviewResponse.ok) {
        throw new Error("Could not load battery overview.");
      }

      if (!telemetryResponse.ok) {
        throw new Error("Could not load battery telemetry.");
      }

      const overview = await overviewResponse.json();
      const telemetryData = await telemetryResponse.json();

      const registeredVehicles = getArray(overview);
      const telemetryReadings = getArray(telemetryData);

      const latestReadingByVehicle = new Map();

      telemetryReadings.forEach((reading) => {
        const id = reading.vehicle_id;

        if (id !== undefined && id !== null) {
          const previous = latestReadingByVehicle.get(id);

          if (
            !previous ||
            new Date(reading.recorded_at || 0) >=
              new Date(previous.recorded_at || 0)
          ) {
            latestReadingByVehicle.set(id, reading);
          }
        }
      });

      const normalizedVehicles = registeredVehicles.map((vehicle) => {
        const overviewReading =
          vehicle.battery_reading_response ||
          vehicle.latest_reading ||
          vehicle.battery_reading ||
          null;

        const telemetryReading =
          latestReadingByVehicle.get(vehicle.id) ||
          latestReadingByVehicle.get(vehicle.vehicle_id);

        const reading = overviewReading || telemetryReading;

        return {
          id: vehicle.id ?? vehicle.vehicle_id,
          vehicle_number:
            vehicle.vehicle_number ||
            vehicle.registration_number ||
            `Vehicle ${vehicle.id ?? ""}`,
          model: vehicle.model || "Model not available",
          reading,
        };
      });

      setVehicles(normalizedVehicles);
      setLastUpdated(new Date());

      // Fetch Battery Anomaly ML predictions independently
      try {
        const anomalyResponse = await fetch(
          `${API}/battery/anomaly-detection`
        );

        if (!anomalyResponse.ok) {
          throw new Error("Could not load battery anomaly predictions.");
        }

        const anomalyResult = await anomalyResponse.json();

        setAnomalyData(
          getArray(anomalyResult?.analyses || anomalyResult?.predictions)
        );
        setAnomalyModelInfo(anomalyResult.model_info || null);
        setAnomalyError("");
      } catch (err) {
        console.error("Battery ML error:", err);
        setAnomalyError(err.message);
        setAnomalyData([]);
      }

      if (
        selectedId &&
        !normalizedVehicles.some((vehicle) => vehicle.id === selectedId)
      ) {
        setSelectedId(null);
      }
    } catch (err) {
      console.error("Battery data error:", err);
      setError(err.message || "Unable to connect to battery APIs.");
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadBatteryData);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadBatteryData();
  }, []);

  const vehiclesWithReadings = useMemo(
    () => vehicles.filter((vehicle) => vehicle.reading),
    [vehicles]
  );

  const selectedVehicle =
    vehicles.find((vehicle) => vehicle.id === selectedId) ||
    vehiclesWithReadings[0] ||
    vehicles[0] ||
    null;

  const readings = vehiclesWithReadings.map((vehicle) => ({
    ...vehicle.reading,
    vehicle_number: vehicle.vehicle_number,
    vehicle_model: vehicle.model,
  }));

  const average = (field) => {
    const values = readings
      .map((reading) => Number(reading[field]))
      .filter((value) => Number.isFinite(value));

    if (!values.length) return null;

    return values.reduce((sum, value) => sum + value, 0) / values.length;
  };

  const averageSoc = average("soc");
  const averageSoh = average("soh");
  const averageTemperature = average("temperature");

  const lowBattery = readings.filter(
    (reading) => Number(reading.soc) <= 20
  );

  const alerts = readings.flatMap((reading) => {
    const readingAlerts = Array.isArray(reading.alerts)
      ? reading.alerts
      : [];

    return readingAlerts.map((alert) => ({
      vehicle: reading.vehicle_number,
      detail:
        typeof alert === "string"
          ? alert
          : alert.message ||
            alert.description ||
            alert.alert_type ||
            "Battery alert",
    }));
  });

  const healthDistribution = [
    { label: "<80%", min: 0, max: 80 },
    { label: "80–84%", min: 80, max: 85 },
    { label: "85–89%", min: 85, max: 90 },
    { label: "90–94%", min: 90, max: 95 },
    { label: "95%+", min: 95, max: Infinity },
  ].map((bucket) => ({
    ...bucket,
    value: readings.filter((reading) => {
      const soh = Number(reading.soh);
      return Number.isFinite(soh) && soh >= bucket.min && soh < bucket.max;
    }).length,
  }));

  const temperatureDistribution = [
    { label: "Below 30", min: -Infinity, max: 30 },
    { label: "30–35", min: 30, max: 35 },
    { label: "35–40", min: 35, max: 40 },
    { label: "40–45", min: 40, max: 45 },
    { label: "45+", min: 45, max: Infinity },
  ].map((bucket) => ({
    ...bucket,
    value: readings.filter((reading) => {
      const temperature = Number(reading.temperature);
      return (
        Number.isFinite(temperature) &&
        temperature >= bucket.min &&
        temperature < bucket.max
      );
    }).length,
  }));

  const maxTemperatureCount = Math.max(
    1,
    ...temperatureDistribution.map((item) => item.value)
  );

  const formatMetric = (value, suffix = "") =>
    value === null ||
    value === undefined ||
    !Number.isFinite(Number(value))
      ? "—"
      : `${Number(value).toFixed(1)}${suffix}`;

  const selectedReading = selectedVehicle?.reading;

  // ML prediction counts
  const normalCount = anomalyData.filter(
    (item) => String(item.category || "").toLowerCase() === "normal"
  ).length;

  const warningCount = anomalyData.filter(
    (item) => String(item.category || "").toLowerCase() === "warning"
  ).length;

  const anomalyCount = anomalyData.filter(
    (item) => String(item.category || "").toLowerCase() === "anomaly"
  ).length;

  const getAnomalyColor = (category) => {
    const value = String(category || "").toLowerCase();

    if (value === "anomaly") return "#853b50";
    if (value === "warning") return "#ac845e";
    return "#66847e";
  };

  const getFactors = (item) => {
    if (Array.isArray(item.factors)) return item.factors;
    if (Array.isArray(item.contributing_factors)) {
      return item.contributing_factors;
    }
    return [];
  };

  const getRecommendations = (item) => {
    if (Array.isArray(item.recommendations)) {
      return item.recommendations;
    }
    return [];
  };

  return (
    <div className="fleet-page battery-page">
      <div className="page-heading">
        <span>03</span>
        <div className="page-heading-copy">
          <p>
            Battery condition and telemetry from registered backend vehicles.
          </p>
        </div>
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "12px",
          marginBottom: "20px",
          fontSize: "11px",
          color: "#81776d",
        }}
      >
        <div>
          <strong style={{ color: "#542638" }}>
            BACKEND VEHICLES · {vehicles.length}
          </strong>
          {"  "} | {"  "}
          TELEMETRY AVAILABLE · {vehiclesWithReadings.length}
          {lastUpdated && (
            <span>
              {"  "} | {"  "}
              UPDATED {lastUpdated.toLocaleTimeString("en-IN")}
            </span>
          )}
        </div>

        <button
          onClick={loadBatteryData}
          disabled={loading}
          style={{
            display: "flex",
            alignItems: "center",
            gap: "7px",
            padding: "9px 13px",
            border: "1px solid #d8cdbb",
            borderRadius: "6px",
            background: "#faf7f0",
            color: "#542638",
            cursor: loading ? "wait" : "pointer",
            fontSize: "11px",
            fontWeight: 600,
          }}
        >
          <RefreshCw size={13} />
          {loading ? "LOADING..." : "REFRESH BATTERY DATA"}
        </button>
      </div>

      {error && (
        <div
          style={{
            padding: "14px",
            marginBottom: "18px",
            background: "#f8e9e7",
            color: "#853b50",
            borderRadius: "7px",
            fontSize: "13px",
          }}
        >
          <strong>Battery API connection issue:</strong> {error}
        </div>
      )}

      <div className="battery-grid">
        <section className="fleet-card battery-inspector">
          <h4>PACK INSPECTOR</h4>

          {selectedVehicle ? (
            <>
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: "8px",
                  margin: "12px 0 18px",
                }}
              >
                {vehicles.map((vehicle) => (
                  <button
                    key={vehicle.id}
                    className={
                      selectedVehicle.id === vehicle.id
                        ? "ff-battery-vehicle-selected"
                        : ""
                    }
                    onClick={() => setSelectedId(vehicle.id)}
                    style={{
                      padding: "8px 10px",
                      borderRadius: "5px",
                      border:
                        selectedVehicle.id === vehicle.id
                          ? "1px solid #542638"
                          : "1px solid #ddd2c1",
                      background:
                        selectedVehicle.id === vehicle.id
                          ? "#542638"
                          : "#faf7f0",
                      color:
                        selectedVehicle.id === vehicle.id
                          ? "#fff"
                          : "#542638",
                      fontSize: "11px",
                      cursor: "pointer",
                    }}
                  >
                    {vehicle.vehicle_number}
                  </button>
                ))}
              </div>

              <h3>{selectedVehicle.vehicle_number}</h3>
              <p style={{ fontSize: "12px", color: "#81776d" }}>
                {selectedVehicle.model}
              </p>

              {selectedReading ? (
                <>
                  <div className="battery-tabs">
                    <button className="selected">BATTERY TELEMETRY</button>
                  </div>

                  <div className="battery-stats">
                    <div>
                      <small>STATE OF CHARGE</small>
                      <strong>{formatMetric(selectedReading.soc, "%")}</strong>
                    </div>
                    <div>
                      <small>STATE OF HEALTH</small>
                      <strong>{formatMetric(selectedReading.soh, "%")}</strong>
                    </div>
                    <div>
                      <small>PACK TEMPERATURE</small>
                      <strong>
                        {formatMetric(selectedReading.temperature, " °C")}
                      </strong>
                    </div>
                    <div>
                      <small>VOLTAGE</small>
                      <strong>{formatMetric(selectedReading.voltage, " V")}</strong>
                    </div>
                    <div>
                      <small>CURRENT</small>
                      <strong>{formatMetric(selectedReading.current, " A")}</strong>
                    </div>
                    <div>
                      <small>ESTIMATED RANGE</small>
                      <strong>
                        {formatMetric(selectedReading.range_km, " km")}
                      </strong>
                    </div>
                  </div>

                  <p
                    style={{
                      marginTop: "18px",
                      fontSize: "10px",
                      color: "#81776d",
                    }}
                  >
                    Source: {selectedReading.source || "Backend telemetry"}
                  </p>
                </>
              ) : (
                <div className="ff-empty" style={{ marginTop: "20px" }}>
                  <BatteryCharging size={22} />
                  <p>
                    No battery telemetry is available for this vehicle yet.
                  </p>
                  <small>
                    Use the backend simulation endpoint to generate
                    demonstration readings.
                  </small>
                </div>
              )}
            </>
          ) : (
            <div className="ff-empty">
              {loading
                ? "Loading registered vehicles..."
                : "No vehicles were returned by the battery API."}
            </div>
          )}
        </section>

        {/* SOC VS SOH GRAPH AND BATTERY HEALTH DISTRIBUTION */}
        <section className="fleet-card health-card">
          <h4>SOC VS SOH, REGISTERED VEHICLES</h4>

          {readings.some(
            (reading) =>
              Number.isFinite(Number(reading.soc)) &&
              Number.isFinite(Number(reading.soh))
          ) ? (
            <div className="scatter-chart-wrapper">
              <div className="scatter-y-axis-title">SOH (%)</div>

              <div className="scatter-chart-content">
                <div className="scatter-y-ticks">
                  {[100, 80, 60, 40, 20, 0].map((value) => (
                    <span key={value}>{value}</span>
                  ))}
                </div>

                <div className="scatter-plot">
                  {[0, 20, 40, 60, 80, 100].map((value) => (
                    <div
                      key={`grid-${value}`}
                      className="scatter-grid-line"
                      style={{ bottom: `${value}%` }}
                    />
                  ))}

                  {[0, 20, 40, 60, 80, 100].map((value) => (
                    <div
                      key={`vertical-${value}`}
                      className="scatter-grid-vertical"
                      style={{ left: `${value}%` }}
                    />
                  ))}

                  {readings.map((reading, index) => {
                    const soc = Number(reading.soc);
                    const soh = Number(reading.soh);

                    if (
                      !Number.isFinite(soc) ||
                      !Number.isFinite(soh)
                    ) {
                      return null;
                    }

                    return (
                      <div
                        key={`${reading.vehicle_number}-${index}`}
                        className="scatter-point"
                        title={`${reading.vehicle_number} | SOC: ${soc}% | SOH: ${soh}%`}
                        style={{
                          left: `${Math.max(0, Math.min(100, soc))}%`,
                          bottom: `${Math.max(0, Math.min(100, soh))}%`,
                        }}
                      />
                    );
                  })}
                </div>
              </div>

              <div className="scatter-x-axis">
                {[0, 20, 40, 60, 80, 100].map((value) => (
                  <span key={value}>{value}</span>
                ))}
              </div>

              <div className="scatter-x-axis-title">
                STATE OF CHARGE (SOC %)
              </div>

              <p className="scatter-chart-note">
                Each point represents one registered vehicle. Hover over a
                point to view its vehicle number, SOC and SOH.
              </p>
            </div>
          ) : (
            <p className="ff-empty">
              No valid SOC and SOH telemetry readings are available for this
              chart.
            </p>
          )}

          <h4>BATTERY HEALTH DISTRIBUTION</h4>

          <div className="health-bars">
            {healthDistribution.map((item) => (
              <div key={item.label}>
                <div
                  style={{
                    height: `${
                      readings.length
                        ? (item.value / readings.length) * 100
                        : 0
                    }%`,
                    minHeight: item.value ? "4px" : "0",
                  }}
                />
                <small>{item.label}</small>
                <small>{item.value}</small>
              </div>
            ))}
          </div>
        </section>

        <section className="fleet-card low-battery">
          <h4>LOW BATTERY VEHICLES · {lowBattery.length}</h4>

          {lowBattery.length ? (
            lowBattery.map((vehicle) => (
              <div className="low-battery-row" key={vehicle.vehicle_number}>
                <div>
                  <strong>{formatMetric(vehicle.soc, "%")}</strong>
                  <small>{vehicle.vehicle_number}</small>
                </div>
                <span>{formatMetric(vehicle.temperature, " °C")}</span>
              </div>
            ))
          ) : (
            <p className="ff-empty">
              {readings.length
                ? "No vehicles currently have a reported battery level of 20% or below."
                : "Low-battery status will appear when telemetry is available."}
            </p>
          )}

          <div style={{ marginTop: "18px" }}>
            <h4>
              <AlertTriangle
                size={13}
                style={{ display: "inline", marginRight: "5px" }}
              />
              REPORTED BATTERY ALERTS · {alerts.length}
            </h4>

            {alerts.length ? (
              alerts.map((alert, index) => (
                <div
                  className="low-battery-row"
                  key={`${alert.vehicle}-${index}`}
                >
                  <div>
                    <strong>{alert.vehicle}</strong>
                    <small>{alert.detail}</small>
                  </div>
                </div>
              ))
            ) : (
              <p className="ff-empty">
                No battery alerts returned by the backend.
              </p>
            )}
          </div>
        </section>
      </div>

      <div className="battery-bottom">
        <section className="fleet-card degradation-card">
          <h4>BATTERY HEALTH BY REGISTERED VEHICLE</h4>

          {readings.length ? (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: "20px",
                marginTop: "25px",
              }}
            >
              {readings.map((reading) => (
                <div
                  key={reading.vehicle_number}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "110px minmax(0, 1fr) 45px",
                    alignItems: "center",
                    gap: "12px",
                    fontSize: "11px",
                  }}
                >
                  <span style={{ color: "#542638", fontWeight: 600 }}>
                    {reading.vehicle_number}
                  </span>

                  <div
                    style={{
                      height: "10px",
                      background: "#e8e1d6",
                      borderRadius: "20px",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${Math.max(
                          0,
                          Math.min(100, Number(reading.soh) || 0)
                        )}%`,
                        height: "100%",
                        background: "#77958c",
                      }}
                    />
                  </div>

                  <strong>{formatMetric(reading.soh, "%")}</strong>
                </div>
              ))}
            </div>
          ) : (
            <p className="ff-empty" style={{ marginTop: "20px" }}>
              Historical battery health data is not available yet.
            </p>
          )}

          <p style={{ fontSize: "10px", color: "#81776d", marginTop: "22px" }}>
            This view uses the latest available backend readings. Historical
            degradation requires stored readings over time.
          </p>
        </section>

        <section className="fleet-card average-card">
          <h4>FLEET AVERAGES</h4>

          <div className="gauge">
            <strong>{formatMetric(averageSoc, "%")}</strong>
            <small>AVERAGE SOC</small>
          </div>

          <div className="gauge second-gauge">
            <strong>{formatMetric(averageSoh, "%")}</strong>
            <small>AVERAGE SOH</small>
          </div>

          <p
            style={{
              fontSize: "10px",
              color: "#81776d",
              textAlign: "center",
            }}
          >
            Based on {readings.length} vehicles with telemetry
          </p>
        </section>

        <section
          className="fleet-card temperature-card"
          style={{ display: "block", minWidth: 0 }}
        >
          <h4>PACK TEMPERATURE SPREAD</h4>

          <div
            className="bi-temperature-chart"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(5, minmax(0, 1fr))",
              alignItems: "end",
              gap: "12px",
              height: "190px",
              padding: "15px 5px 0",
              borderBottom: "1px solid #d8cdbb",
            }}
          >
            {temperatureDistribution.map((item) => (
              <div
                key={item.label}
                style={{
                  height: "100%",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "flex-end",
                  alignItems: "center",
                  minWidth: 0,
                }}
              >
                <div
                  style={{
                    height: "150px",
                    width: "100%",
                    display: "flex",
                    alignItems: "flex-end",
                    justifyContent: "center",
                  }}
                >
                  <div
                    style={{
                      width: "28px",
                      maxWidth: "75%",
                      height: `${
                        (item.value / maxTemperatureCount) * 130
                      }px`,
                      minHeight: item.value ? "3px" : "0",
                      background: "#713044",
                      borderRadius: "3px 3px 0 0",
                    }}
                  />
                </div>

                <small
                  style={{
                    fontSize: "10px",
                    marginTop: "9px",
                    whiteSpace: "nowrap",
                    color: "#81776d",
                  }}
                >
                  {item.label}
                </small>

                <small style={{ fontSize: "10px", color: "#542638" }}>
                  {item.value}
                </small>
              </div>
            ))}
          </div>

          <p
            style={{
              textAlign: "center",
              fontSize: "10px",
              color: "#81776d",
              marginTop: "12px",
            }}
          >
            TEMPERATURE RANGE (°C) · {formatMetric(averageTemperature, " °C")}{" "}
            AVERAGE
          </p>
        </section>
      </div>

      {/* BATTERY ML ANOMALY DETECTION SECTION */}
      <section
        className="fleet-card"
        style={{
          marginTop: "24px",
          padding: "24px",
          border: "1px solid #ddd2c1",
          borderRadius: "9px",
          background: "#faf7f0",
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "12px",
            marginBottom: "20px",
          }}
        >
          <div>
            <h3
              style={{
                color: "#542638",
                fontSize: "18px",
                margin: "0 0 6px",
              }}
            >
              <Activity
                size={18}
                style={{ display: "inline", marginRight: "8px" }}
              />
              ML Battery Anomaly Detection
            </h3>

            <p style={{ color: "#81776d", fontSize: "11px", margin: 0 }}>
              Machine learning analysis of battery telemetry patterns
            </p>
          </div>

          <span
            style={{
              padding: "7px 11px",
              borderRadius: "5px",
              background: "#eee5d9",
              color: "#542638",
              fontSize: "10px",
              fontWeight: 700,
            }}
          >
            ISOLATION FOREST
          </span>
        </div>

        {anomalyError && (
          <div
            style={{
              padding: "13px",
              borderRadius: "6px",
              background: "#f8e9e7",
              color: "#853b50",
              fontSize: "12px",
              marginBottom: "16px",
            }}
          >
            <strong>ML API connection issue:</strong> {anomalyError}
            <p style={{ margin: "6px 0 0" }}>
              Check that the backend anomaly-detection endpoint is running.
            </p>
          </div>
        )}

        {!anomalyError && anomalyData.length > 0 && (
          <>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
                gap: "12px",
                marginBottom: "22px",
              }}
            >
              {[
                {
                  label: "NORMAL",
                  count: normalCount,
                  color: "#66847e",
                },
                {
                  label: "WARNING",
                  count: warningCount,
                  color: "#ac845e",
                },
                {
                  label: "ANOMALY",
                  count: anomalyCount,
                  color: "#853b50",
                },
              ].map((item) => (
                <div
                  key={item.label}
                  style={{
                    padding: "16px",
                    border: "1px solid #e2d8c9",
                    borderRadius: "7px",
                    background: "#f3eee5",
                  }}
                >
                  <small
                    style={{
                      color: "#81776d",
                      fontSize: "10px",
                      fontWeight: 700,
                    }}
                  >
                    {item.label}
                  </small>

                  <div
                    style={{
                      fontSize: "27px",
                      fontWeight: 700,
                      color: item.color,
                      marginTop: "5px",
                    }}
                  >
                    {item.count}
                  </div>
                </div>
              ))}
            </div>

            <h4
              style={{
                color: "#542638",
                fontSize: "11px",
                marginBottom: "13px",
              }}
            >
              VEHICLE ANOMALY ANALYSIS
            </h4>

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                gap: "14px",
              }}
            >
              {anomalyData.map((item, index) => {
                const category = item.category || "Normal";
                const score = Number(item.anomaly_score);
                const color = getAnomalyColor(category);
                const factors = getFactors(item);
                const recommendations = getRecommendations(item);

                return (
                  <div
                    key={item.vehicle_id ?? item.vehicle_number ?? index}
                    style={{
                      border: "1px solid #e2d8c9",
                      borderLeft: `4px solid ${color}`,
                      borderRadius: "7px",
                      padding: "16px",
                      background: "#fdfbf6",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "8px",
                        flexWrap: "wrap",
                      }}
                    >
                      <strong style={{ color: "#542638", fontSize: "13px" }}>
                        {item.vehicle_number ||
                          item.registration_number ||
                          `Vehicle ${item.vehicle_id ?? index + 1}`}
                      </strong>

                      <span
                        style={{
                          color,
                          background: `${color}18`,
                          borderRadius: "4px",
                          padding: "5px 8px",
                          fontSize: "10px",
                          fontWeight: 700,
                        }}
                      >
                        {String(category).toUpperCase()}
                      </span>
                    </div>

                    <div style={{ marginTop: "16px" }}>
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                        }}
                      >
                        <small style={{ color: "#81776d", fontSize: "10px" }}>
                          ANOMALY SCORE
                        </small>

                        <strong style={{ color, fontSize: "20px" }}>
                          {Number.isFinite(score)
                            ? `${score.toFixed(1)}%`
                            : "—"}
                        </strong>
                      </div>

                      <div
                        style={{
                          height: "7px",
                          background: "#e8e1d6",
                          borderRadius: "10px",
                          overflow: "hidden",
                          marginTop: "8px",
                        }}
                      >
                        <div
                          style={{
                            height: "100%",
                            width: `${Math.max(
                              0,
                              Math.min(100, Number.isFinite(score) ? score : 0)
                            )}%`,
                            background: color,
                            borderRadius: "10px",
                          }}
                        />
                      </div>
                    </div>

                    <div style={{ marginTop: "17px" }}>
                      <small
                        style={{
                          color: "#542638",
                          fontWeight: 700,
                          fontSize: "10px",
                        }}
                      >
                        CONTRIBUTING FACTORS
                      </small>

                      {factors.length > 0 ? (
                        <ul
                          style={{
                            paddingLeft: "17px",
                            margin: "8px 0",
                            color: "#655b52",
                            fontSize: "11px",
                            lineHeight: 1.7,
                          }}
                        >
                          {factors.map((factor, factorIndex) => (
                            <li key={factorIndex}>
                              {typeof factor === "string"
                                ? factor
                                : factor.description ||
                                  factor.message ||
                                  JSON.stringify(factor)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p
                          style={{
                            color: "#81776d",
                            fontSize: "11px",
                          }}
                        >
                          No specific contributing factors reported.
                        </p>
                      )}
                    </div>

                    <div style={{ marginTop: "14px" }}>
                      <small
                        style={{
                          color: "#542638",
                          fontWeight: 700,
                          fontSize: "10px",
                        }}
                      >
                        RECOMMENDATIONS
                      </small>

                      {recommendations.length > 0 ? (
                        <ul
                          style={{
                            paddingLeft: "17px",
                            margin: "8px 0 0",
                            color: "#655b52",
                            fontSize: "11px",
                            lineHeight: 1.7,
                          }}
                        >
                          {recommendations.map((recommendation, recIndex) => (
                            <li key={recIndex}>
                              {typeof recommendation === "string"
                                ? recommendation
                                : recommendation.description ||
                                  recommendation.message ||
                                  JSON.stringify(recommendation)}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p
                          style={{
                            color: "#81776d",
                            fontSize: "11px",
                          }}
                        >
                          No recommendations returned.
                        </p>
                      )}
                    </div>

                    <p
                      style={{
                        margin: "13px 0 0",
                        fontSize: "10px",
                        color: "#81776d",
                      }}
                    >
                      Telemetry source: {item.source || "Backend telemetry"}
                    </p>
                  </div>
                );
              })}
            </div>
          </>
        )}

        {!anomalyError && anomalyData.length === 0 && (
          <div
            style={{
              padding: "25px 12px",
              textAlign: "center",
              color: "#81776d",
              fontSize: "12px",
            }}
          >
            <ShieldCheck
              size={25}
              style={{ display: "block", margin: "0 auto 10px" }}
            />
            {loading
              ? "Loading battery anomaly analysis..."
              : "No anomaly predictions are currently available."}
          </div>
        )}

        {anomalyModelInfo && (
          <div
            style={{
              marginTop: "22px",
              padding: "15px",
              background: "#f1eadf",
              borderRadius: "6px",
              fontSize: "11px",
              color: "#655b52",
              lineHeight: 1.7,
            }}
          >
            <strong style={{ color: "#542638" }}>
              MODEL INFORMATION
            </strong>

            <p style={{ margin: "7px 0 0" }}>
              Model:{" "}
              {anomalyModelInfo.model ||
                anomalyModelInfo.model_name ||
                "Isolation Forest"}
            </p>

            {anomalyModelInfo.training_samples !== undefined && (
              <p style={{ margin: "3px 0 0" }}>
                Training samples: {anomalyModelInfo.training_samples}
              </p>
            )}

            {anomalyModelInfo.training_data && (
              <p style={{ margin: "3px 0 0" }}>
                Training data: {anomalyModelInfo.training_data}
              </p>
            )}

            {anomalyModelInfo.score_description && (
              <p style={{ margin: "3px 0 0" }}>
                Score: {anomalyModelInfo.score_description}
              </p>
            )}

            {anomalyModelInfo.limitation && (
              <p style={{ margin: "7px 0 0" }}>
                Limitation: {anomalyModelInfo.limitation}
              </p>
            )}

            {anomalyModelInfo.limitations && (
              <p style={{ margin: "7px 0 0" }}>
                Limitations:{" "}
                {Array.isArray(anomalyModelInfo.limitations)
                  ? anomalyModelInfo.limitations.join(" ")
                  : anomalyModelInfo.limitations}
              </p>
            )}
          </div>
        )}

        <p
          style={{
            marginTop: "17px",
            color: "#81776d",
            fontSize: "10px",
            lineHeight: 1.6,
          }}
        >
          Experimental ML anomaly analysis using a synthetic demonstration
          baseline. Results are not validated against real-world EV battery
          failures and should not be treated as confirmed battery faults.
          Existing threshold-based battery alerts remain separate.
        </p>
      </section>

      <p
        style={{
          fontSize: "10px",
          color: "#81776d",
          marginTop: "18px",
          lineHeight: 1.6,
        }}
      >
        Battery readings are demonstration/simulated telemetry supplied by
        the FastFleet backend. They are not measurements from physical EV
        battery hardware. Charts only use readings returned by the backend.
      </p>
    </div>
  );
}

export default BatteryIntelligence;
