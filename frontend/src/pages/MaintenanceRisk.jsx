
import { useEffect, useMemo, useState } from "react";
import {
  Wrench,
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Activity,
  Search,
  Clock3,
  ShieldCheck,
  CircleAlert,
  RefreshCw,
  IndianRupee,
  BrainCircuit,
  TrendingUp,
  Gauge,
} from "lucide-react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";
import "./MaintenanceRisk.css";
import { useFleetRefresh } from "../components/useFleetRefresh";
import OperationalActionDesk from "../components/OperationalActionDesk";

const API = "/api";

function formatCurrency(value) {
  const number = Number(value);
  return Number.isFinite(number)
    ? `₹${number.toLocaleString("en-IN", {
        maximumFractionDigits: 2,
      })}`
    : "—";
}

function getArray(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.value)) return data.value;
  return [];
}

function MetricCard({ icon: Icon, label, value, note, tone }) {
  return (
    <div className="mr-metric">
      <div className={`mr-metric-icon ${tone}`}>
        <Icon size={19} />
      </div>
      <div className="mr-metric-label">{label}</div>
      <div className="mr-metric-value">{value}</div>
      <div className="mr-metric-note">{note}</div>
    </div>
  );
}

function getRiskClass(category) {
  const value = String(category || "").toLowerCase();

  if (value === "high") return "high";
  if (value === "medium") return "medium";
  return "low";
}

function formatProbability(value) {
  return String((Number(value || 0) * 100).toFixed(1)) + "%";
}

function MaintenanceRisk() {
  const [filter, setFilter] = useState("All");
  const [search, setSearch] = useState("");
  const [records, setRecords] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [insights, setInsights] = useState([]);
  const [vehicles, setVehicles] = useState([]);

  const [predictions, setPredictions] = useState([]);
  const [modelInfo, setModelInfo] = useState(null);
  const [predictionError, setPredictionError] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadMaintenanceData() {
    try {
      setLoading(true);
      setError("");
      setPredictionError("");

      const [
        maintenanceResponse,
        analyticsResponse,
        insightsResponse,
        vehiclesResponse,
        predictionResponse,
      ] = await Promise.all([
        fetch(`${API}/maintenance`),
        fetch(`${API}/analytics/maintenance`),
        fetch(`${API}/analytics/insights`),
        fetch(`${API}/vehicles`),
        fetch(`${API}/maintenance/predictions`).catch(() => null),
      ]);

      if (
        !maintenanceResponse.ok ||
        !analyticsResponse.ok ||
        !insightsResponse.ok ||
        !vehiclesResponse.ok
      ) {
        throw new Error("Unable to load maintenance information.");
      }

      const [
        maintenanceData,
        analyticsData,
        insightsData,
        vehicleData,
      ] = await Promise.all([
        maintenanceResponse.json(),
        analyticsResponse.json(),
        insightsResponse.json(),
        vehiclesResponse.json(),
      ]);

      setRecords(getArray(maintenanceData));
      setAnalytics(analyticsData);

      setInsights(
        Array.isArray(insightsData.insights)
          ? insightsData.insights
          : []
      );

      setVehicles(getArray(vehicleData));

      // Predictive ML API is handled independently.
      if (predictionResponse?.ok) {
        const predictionData = await predictionResponse.json();

        setPredictions(
          Array.isArray(predictionData.predictions)
            ? predictionData.predictions
            : []
        );

        setModelInfo(predictionData.model || null);
      } else {
        setPredictions([]);
        setModelInfo(null);
        setPredictionError(
          "Predictive maintenance service is currently unavailable."
        );
      }
    } catch (err) {
      setError(
        err.message || "Unable to connect to the FastFleet backend."
      );
    } finally {
      setLoading(false);
    }
  }

  useFleetRefresh(loadMaintenanceData);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadMaintenanceData();
  }, []);

  const vehicleMap = useMemo(() => {
    const result = {};

    vehicles.forEach((vehicle) => {
      result[vehicle.id] = vehicle.vehicle_number;
    });

    return result;
  }, [vehicles]);

  const enrichedRecords = useMemo(() => {
    return records.map((item) => ({
      ...item,
      vehicle:
        vehicleMap[item.vehicle_id] ||
        `Vehicle ID ${item.vehicle_id}`,
      service:
        item.maintenance_type ||
        item.description ||
        "Maintenance",
    }));
  }, [records, vehicleMap]);

  const filtered = useMemo(() => {
    return enrichedRecords.filter((item) => {
      const matchesFilter =
        filter === "All" ||
        String(item.status || "").toLowerCase() ===
          filter.toLowerCase();

      const searchText = [
        item.vehicle,
        item.service,
        item.description,
        item.status,
      ]
        .join(" ")
        .toLowerCase();

      const matchesSearch = searchText.includes(
        search.toLowerCase()
      );

      return matchesFilter && matchesSearch;
    });
  }, [enrichedRecords, filter, search]);

  const totalRecords = Number(analytics?.total_records || 0);
  const completed = Number(analytics?.completed_records || 0);
  const pending = Number(analytics?.pending_records || 0);
  const scheduled = Number(analytics?.scheduled_records || 0);
  const inProgress = Number(analytics?.in_progress_records || 0);
  const totalCost = Number(analytics?.total_maintenance_cost || 0);
  const averageCost = Number(
    analytics?.average_maintenance_cost || 0
  );

  const statusData = [
    { name: "Completed", count: completed },
    { name: "Pending", count: pending },
    { name: "Scheduled", count: scheduled },
    { name: "In Progress", count: inProgress },
  ];

  const completedRecords = enrichedRecords.filter(
    (item) =>
      String(item.status || "").toLowerCase() === "completed"
  );

  const maintenanceCosts = Array.isArray(
    analytics?.vehicle_maintenance_costs
  )
    ? analytics.vehicle_maintenance_costs
    : [];

  const highRiskCount = predictions.filter(
    (item) => item.risk_category === "High"
  ).length;

  const mediumRiskCount = predictions.filter(
    (item) => item.risk_category === "Medium"
  ).length;

  const lowRiskCount = predictions.filter(
    (item) => item.risk_category === "Low"
  ).length;

  return (
    <main className="mr-page">
      <header className="mr-header">
        <div>
          <div className="mr-eyebrow">
            06 / FLEET RELIABILITY
          </div>

          <p>
            Monitor maintenance records, service status and fleet
            reliability insights.
          </p>
        </div>

        <button
          type="button"
          className="mr-refresh"
          onClick={loadMaintenanceData}
          disabled={loading}
        >
          <RefreshCw size={15} />
          {loading ? "Refreshing..." : "Refresh data"}
        </button>
      </header>

      {error && (
        <div className="mr-alert-note">
          <CircleAlert size={17} />
          <span>{error}</span>
        </div>
      )}

      {/* EXISTING MAINTENANCE METRICS */}

      <section className="mr-metrics">
        <MetricCard
          icon={Wrench}
          label="TOTAL MAINTENANCE"
          value={loading ? "..." : totalRecords}
          note="Registered maintenance records"
          tone="sage"
        />

        <MetricCard
          icon={CalendarClock}
          label="PENDING SERVICES"
          value={loading ? "..." : pending}
          note="Require attention"
          tone="tan"
        />

        <MetricCard
          icon={AlertTriangle}
          label="SCHEDULED SERVICES"
          value={loading ? "..." : scheduled}
          note="Scheduled maintenance records"
          tone="red"
        />

        <MetricCard
          icon={ShieldCheck}
          label="MAINTENANCE COST"
          value={loading ? "..." : formatCurrency(totalCost)}
          note={`Average ${formatCurrency(averageCost)} per record`}
          tone="burgundy"
        />
      </section>

      {/* NEW: PREDICTIVE MAINTENANCE INTELLIGENCE */}

      <section className="mr-panel mr-ml-panel">
        <div className="mr-panel-heading">
          <div>
            <div className="mr-section-label">
              MACHINE LEARNING / RANDOM FOREST
            </div>

            <h2>Predictive maintenance intelligence</h2>

            <p className="mr-ml-description">
              Experimental vehicle risk assessments generated using
              battery and maintenance information.
            </p>
          </div>

          <span className="mr-ml-model-tag">
            <BrainCircuit size={15} />
            ML MODEL
          </span>
        </div>

        <div className="mr-ml-disclaimer">
          <CircleAlert size={17} />
          <span>
            Experimental prototype trained on synthetic demonstration
            data. These scores are not validated real-world breakdown
            predictions.
          </span>
        </div>

        {predictionError && (
          <div className="mr-alert-note">
            <CircleAlert size={17} />
            <span>{predictionError}</span>
          </div>
        )}

        {loading && predictions.length === 0 ? (
          <div className="mr-empty">
            Loading predictive maintenance assessments...
          </div>
        ) : predictions.length > 0 ? (
          <>
            <div className="mr-ml-summary">
              <div className="mr-ml-summary-item">
                <span className="mr-ml-summary-label">
                  HIGH RISK
                </span>
                <strong className="mr-ml-high">
                  {highRiskCount}
                </strong>
              </div>

              <div className="mr-ml-summary-item">
                <span className="mr-ml-summary-label">
                  MEDIUM RISK
                </span>
                <strong className="mr-ml-medium">
                  {mediumRiskCount}
                </strong>
              </div>

              <div className="mr-ml-summary-item">
                <span className="mr-ml-summary-label">
                  LOW RISK
                </span>
                <strong className="mr-ml-low">
                  {lowRiskCount}
                </strong>
              </div>
            </div>

            <div className="mr-ml-vehicle-grid">
              {predictions.map((item) => {
                const riskClass = getRiskClass(
                  item.risk_category
                );

                return (
                  <article
                    className="mr-ml-vehicle-card"
                    key={item.vehicle_id}
                  >
                    <div className="mr-ml-card-top">
                      <div>
                        <span className="mr-ml-vehicle-number">
                          {item.vehicle_number}
                        </span>

                        <h3>{item.vehicle_model}</h3>
                      </div>

                      <span
                        className={`mr-ml-risk-badge ${riskClass}`}
                      >
                        {item.risk_category} Risk
                      </span>
                    </div>

                    <div className="mr-ml-score-row">
                      <div>
                        <span className="mr-ml-score-label">
                          PREDICTED RISK SCORE
                        </span>

                        <div className="mr-ml-score">
                          {item.risk_score}
                          <span>/100</span>
                        </div>
                      </div>

                      <div
                        className={`mr-ml-gauge ${riskClass}`}
                      >
                        <Gauge size={25} />
                      </div>
                    </div>

                    <div className="mr-ml-progress-track">
                      <div
                        className={`mr-ml-progress-fill ${riskClass}`}
                        style={{
                          width: `${Math.min(
                            100,
                            Math.max(0, Number(item.risk_score) || 0)
                          )}%`,
                        }}
                      />
                    </div>

                    <section className="mr-xai-section">
                      <div className="mr-xai-heading">
                        <strong>Model feature contributions</strong>
                        <span>
                          Baseline {formatProbability(item.baseline_probability)}
                          <span aria-hidden="true"> → </span>
                          Prediction {formatProbability(item.predicted_probability)}
                        </span>
                      </div>
                      <p className="mr-xai-note">
                        Exact Shapley contributions use a deterministic sample
                        of the synthetic training distribution. Signed values
                        explain how inputs move this model's estimate; they do
                        not establish causes.
                      </p>
                      {!item.telemetry_available && (
                        <p className="mr-xai-note">
                          Battery inputs use the backend's demonstration
                          defaults because telemetry is unavailable.
                        </p>
                      )}
                      <div className="mr-xai-list">
                        {(item.feature_contributions || []).map((feature) => {
                          const value = Number(feature.contribution) || 0;
                          const contributionClass = value > 0
                            ? "positive"
                            : value < 0 ? "negative" : "neutral";
                          return (
                            <div
                              className={"mr-xai-row " + contributionClass}
                              key={feature.feature}
                            >
                              <div className="mr-xai-row-top">
                                <span>{feature.label}</span>
                                <strong>
                                  {value > 0 ? "+" : ""}
                                  {(value * 100).toFixed(2)} pp
                                </strong>
                              </div>
                              <small>
                                Input: {feature.display_value || feature.value}
                              </small>
                              <p>{feature.explanation}</p>
                            </div>
                          );
                        })}
                      </div>
                    </section>

                    <div className="mr-ml-factor-heading">
                      <AlertTriangle size={15} />
                      Rule-based input checks
                    </div>

                    <ul className="mr-ml-list">
                      {(item.factors || []).map((factor, index) => (
                        <li key={index}>{factor}</li>
                      ))}
                    </ul>

                    <div className="mr-ml-recommendation-heading">
                      <ShieldCheck size={15} />
                      Recommended actions
                    </div>

                    <ul className="mr-ml-list recommendations">
                      {(item.recommendations || []).map(
                        (recommendation, index) => (
                          <li key={index}>{recommendation}</li>
                        )
                      )}
                    </ul>
                    {(item.model_recommendations || []).length > 0 && (
                      <>
                        <div className="mr-xai-followup-label">
                          Model-informed follow-ups
                        </div>
                        <ul className="mr-ml-list recommendations">
                          {item.model_recommendations.map((recommendation, index) => (
                            <li key={index}>{recommendation}</li>
                          ))}
                        </ul>
                      </>
                    )}

                    <p className="mr-ml-limitation">
                      Model contributions describe changes in this model's
                      estimate relative to its synthetic reference data. They
                      are explanatory associations, not causal effects or
                      proof of a mechanical fault.
                    </p>
                    <div className="mr-ml-card-footer">
                      <span>
                        <Activity size={13} />
                        {item.telemetry_available
                          ? "Battery telemetry available"
                          : "Battery telemetry unavailable"}
                      </span>

                      <span>{item.vehicle_status}</span>
                    </div>
                  </article>
                );
              })}
            </div>

            {/* MODEL PERFORMANCE */}

            {modelInfo && (
              <div className="mr-ml-model-details">
                <div className="mr-ml-model-heading">
                  <div>
                    <div className="mr-section-label">
                      MODEL EVALUATION
                    </div>
                    <h3>{modelInfo.model_name}</h3>
                  </div>

                  <span className="mr-ml-model-tag">
                    <TrendingUp size={14} />
                    TEST METRICS
                  </span>
                </div>

                <div className="mr-ml-metrics-grid">
                  <div className="mr-ml-metric">
                    <span>Test accuracy</span>
                    <strong>
                      {(
                        Number(modelInfo.metrics?.accuracy || 0) *
                        100
                      ).toFixed(1)}
                      %
                    </strong>
                  </div>

                  <div className="mr-ml-metric">
                    <span>ROC-AUC</span>
                    <strong>
                      {Number(
                        modelInfo.metrics?.roc_auc || 0
                      ).toFixed(4)}
                    </strong>
                  </div>

                  <div className="mr-ml-metric">
                    <span>Training samples</span>
                    <strong>
                      {modelInfo.metrics?.training_samples ?? "—"}
                    </strong>
                  </div>

                  <div className="mr-ml-metric">
                    <span>Testing samples</span>
                    <strong>
                      {modelInfo.metrics?.testing_samples ?? "—"}
                    </strong>
                  </div>
                </div>

                <div className="mr-ml-feature-section">
                  <h4>Important prediction features</h4>

                  {(modelInfo.feature_importance || [])
                    .slice(0, 5)
                    .map((feature) => (
                      <div
                        className="mr-ml-feature-row"
                        key={feature.feature}
                      >
                        <span>
                          {feature.feature.replaceAll("_", " ")}
                        </span>

                        <div className="mr-ml-feature-track">
                          <div
                            className="mr-ml-feature-fill"
                            style={{
                              width: `${Math.min(
                                100,
                                feature.importance * 100
                              )}%`,
                            }}
                          />
                        </div>

                        <strong>
                          {(feature.importance * 100).toFixed(1)}%
                        </strong>
                      </div>
                    ))}
                </div>

                <p className="mr-ml-limitation">
                  {modelInfo.limitation}
                </p>
              </div>
            )}
          </>
        ) : (
          !predictionError && (
            <div className="mr-empty">
              No vehicle predictions are currently available.
            </div>
          )
        )}
      </section>

      <OperationalActionDesk />

      {/* EXISTING MAINTENANCE OVERVIEW */}

      <section className="mr-main-grid">
        <div className="mr-panel mr-chart-panel">
          <div className="mr-panel-heading">
            <div>
              <div className="mr-section-label">
                SERVICE ACTIVITY
              </div>
              <h2>Maintenance overview</h2>
            </div>

            <span className="mr-period">
              CURRENT RECORDS
            </span>
          </div>

          <div className="mr-chart-legend">
            <span>
              <i className="mr-dot completed" />
              Completed
            </span>
            <span>
              <i className="mr-dot pending" />
              Pending
            </span>
          </div>

          <div className="mr-chart">
            {loading ? (
              <div className="mr-empty">
                Loading maintenance analytics...
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={statusData}
                  margin={{
                    top: 10,
                    right: 12,
                    left: -18,
                    bottom: 0,
                  }}
                >
                  <CartesianGrid
                    stroke="#e8e0d4"
                    strokeDasharray="3 4"
                    vertical={false}
                  />

                  <XAxis
                    dataKey="name"
                    tick={{
                      fill: "#81776d",
                      fontSize: 10,
                    }}
                    axisLine={false}
                    tickLine={false}
                  />

                  <YAxis
                    allowDecimals={false}
                    tick={{
                      fill: "#81776d",
                      fontSize: 11,
                    }}
                    axisLine={false}
                    tickLine={false}
                  />

                  <Tooltip
                    contentStyle={{
                      background: "#fbf8f1",
                      border: "1px solid #d8cfc0",
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />

                  <Bar
                    dataKey="count"
                    name="Maintenance records"
                    fill="#66847e"
                    radius={[5, 5, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>

          <div className="mr-chart-foot">
            Maintenance records grouped by current backend status
          </div>
        </div>

        <div className="mr-panel mr-alert-panel">
          <div className="mr-panel-heading">
            <div>
              <div className="mr-section-label">
                FLEET INSIGHTS
              </div>
              <h2>Operational observations</h2>
            </div>

            <span className="mr-alert-count">
              {insights.length}
            </span>
          </div>

          {insights.map((item, index) => {
            const severity = String(
              item.severity || "Low"
            ).toLowerCase();

            return (
              <div className="mr-alert-item" key={index}>
                <div
                  className={`mr-alert-symbol ${
                    severity === "high" ||
                    severity === "critical"
                      ? "high"
                      : severity === "medium"
                      ? "medium"
                      : "low"
                  }`}
                >
                  {severity === "high" ||
                  severity === "critical" ? (
                    <CircleAlert size={17} />
                  ) : (
                    <Activity size={17} />
                  )}
                </div>

                <div className="mr-alert-copy">
                  <strong>{item.category}</strong>
                  <span>{item.message}</span>
                </div>

                <span
                  className={`mr-risk ${
                    severity === "high" ||
                    severity === "critical"
                      ? "high-text"
                      : severity === "medium"
                      ? "medium-text"
                      : "low-text"
                  }`}
                >
                  {item.severity || "Low"}
                </span>
              </div>
            );
          })}

          {!loading && insights.length === 0 && (
            <div className="mr-empty">
              No operational insights available.
            </div>
          )}

          <div className="mr-alert-note">
            <ShieldCheck size={16} />
            <span>
              Operational observations are rule-based. ML risk
              assessments are displayed separately above.
            </span>
          </div>
        </div>
      </section>

      {/* EXISTING MAINTENANCE SCHEDULE */}

      <section className="mr-panel mr-schedule-panel">
        <div className="mr-panel-heading mr-schedule-heading">
          <div>
            <div className="mr-section-label">
              WORKSHOP RECORDS
            </div>
            <h2>Maintenance schedule</h2>
            <p>
              Search and filter registered maintenance tasks.
            </p>
          </div>

          <div className="mr-search">
            <Search size={15} />

            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search vehicle or service..."
            />
          </div>
        </div>

        <div className="mr-filters">
          {[
            "All",
            "Pending",
            "Scheduled",
            "In Progress",
            "Completed",
          ].map((item) => (
            <button
              key={item}
              className={filter === item ? "active" : ""}
              onClick={() => setFilter(item)}
            >
              {item}
            </button>
          ))}
        </div>

        <div className="mr-table-wrap">
          <table className="mr-table">
            <thead>
              <tr>
                <th>VEHICLE</th>
                <th>SERVICE TASK</th>
                <th>DESCRIPTION</th>
                <th>COST</th>
                <th>STATUS</th>
              </tr>
            </thead>

            <tbody>
              {filtered.map((item) => (
                <tr key={item.id}>
                  <td>
                    <strong>{item.vehicle}</strong>
                    <span className="mr-sub-cell">
                      Record #{item.id}
                    </span>
                  </td>

                  <td>{item.maintenance_type || "—"}</td>

                  <td>{item.description || "—"}</td>

                  <td>{formatCurrency(item.cost)}</td>

                  <td>
                    <span
                      className={`mr-status ${
                        String(item.status || "").toLowerCase()
                      }`}
                    >
                      {item.status || "Unknown"}
                    </span>
                  </td>
                </tr>
              ))}

              {!loading && filtered.length === 0 && (
                <tr>
                  <td colSpan="5" className="mr-empty">
                    No maintenance records match your search.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="mr-table-foot">
          Showing {filtered.length} of {records.length} backend records
        </div>
      </section>

      {/* EXISTING MAINTENANCE HISTORY */}

      <section className="mr-panel mr-history-panel">
        <div className="mr-panel-heading">
          <div>
            <div className="mr-section-label">
              COMPLETED RECORDS
            </div>
            <h2>Maintenance history</h2>
          </div>

          <span className="mr-history-caption">
            <Clock3 size={14} />
            COMPLETED TASKS
          </span>
        </div>

        <div className="mr-history-list">
          {completedRecords.map((item) => (
            <div className="mr-history-row" key={item.id}>
              <div className="mr-history-check">
                <CheckCircle2 size={17} />
              </div>

              <div className="mr-history-main">
                <strong>
                  {item.maintenance_type || item.description}
                </strong>
                <span>
                  {item.vehicle} · Record #{item.id}
                </span>
              </div>

              <span className="mr-history-date">
                {formatCurrency(item.cost)}
              </span>

              <span className="mr-history-done">
                Completed
              </span>
            </div>
          ))}

          {!loading && completedRecords.length === 0 && (
            <div className="mr-empty">
              No completed maintenance records available.
            </div>
          )}
        </div>
      </section>

      {/* EXISTING MAINTENANCE COST ANALYSIS */}

      <section className="mr-panel">
        <div className="mr-panel-heading">
          <div>
            <div className="mr-section-label">
              COST ANALYSIS
            </div>
            <h2>Maintenance expenditure by vehicle</h2>
          </div>
        </div>

        <div className="mr-history-list">
          {maintenanceCosts.map((item) => (
            <div
              className="mr-history-row"
              key={item.vehicle_number}
            >
              <div className="mr-history-check">
                <IndianRupee size={17} />
              </div>

              <div className="mr-history-main">
                <strong>{item.vehicle_number}</strong>
                <span>Recorded maintenance expenditure</span>
              </div>

              <strong>
                {formatCurrency(item.maintenance_cost)}
              </strong>
            </div>
          ))}
        </div>
      </section>

      <footer className="mr-footer">
        <span>FASTFLEET / MAINTENANCE INTELLIGENCE</span>
        <span>
          Database records · Rule-based insights · Experimental ML predictions
        </span>
      </footer>
    </main>
  );
}

export default MaintenanceRisk;
