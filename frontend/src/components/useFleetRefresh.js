import { useEffect, useRef } from "react";

export function useFleetRefresh(refresh) {
  const refreshRef = useRef(refresh);

  useEffect(() => {
    refreshRef.current = refresh;
  }, [refresh]);

  useEffect(() => {
    const handleRefresh = () => {
      if (typeof refreshRef.current === "function") {
        void refreshRef.current();
      }
    };
    window.addEventListener("fastfleet:refresh", handleRefresh);
    return () => window.removeEventListener("fastfleet:refresh", handleRefresh);
  }, []);
}

export function useSimulationMonitor(enabled = true) {
  useEffect(() => {
    if (!enabled) return undefined;
    let previousRunAt = null;
    let active = true;

    const check = async () => {
      try {
        const response = await fetch("/api/simulation/status");
        if (!response.ok) return;
        const status = await response.json();
        if (!active) return;
        if (
          previousRunAt !== null &&
          status.last_run_at &&
          status.last_run_at !== previousRunAt
        ) {
          window.dispatchEvent(new Event("fastfleet:refresh"));
        }
        previousRunAt = status.last_run_at || null;
      } catch {
        // A temporary API interruption should not stop the polling loop.
      }
    };

    void check();
    const timer = window.setInterval(check, 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [enabled]);
}
