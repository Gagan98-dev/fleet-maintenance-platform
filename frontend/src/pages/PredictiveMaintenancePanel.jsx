
import React, { useEffect, useState } from "react";

export default function PredictiveMaintenancePanel() {
  const [predictions, setPredictions] = useState([]);
  const [skipped, setSkipped] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchPredictions = async () => {
    try {
      setLoading(true);
      setError("");

      const response = await fetch("/api/ai/maintenance/predict-all");

      if (!response.ok) {
        throw new Error(`API request failed: ${response.status}`);
      }

      const data = await response.json();

      setPredictions(data.predictions || []);
      setSkipped(data.skipped || []);
    } catch (err) {
      setError(err.message || "Unable to load AI predictions.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPredictions();
  }, []);

  const riskColor = (risk) => {
    if (risk === "High") return "#dc2626";
    if (risk === "Medium") return "#d97706";
    return "#16a34a";
  };

  return (
    <section className="predictive-maintenance-panel">
      <div className="predictive-panel-header">
        <div>
          <h2>AI Predictive Maintenance</h2>
          <p>
            Machine learning based vehicle maintenance risk analysis
          </p>
        </div>

        <button
          type="button"
          onClick={fetchPredictions}
          disabled={loading}
        >
          {loading ? "Loading..." : "Refresh Predictions"}
        </button>
      </div>

      {loading && <p>Loading vehicle predictions...</p>}

      {error && (
        <p className="predictive-error">
          {error}
        </p>
      )}

      {!loading && !error && (
        <>
          <div className="predictive-summary">
            <div>
              <strong>{predictions.length}</strong>
              <span>Vehicles Predicted</span>
            </div>

            <div>
              <strong>
                {predictions.filter((p) => p.risk_level === "Low").length}
              </strong>
              <span>Low Risk</span>
            </div>

            <div>
              <strong>
                {predictions.filter((p) => p.risk_level === "Medium").length}
              </strong>
              <span>Medium Risk</span>
            </div>

            <div>
              <strong>
                {predictions.filter((p) => p.risk_level === "High").length}
              </strong>
              <span>High Risk</span>
            </div>
          </div>

          {predictions.length === 0 && (
            <p>No vehicle predictions available. Generate battery telemetry first.</p>
          )}

          <div className="predictive-vehicle-grid">
            {predictions.map((vehicle) => (
              <article
                className="predictive-vehicle-card"
                key={vehicle.vehicle_id}
              >
                <div className="predictive-card-top">
                  <div>
                    <h3>{vehicle.vehicle_number}</h3>
                    <small>Vehicle ID: {vehicle.vehicle_id}</small>
                  </div>

                  <span
                    className="predictive-risk-badge"
                    style={{
                      backgroundColor: riskColor(vehicle.risk_level),
                    }}
                  >
                    {vehicle.risk_level} Risk
                  </span>
                </div>

                <h4>Risk probabilities</h4>

                {["Low", "Medium", "High"].map((level) => {
                  const probability =
                    (vehicle.class_probabilities?.[level] || 0) * 100;

                  return (
                    <div className="predictive-probability" key={level}>
                      <div>
                        <span>{level}</span>
                        <span>{probability.toFixed(2)}%</span>
                      </div>

                      <div className="predictive-progress">
                        <div
                          style={{
                            width: `${probability}%`,
                            backgroundColor: riskColor(level),
                          }}
                        />
                      </div>
                    </div>
                  );
                })}

                <h4>Recommendations</h4>

                <ul>
                  {(vehicle.recommendations || []).map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>

                <small className="predictive-source">
                  Demonstration prediction using synthetic training data
                </small>
              </article>
            ))}
          </div>

          {skipped.length > 0 && (
            <div className="predictive-skipped">
              <h3>Vehicles without telemetry</h3>
              {skipped.map((item) => (
                <p key={item.vehicle_id}>
                  {item.vehicle_number}: {item.reason}
                </p>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
