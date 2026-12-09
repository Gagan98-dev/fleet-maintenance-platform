import { useEffect, useRef, useState } from "react";
import { ArrowRight, Bot, MessageCircle, Send, Sparkles, X } from "lucide-react";

const API = "/api";
const EXAMPLES = [
  "How many vehicles are registered?",
  "Which vehicle needs maintenance first?",
  "Are any battery anomalies detected?",
  "What is the fleet's energy consumption?",
];

export default function FleetAssistant({ open, onClose, onOpenMaintenance }) {
  const [status, setStatus] = useState(null);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "I answer from current FastFleet database records and model output. I cannot schedule or change anything; manager confirmation is required for operational actions.",
      sources: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const tailRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    fetch(API + "/assistant/status")
      .then((response) => {
        if (!response.ok) throw new Error("Assistant status is unavailable.");
        return response.json();
      })
      .then((data) => {
        if (active) setStatus(data);
      })
      .catch((err) => {
        if (active) setError(err.message || "Assistant service is unavailable.");
      });
    return () => {
      active = false;
    };
  }, [open]);

  useEffect(() => {
    tailRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [messages, busy]);

  async function sendMessage(value = input) {
    const message = String(value || "").trim();
    if (!message || busy) return;
    setInput("");
    setError("");
    setMessages((current) => [...current, { role: "user", content: message }]);
    setBusy(true);

    try {
      const response = await fetch(API + "/assistant/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          session_id: sessionId || null,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Assistant could not answer from current records.");
      if (data.session_id) setSessionId(data.session_id);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: data.answer || "The backend returned no answer.",
          sources: data.sources || [],
          mode: data.response_mode,
          notice: data.notice,
        },
      ]);
    } catch (err) {
      setError(err.message || "Assistant request failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  return (
    <aside
      id="ff-assistant-drawer"
      className="ff-assistant-drawer"
      role="dialog"
      aria-modal="false"
      aria-labelledby="ff-assistant-heading"
    >
      <header>
        <h2 id="ff-assistant-heading" className="ff-assistant-title">
          <Sparkles size={18} /> Fleet assistant
        </h2>
        <button
          type="button"
          className="ff-assistant-close"
          aria-label="Close assistant"
          onClick={onClose}
        >
          <X size={17} />
        </button>
      </header>

      <div className="ff-assistant-content">
        <div className="ff-assistant-live-status">
          <span className="ff-assistant-status">
            {status?.provider || "Connecting to fleet data…"}
          </span>
          <p>
            {status?.uses_current_database_records
              ? "Answers use current database records and experimental model output."
              : "Checking database connection…"}
          </p>
        </div>

        <div className="ff-chat-messages" aria-live="polite">
          {messages.map((item, index) => (
            <article className={"ff-chat-message " + item.role} key={index}>
              <span className="ff-chat-avatar" aria-hidden="true">
                {item.role === "assistant" ? <Bot size={15} /> : <MessageCircle size={15} />}
              </span>
              <div className="ff-chat-bubble">
                <p>{item.content}</p>
                {item.sources?.length > 0 && (
                  <small>Sources: {item.sources.join(", ")}</small>
                )}
                {item.mode && <small>Response mode: {item.mode.replaceAll("_", " ")}</small>}
              </div>
            </article>
          ))}
          {busy && <p className="ff-chat-pending">Reading current fleet records…</p>}
          <div ref={tailRef} />
        </div>

        {error && <p className="ff-connected-error">{error}</p>}

        {messages.length === 1 && (
          <div className="ff-assistant-examples">
            <span>Try asking</span>
            {EXAMPLES.map((example) => (
              <button key={example} type="button" onClick={() => void sendMessage(example)}>
                {example} <ArrowRight size={13} />
              </button>
            ))}
          </div>
        )}

        <form
          className="ff-assistant-compose"
          onSubmit={(event) => {
            event.preventDefault();
            void sendMessage();
          }}
        >
          <label className="sr-only" htmlFor="ff-assistant-input">Ask about your fleet</label>
          <input
            id="ff-assistant-input"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Ask about vehicles, risk, charging…"
            maxLength={1000}
            disabled={busy}
          />
          <button type="submit" aria-label="Send question" disabled={busy || !input.trim()}>
            <Send size={16} />
          </button>
        </form>

        <button
          type="button"
          className="ff-assistant-maintenance-link"
          onClick={onOpenMaintenance}
        >
          Open maintenance actions
        </button>

        <p className="ff-assistant-disclaimer">
          The assistant does not execute actions. Model contributions are not causal explanations; the Random Forest and anomaly detector use synthetic demonstration data.
        </p>
      </div>
    </aside>
  );
}
