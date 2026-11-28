
import { useEffect, useMemo, useState } from "react";
import { RefreshCw, BatteryCharging, AlertTriangle } from "lucide-react";
import "./BatteryIntelligence.css";

const API = "/api";

function getArray(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.vehicles)) return data.vehicles;
  if (Array.isArray(data?.readings)) return data.readings;
  if (Array.isArray(data?.items)) return data.items;
  return [];
}

function BatteryIntelligence() {
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [selectedId, setSelectedId] = useState(null);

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

  useEffect(() => {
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
          : alert.message || alert.description || alert.alert_type || "Battery alert",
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
    value === null || value === undefined || !Number.isFinite(Number(value))
      ? "—"
      : `${Number(value).toFixed(1)}${suffix}`;

  const selectedReading = selectedVehicle?.reading;

  return (
    <div className="fleet-page">
      <div className="page-heading">
        <span>03</span>
        <h1>
          Battery <i>intelligence centre</i>
        </h1>
        <p>
          Battery condition and telemetry from registered backend vehicles.
        </p>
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
                      <strong>{formatMetric(selectedReading.temperature, " °C")}</strong>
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
                      <strong>{formatMetric(selectedReading.range_km, " km")}</strong>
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
                  <p>No battery telemetry is available for this vehicle yet.</p>
                  <small>
                    Use the backend simulation endpoint to generate demonstration readings.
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

        <section className="fleet-card health-card">
          <h4>SOC VS SOH, REGISTERED VEHICLES</h4>

          {readings.length ? (
            <div
              className="scatter-chart"
              style={{ position: "relative", minHeight: "180px" }}
            >
              {readings.map((reading, index) => (
                <div
                  key={`${reading.vehicle_number}-${index}`}
                  title={`${reading.vehicle_number}: SOC ${reading.soc ?? "—"}%, SOH ${reading.soh ?? "—"}%`}
                  style={{
                    position: "absolute",
                    left: `${Math.max(5, Math.min(90, Number(reading.soc) || 5))}%`,
                    bottom: `${Math.max(5, Math.min(85, Number(reading.soh) || 5))}%`,
                    width: "10px",
                    height: "10px",
                    borderRadius: "50%",
                    background: "#77958c",
                    border: "2px solid #542638",
                  }}
                />
              ))}
            </div>
          ) : (
            <p className="ff-empty">
              No telemetry readings available for this chart.
            </p>
          )}

          <h4>BATTERY HEALTH DISTRIBUTION</h4>

          <div className="health-bars">
            {healthDistribution.map((item) => (
              <div key={item.label}>
                <div
                  style={{
                    height: `${readings.length ? (item.value / readings.length) * 100 : 0}%`,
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
                  <strong>
                    {formatMetric(vehicle.soc, "%")}
                  </strong>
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
                <div className="low-battery-row" key={`${alert.vehicle}-${index}`}>
                  <div>
                    <strong>{alert.vehicle}</strong>
                    <small>{alert.detail}</small>
                  </div>
                </div>
              ))
            ) : (
              <p className="ff-empty">No battery alerts returned by the backend.</p>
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
                        width: `${Math.max(0, Math.min(100, Number(reading.soh) || 0))}%`,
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
            This view uses the latest available backend readings. Historical degradation
            requires stored readings over time.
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

          <p style={{ fontSize: "10px", color: "#81776d", textAlign: "center" }}>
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
                      height: `${(item.value / maxTemperatureCount) * 130}px`,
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
            TEMPERATURE RANGE (°C) · {formatMetric(averageTemperature, " °C")} AVERAGE
          </p>
        </section>
      </div>

      <p
        style={{
          fontSize: "10px",
          color: "#81776d",
          marginTop: "18px",
          lineHeight: 1.6,
        }}
      >
        Battery readings are demonstration/simulated telemetry supplied by the
        FastFleet backend. They are not measurements from physical EV battery
        hardware. Charts only use readings returned by the backend.
      </p>
    </div>
  );
}

export default BatteryIntelligence;
