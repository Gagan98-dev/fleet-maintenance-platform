
import { useEffect, useMemo, useState } from "react";
import { Search, Plus, Minus, Crosshair } from "lucide-react";

import {
  CircleMarker,
  MapContainer,
  TileLayer,
  Tooltip as MapTooltip,
  useMap,
} from "react-leaflet";

import "leaflet/dist/leaflet.css";

// 50 illustrative vehicle locations across Bengaluru
const bengaluruLocations = [
  { area: "Whitefield", lat: 12.9698, lng: 77.75 },
  { area: "Yelahanka", lat: 13.1007, lng: 77.5963 },
  { area: "Peenya", lat: 13.0285, lng: 77.5197 },
  { area: "Jayanagar", lat: 12.925, lng: 77.583 },
  { area: "Hebbal", lat: 13.0358, lng: 77.597 },
  { area: "Koramangala", lat: 12.9352, lng: 77.6245 },
  { area: "Electronic City", lat: 12.8452, lng: 77.6602 },
  { area: "Marathahalli", lat: 12.9591, lng: 77.6974 },
  { area: "KR Puram", lat: 13.0075, lng: 77.695 },
  { area: "Indiranagar", lat: 12.9784, lng: 77.6408 },
  { area: "Rajajinagar", lat: 12.9916, lng: 77.555 },
  { area: "Malleshwaram", lat: 13.0035, lng: 77.57 },
  { area: "BTM Layout", lat: 12.9166, lng: 77.6101 },
  { area: "HSR Layout", lat: 12.9116, lng: 77.6389 },
  { area: "Banashankari", lat: 12.9255, lng: 77.5468 },
  { area: "Basavanagudi", lat: 12.9406, lng: 77.5738 },
  { area: "Vijayanagar", lat: 12.9719, lng: 77.535 },
  { area: "Bellandur", lat: 12.9304, lng: 77.6784 },
  { area: "Sarjapur Road", lat: 12.9081, lng: 77.679 },
  { area: "Bommanahalli", lat: 12.907, lng: 77.624 },
  { area: "RT Nagar", lat: 13.0196, lng: 77.5968 },
  { area: "Sahakara Nagar", lat: 13.0621, lng: 77.58 },
  { area: "Hennur", lat: 13.0358, lng: 77.644 },
  { area: "Thanisandra", lat: 13.0569, lng: 77.632 },
  { area: "Kengeri", lat: 12.9141, lng: 77.482 },
  { area: "Nagarbhavi", lat: 12.9591, lng: 77.512 },
  { area: "Mysore Road", lat: 12.953, lng: 77.53 },
  { area: "Domlur", lat: 12.9609, lng: 77.6387 },
  { area: "MG Road", lat: 12.9756, lng: 77.6068 },
  { area: "Frazer Town", lat: 12.998, lng: 77.614 },
  { area: "Jakkur", lat: 13.0785, lng: 77.6068 },
  { area: "Hoodi", lat: 12.991, lng: 77.715 },
  { area: "Kadubeesanahalli", lat: 12.9352, lng: 77.691 },
  { area: "Varthur", lat: 12.9405, lng: 77.746 },
  { area: "Mahadevapura", lat: 12.991, lng: 77.687 },
  { area: "CV Raman Nagar", lat: 12.985, lng: 77.663 },
  { area: "Kalyan Nagar", lat: 13.022, lng: 77.64 },
  { area: "JP Nagar", lat: 12.9077, lng: 77.585 },
  { area: "Arekere", lat: 12.887, lng: 77.596 },
  { area: "Uttarahalli", lat: 12.905, lng: 77.55 },
  { area: "Padmanabhanagar", lat: 12.915, lng: 77.56 },
  { area: "Nandini Layout", lat: 13.01, lng: 77.535 },
  { area: "Yeshwanthpur", lat: 13.028, lng: 77.54 },
  { area: "Dasarahalli", lat: 13.045, lng: 77.512 },
  { area: "Hoskote Road", lat: 13.01, lng: 77.74 },
  { area: "Kadugodi", lat: 12.996, lng: 77.758 },
  { area: "Brookefield", lat: 12.969, lng: 77.715 },
  { area: "Electronic City Phase 2", lat: 12.838, lng: 77.677 },
  { area: "Bommasandra", lat: 12.816, lng: 77.69 },
  { area: "Bannerghatta Road", lat: 12.887, lng: 77.599 },
];

const demoVehicles = bengaluruLocations.map((location, i) => ({
  position: [
    location.lat + ((i % 3) - 1) * 0.0015,
    location.lng + ((i % 4) - 1.5) * 0.0015,
  ],
  soc: 45 + ((i * 7) % 51),
  soh: 85 + ((i * 3) % 14),
  temperature: 29 + ((i * 2) % 10),
  speed: (i * 13) % 65,
  odometer: (12000 + i * 137).toLocaleString("en-IN"),
  route: `R-${String(i + 1).padStart(2, "0")}`,
  depot: location.area,
}));

const vehicleFilters = [
  "ALL",
  "TWO-WHEELERS",
  "THREE-WHEELERS",
  "CARS",
  "VANS",
  "BUSES",
  "TRUCKS",
];

const statusFilters = [
  "Vehicles",
  "Demo Locations",
  "Operational",
  "Charging",
  "Idle",
  "Maintenance",
];

// Automatically fit all vehicle markers inside the map
function MapFitAll({ positions }) {
  const map = useMap();

  useEffect(() => {
    map.invalidateSize();

    if (!positions.length) return;

    if (positions.length === 1) {
      map.setView(positions[0], 13);
    } else {
      map.fitBounds(positions, {
        padding: [45, 45],
        maxZoom: 12,
      });
    }
  }, [map, positions]);

  return null;
}

function matchesVehicleType(vehicle, selectedFilter) {
  if (selectedFilter === "ALL") return true;

  const type = (vehicle.vehicle_type || "").toLowerCase();

  switch (selectedFilter) {
    case "TWO-WHEELERS":
      return (
        type.includes("two") ||
        type.includes("2-wheel") ||
        type.includes("motorcycle") ||
        type.includes("bike")
      );

    case "THREE-WHEELERS":
      return (
        type.includes("three") ||
        type.includes("3-wheel") ||
        type.includes("auto")
      );

    case "CARS":
      return type.includes("car") || type.includes("sedan");

    case "VANS":
      return type.includes("van");

    case "BUSES":
      return type.includes("bus");

    case "TRUCKS":
      return type.includes("truck") || type.includes("lorry");

    default:
      return true;
  }
}

function matchesStatus(vehicle, selectedStatus) {
  const status = (vehicle.status || "").toLowerCase();

  switch (selectedStatus) {
    case "Operational":
      return status.includes("active") || status.includes("operational");

    case "Charging":
      return status.includes("charg");

    case "Idle":
      return status.includes("idle") || status.includes("inactive");

    case "Maintenance":
      return status.includes("maint");

    case "Vehicles":
    case "Demo Locations":
    default:
      return true;
  }
}

function FleetMap({
  vehicles,
  filter,
  setFilter,
  mapSearch,
  setMapSearch,
  selected,
  setSelected,
  setPage,
}) {
  const [statusFilter, setStatusFilter] = useState("Vehicles");

  const mapVehicles = useMemo(() => {
    return (vehicles || []).map((v, i) => {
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
    const query = (mapSearch || "").toLowerCase().trim();

    return mapVehicles.filter((vehicle) => {
      const typeMatch = matchesVehicleType(vehicle, filter);
      const statusMatch = matchesStatus(vehicle, statusFilter);

      const searchMatch = [
        vehicle.vehicle_number,
        vehicle.model,
        vehicle.driver,
        vehicle.vehicle_type,
        vehicle.depot,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query);

      return typeMatch && statusMatch && searchMatch;
    });
  }, [mapVehicles, filter, statusFilter, mapSearch]);

  const markerPositions = useMemo(
    () =>
      filteredMapVehicles
        .map((vehicle) => vehicle.position)
        .filter(
          (position) =>
            Array.isArray(position) &&
            position.length === 2 &&
            position.every(Number.isFinite)
        ),
    [filteredMapVehicles]
  );

  const selectedMapVehicle =
    filteredMapVehicles.find((v) => v.id === selected?.id) ||
    filteredMapVehicles[0] ||
    null;

  const handleVehicleFilter = (item) => {
    setFilter(item);
    setStatusFilter("Vehicles");
    setSelected(null);
  };

  const handleStatusFilter = (item) => {
    setStatusFilter(item);
    setFilter("ALL");
    setSelected(null);
  };

  const getMarkerColor = (status) => {
    const value = (status || "").toLowerCase();

    if (value.includes("maint")) return "#b18b64";
    if (value.includes("charg")) return "#6d8981";
    if (value.includes("idle") || value.includes("inactive")) {
      return "#b18b64";
    }

    return "#82988c";
  };

  return (
    <section className="ff-map-page">
      <style>{`
        .ff-map-legend .legend-status {
          cursor: pointer;
          border: 1px solid transparent;
          background: transparent;
          font: inherit;
          transition: all 0.2s ease;
        }

        .ff-map-legend .legend-status:hover {
          border-color: #542638;
          color: #542638;
        }

        .ff-map-legend .legend-status.active {
          background: #542638;
          color: #fff;
          border-color: #542638;
          border-radius: 6px;
        }
      `}</style>

      <div className="ff-map-heading">
        <div>
          <small>02</small>
          <h1>Fleet Map <em>overview</em></h1>
          <p>
            Backend vehicle records with illustrative Bengaluru locations.
            No live GPS is connected.
          </p>
        </div>

        <div className="ff-demo-pill">DEMO LOCATIONS</div>
      </div>

      <div className="ff-map-toolbar">
        <div className="ff-filter-list">
          {vehicleFilters.map((item) => (
            <button
              key={item}
              type="button"
              className={filter === item ? "active" : ""}
              onClick={() => handleVehicleFilter(item)}
            >
              {item}
            </button>
          ))}
        </div>

        <span>
          {filteredMapVehicles.length} OF {mapVehicles.length} VEHICLES SHOWN
        </span>

        <label className="ff-map-search">
          <Search size={15} />
          <input
            value={mapSearch}
            onChange={(e) => setMapSearch(e.target.value)}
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
            style={{
              height: "100%",
              minHeight: "580px",
              width: "100%",
            }}
          >
            <MapFitAll positions={markerPositions} />

            <TileLayer
              attribution="&copy; OpenStreetMap contributors"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />

            {filteredMapVehicles.map((v) => (
              <CircleMarker
                key={v.id}
                center={v.position}
                radius={selectedMapVehicle?.id === v.id ? 9 : 6}
                pathOptions={{
                  color:
                    selectedMapVehicle?.id === v.id
                      ? "#542638"
                      : "#f8f4eb",
                  weight: selectedMapVehicle?.id === v.id ? 3 : 2,
                  fillColor: getMarkerColor(v.status),
                  fillOpacity: 1,
                }}
                eventHandlers={{
                  click: () => setSelected(v),
                }}
              >
                <MapTooltip>
                  {v.vehicle_number} · {v.depot}
                </MapTooltip>
              </CircleMarker>
            ))}
          </MapContainer>

          <div className="ff-map-controls">
            <button
              type="button"
              onClick={() =>
                document.querySelector(".leaflet-control-zoom-in")?.click()
              }
            >
              <Plus size={17} />
            </button>

            <button
              type="button"
              onClick={() =>
                document.querySelector(".leaflet-control-zoom-out")?.click()
              }
            >
              <Minus size={17} />
            </button>

            <button
              type="button"
              onClick={() => setSelected(filteredMapVehicles[0] || null)}
            >
              <Crosshair size={16} />
            </button>
          </div>

          <div className="ff-map-legend">
            {statusFilters.map((item) => (
              <button
                key={item}
                type="button"
                className={`legend-status ${
                  statusFilter === item ? "active" : ""
                }`}
                onClick={() => handleStatusFilter(item)}
                aria-pressed={statusFilter === item}
                title={`Show ${item.toLowerCase()}`}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        <aside className="ff-selected-panel">
          {selectedMapVehicle ? (
            <>
              <small>SELECTED BACKEND VEHICLE</small>

              <h3>{selectedMapVehicle.vehicle_number}</h3>

              <p>
                <b>{selectedMapVehicle.model}</b> ·{" "}
                {selectedMapVehicle.vehicle_type}
              </p>

              <span className="ff-critical-badge">
                <i /> {selectedMapVehicle.status}
              </span>

              <div className="ff-soc-label">
                <small>DEMO STATE OF CHARGE</small>
                <strong>
                  {selectedMapVehicle.soc}<sup>%</sup>
                </strong>
                <span>Illustrative value only</span>
              </div>

              <div className="ff-battery-bars">
                {Array.from({ length: 10 }, (_, i) => (
                  <i
                    key={i}
                    className={
                      i < Math.round(selectedMapVehicle.soc / 10)
                        ? "filled"
                        : ""
                    }
                  />
                ))}
              </div>

              <div className="ff-vehicle-details">
                <div>
                  <small>DRIVER</small>
                  <b>{selectedMapVehicle.driver}</b>
                </div>

                <div>
                  <small>ROUTE</small>
                  <b>{selectedMapVehicle.route}</b>
                </div>

                <div>
                  <small>DEMO SOH</small>
                  <b>{selectedMapVehicle.soh}%</b>
                </div>

                <div>
                  <small>DEMO PACK TEMP</small>
                  <b className="temp">
                    {selectedMapVehicle.temperature}°C
                  </b>
                </div>

                <div>
                  <small>DEMO SPEED</small>
                  <b>{selectedMapVehicle.speed} km/h</b>
                </div>

                <div>
                  <small>DEMO ODOMETER</small>
                  <b>{selectedMapVehicle.odometer}</b>
                </div>

                <div>
                  <small>DEMO DEPOT</small>
                  <b>{selectedMapVehicle.depot}</b>
                </div>

                <div>
                  <small>UPDATED</small>
                  <b>Sample data</b>
                </div>
              </div>

              <div className="ff-panel-buttons">
                <button onClick={() => setPage("dashboard")} type="button">
                  Dashboard
                </button>

                <button
                  onClick={() =>
                    alert(
                      "Dispatch actions will be connected in a later module."
                    )
                  }
                  type="button"
                >
                  Dispatch
                </button>
              </div>

              <p className="ff-map-note">
                Vehicle identity and driver are from your backend.
                Coordinates and telemetry are illustrative. Actual GPS/BMS
                integration is not connected.
              </p>
            </>
          ) : (
            <div className="ff-empty">
              {mapVehicles.length === 0
                ? "No vehicles are registered in the backend yet."
                : filteredMapVehicles.length === 0
                  ? `No ${statusFilter.toLowerCase()} vehicles match the current filters.`
                  : "Select a vehicle marker to view its details."}
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}

export default FleetMap;
