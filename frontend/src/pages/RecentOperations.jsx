
import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Truck,
  BatteryCharging,
  Wrench,
  CheckCircle2,
  Clock3,
  AlertTriangle,
  MapPin,
  Search,
  CalendarDays,
  ArrowUpRight,
  RefreshCw,
} from 'lucide-react';

import './RecentOperations.css';
import { useFleetRefresh } from "../components/useFleetRefresh";

const API = '/api';

const getRecords = (data) => {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.value)) return data.value;
  if (Array.isArray(data?.items)) return data.items;
  if (Array.isArray(data?.readings)) return data.readings;
  if (Array.isArray(data?.operations)) return data.operations;
  return [];
};

const formatDate = (value) => {
  if (!value) return 'Date not recorded';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return 'Date not recorded';

  return date.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
};

const formatTime = (value) => {
  if (!value) return 'Time not recorded';

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return 'Time not recorded';

  return date.toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
  });
};

const getOperationIcon = (type) => {
  switch (type) {
    case 'Charging':
      return BatteryCharging;
    case 'Maintenance':
      return Wrench;
    case 'Vehicle':
      return Truck;
    case 'Alert':
      return AlertTriangle;
    default:
      return Activity;
  }
};

const getStatus = (status, type) => {
  const normalized = String(status || '').toLowerCase();

  if (normalized === 'completed') return 'Completed';

  if (type === 'Charging' && normalized === 'charging') {
    return 'In Progress';
  }

  if (
    normalized === 'pending' ||
    normalized === 'scheduled' ||
    normalized === 'overdue'
  ) {
    return 'Attention Required';
  }

  if (normalized === 'in_progress' || normalized === 'in progress') {
    return 'In Progress';
  }

  return status || 'Not Specified';
};

function RecentOperations() {
  const [sessions, setSessions] = useState([]);
  const [maintenance, setMaintenance] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [operationHistory, setOperationHistory] = useState([]);
  const [activeFilter, setActiveFilter] = useState('All');
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOperations = async () => {
    setLoading(true);
    setError('');

    try {
      const [sessionsResponse, maintenanceResponse, vehiclesResponse, operationsResponse] =
        await Promise.all([
          fetch(`${API}/charging/sessions?limit=50`),
          fetch(`${API}/maintenance`),
          fetch(`${API}/vehicles`),
          fetch(`${API}/operations?limit=100`),
        ]);

      if (
        !sessionsResponse.ok ||
        !maintenanceResponse.ok ||
        !vehiclesResponse.ok ||
        !operationsResponse.ok
      ) {
        throw new Error('Unable to retrieve all operational records.');
      }

      const [sessionsData, maintenanceData, vehiclesData, operationsData] =
        await Promise.all([
          sessionsResponse.json(),
          maintenanceResponse.json(),
          vehiclesResponse.json(),
          operationsResponse.json(),
        ]);

      setSessions(getRecords(sessionsData));
      setMaintenance(getRecords(maintenanceData));
      setVehicles(getRecords(vehiclesData));
      setOperationHistory(getRecords(operationsData));
    } catch (err) {
      setError(err.message || 'Could not connect to the FastFleet backend.');
    } finally {
      setLoading(false);
    }
  };

  useFleetRefresh(loadOperations);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- Initial asynchronous API synchronization populates this page.
    loadOperations();
  }, []);

  const operations = useMemo(() => {
    const vehicleMap = new Map(
      vehicles.map((vehicle) => [
        vehicle.id,
        vehicle.vehicle_number || `Vehicle ${vehicle.id}`,
      ])
    );

    const chargingOperations = sessions.map((session) => ({
      id: `charging-${session.id}`,
      type: 'Charging',
      vehicle:
        session.vehicle_number ||
        vehicleMap.get(session.vehicle_id) ||
        'Vehicle not identified',
      name: session.vehicle_model || 'Electric Vehicle',
      description:
        `${Number(session.energy_kwh || 0).toFixed(2)} kWh recorded at ` +
        `${session.charging_rate || 0} kW charging rate.`,
      location: session.station_location || 'Location not recorded',
      timestamp: session.started_at || null,
      time: formatTime(session.started_at),
      date: formatDate(session.started_at),
      status: getStatus(session.status, 'Charging'),
      source: session.source || 'Database record',
      cost: Number(session.cost || 0),
    }));

    const maintenanceOperations = maintenance.map((record) => ({
      id: `maintenance-${record.id}`,
      type: 'Maintenance',
      vehicle:
        vehicleMap.get(record.vehicle_id) ||
        `Vehicle ID ${record.vehicle_id}`,
      name: record.maintenance_type || 'Maintenance task',
      description:
        record.description || 'Maintenance record retrieved from database.',
      location: 'Location not recorded',
      timestamp: null,
      time: 'Time not recorded',
      date: 'Date not recorded',
      status: getStatus(record.status, 'Maintenance'),
      source: 'Database record',
      cost: Number(record.cost || 0),
    }));

    const recordedActions = operationHistory.map((operation) => {
      const actionType = String(operation.action_type || "fleet.action");
      const type = actionType.startsWith("maintenance.")
        ? "Maintenance"
        : actionType.startsWith("vehicle.")
          ? "Vehicle"
          : actionType.startsWith("alert.")
            ? "Alert"
            : "Fleet action";
      const complete = actionType.endsWith(".completed") || actionType.endsWith(".acknowledged");
      return {
        id: `action-${operation.id}`,
        type,
        vehicle: vehicleMap.get(operation.vehicle_id) || (operation.vehicle_id ? `Vehicle ID ${operation.vehicle_id}` : "Fleet"),
        name: actionType.replaceAll(".", " "),
        description: operation.summary || "Action recorded by the FastFleet backend.",
        location: "Location not recorded",
        timestamp: operation.created_at || null,
        time: formatTime(operation.created_at),
        date: formatDate(operation.created_at),
        status: complete ? "Completed" : actionType.endsWith(".scheduled") ? "Attention Required" : "Recorded",
        source: "Backend operation history",
        cost: 0,
      };
    });

    return [...chargingOperations, ...maintenanceOperations, ...recordedActions].sort(
      (a, b) => {
        const dateA = a.timestamp ? new Date(a.timestamp).getTime() : 0;
        const dateB = b.timestamp ? new Date(b.timestamp).getTime() : 0;
        return dateB - dateA;
      }
    );
  }, [sessions, maintenance, vehicles, operationHistory]);

  const completedCount = operations.filter(
    (item) => item.status === 'Completed'
  ).length;

  const progressCount = operations.filter(
    (item) => item.status === 'In Progress'
  ).length;

  const attentionCount = operations.filter(
    (item) => item.status === 'Attention Required'
  ).length;

  const filters = ['All', 'Charging', 'Maintenance', 'Vehicle', 'Alert', 'Fleet action'];

  const filteredOperations = useMemo(() => {
    const searchText = searchTerm.toLowerCase().trim();

    return operations.filter((operation) => {
      const matchesFilter =
        activeFilter === 'All' || operation.type === activeFilter;

      const matchesSearch = [
        operation.vehicle,
        operation.name,
        operation.description,
        operation.location,
        operation.status,
      ].some((value) => String(value).toLowerCase().includes(searchText));

      return matchesFilter && matchesSearch;
    });
  }, [operations, activeFilter, searchTerm]);

  const summaryCards = [
    {
      label: 'Total Activities',
      value: operations.length,
      detail: 'Database records',
      icon: Activity,
      className: 'ro-card-burgundy',
    },
    {
      label: 'Completed',
      value: completedCount,
      detail: 'Successfully completed',
      icon: CheckCircle2,
      className: 'ro-card-sage',
    },
    {
      label: 'In Progress',
      value: progressCount,
      detail: 'Currently ongoing',
      icon: Clock3,
      className: 'ro-card-tan',
    },
    {
      label: 'Attention Required',
      value: attentionCount,
      detail: 'Pending or scheduled',
      icon: AlertTriangle,
      className: 'ro-card-red',
    },
  ];

  return (
    <main className="recent-operations-page">
      <header className="ro-heading">
        <div>
          <div className="ro-eyebrow">08 / FLEET ACTIVITY</div>

          <p>
            Monitor charging sessions and maintenance activities
            using records retrieved from the FastFleet backend.
          </p>
        </div>

        <div className="ro-demo-label">
          <span className="ro-live-dot"></span>
          DATABASE RECORDS
        </div>
      </header>

      <section className="ro-summary-grid">
        {summaryCards.map((card) => {
          const Icon = card.icon;

          return (
            <article
              className={`ro-summary-card ${card.className}`}
              key={card.label}
            >
              <div className="ro-summary-top">
                <span>{card.label}</span>
                <Icon size={19} strokeWidth={1.8} />
              </div>

              <div className="ro-summary-value">
                {String(card.value).padStart(2, '0')}
              </div>

              <div className="ro-summary-detail">
                {card.detail}
              </div>
            </article>
          );
        })}
      </section>

      <section className="ro-content-grid">
        <div className="ro-activity-panel">
          <div className="ro-panel-heading">
            <div>
              <div className="ro-section-label">OPERATIONAL LOG</div>

              <h2>
                Activity <em>Timeline</em>
              </h2>

              <p>Activities available in the database</p>
            </div>

            <button
              className="ro-date-label"
              onClick={loadOperations}
              disabled={loading}
              type="button"
            >
              <RefreshCw size={15} />
              {loading ? 'Refreshing...' : 'Refresh records'}
            </button>
          </div>

          <div className="ro-toolbar">
            <div className="ro-filter-list">
              {filters.map((filter) => (
                <button
                  key={filter}
                  className={`ro-filter-btn ${
                    activeFilter === filter ? 'active' : ''
                  }`}
                  onClick={() => setActiveFilter(filter)}
                  type="button"
                >
                  {filter}
                </button>
              ))}
            </div>

            <div className="ro-search-box">
              <Search size={16} />

              <input
                type="text"
                placeholder="Search activity..."
                value={searchTerm}
                onChange={(event) => setSearchTerm(event.target.value)}
              />
            </div>
          </div>

          <div className="ro-activity-list">
            {loading ? (
              <div className="ro-empty-state">
                <RefreshCw size={25} />
                <h3>Loading activities</h3>
                <p>Retrieving records from the FastFleet backend.</p>
              </div>
            ) : error ? (
              <div className="ro-empty-state">
                <AlertTriangle size={25} />
                <h3>Unable to load activities</h3>
                <p>{error}</p>
                <button type="button" onClick={loadOperations}>
                  Try again
                </button>
              </div>
            ) : filteredOperations.length > 0 ? (
              filteredOperations.map((operation) => {
                const Icon = getOperationIcon(operation.type);

                return (
                  <article className="ro-activity-item" key={operation.id}>
                    <div
                      className={`ro-activity-icon ro-icon-${operation.type.toLowerCase()}`}
                    >
                      <Icon size={19} strokeWidth={1.8} />
                    </div>

                    <div className="ro-activity-main">
                      <div className="ro-activity-top">
                        <div>
                          <span className="ro-activity-type">
                            {operation.type}
                          </span>

                          <h3>{operation.vehicle}</h3>
                        </div>

                        <span
                          className={`ro-status ro-status-${operation.status
                            .toLowerCase()
                            .replaceAll(' ', '-')}`}
                        >
                          {operation.status}
                        </span>
                      </div>

                      <p className="ro-activity-description">
                        {operation.description}
                      </p>

                      <div className="ro-activity-meta">
                        <span>
                          <Truck size={13} />
                          {operation.name}
                        </span>

                        <span>
                          <MapPin size={13} />
                          {operation.location}
                        </span>

                        <span>
                          <Clock3 size={13} />
                          {operation.time}
                        </span>
                      </div>

                      <div className="ro-activity-meta">
                        <span>
                          <CalendarDays size={13} />
                          {operation.date}
                        </span>

                        <span>
                          {operation.source}
                        </span>
                      </div>
                    </div>

                    <ArrowUpRight
                      className="ro-activity-arrow"
                      size={17}
                    />
                  </article>
                );
              })
            ) : (
              <div className="ro-empty-state">
                <Search size={25} />
                <h3>No activities found</h3>
                <p>Try another search term or activity filter.</p>
              </div>
            )}
          </div>

          <div className="ro-list-footer">
            Showing {filteredOperations.length} of {operations.length}{' '}
            recorded activities
          </div>
        </div>

        <aside className="ro-side-panel">
          <div className="ro-side-card ro-overview-card">
            <div className="ro-section-label">FLEET OVERVIEW</div>

            <h2>
              Activity <em>Summary</em>
            </h2>

            <p className="ro-side-description">
              Summary of charging and maintenance records currently
              available in the database.
            </p>

            <div className="ro-overview-row">
              <div className="ro-overview-icon ro-overview-completed">
                <CheckCircle2 size={17} />
              </div>

              <div>
                <strong>Completed</strong>
                <span>Successfully finished</span>
              </div>

              <b>{completedCount}</b>
            </div>

            <div className="ro-overview-row">
              <div className="ro-overview-icon ro-overview-progress">
                <Clock3 size={17} />
              </div>

              <div>
                <strong>In Progress</strong>
                <span>Ongoing operations</span>
              </div>

              <b>{progressCount}</b>
            </div>

            <div className="ro-overview-row">
              <div className="ro-overview-icon ro-overview-attention">
                <AlertTriangle size={17} />
              </div>

              <div>
                <strong>Needs Attention</strong>
                <span>Pending or scheduled</span>
              </div>

              <b>{attentionCount}</b>
            </div>
          </div>

          <div className="ro-side-card ro-insight-card">
            <div className="ro-insight-icon">
              <Activity size={20} />
            </div>

            <div className="ro-section-label">
              OPERATIONAL INSIGHT
            </div>

            <h3>Keep operations moving.</h3>

            <p>
              Reviewing charging sessions and maintenance records
              helps monitor fleet activity and identify tasks
              requiring attention.
            </p>
          </div>

          <div className="ro-side-note">
            <span>DATA SOURCE</span>
            <p>
              Activities are retrieved from FastFleet database
              records. Charging telemetry and other demonstration
              values are simulated. Dispatch and vehicle return
              events are not currently recorded by the backend.
            </p>
          </div>
        </aside>
      </section>
    </main>
  );
}

export default RecentOperations;
