import { useState } from "react";
import { setAccessToken } from "../apiClient";

const pageStyle = {
  minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
  padding: "25px", background: "#f2ebdf", fontFamily: "DM Sans, Arial, sans-serif",
};
const cardStyle = {
  width: "100%", maxWidth: "440px", padding: "38px", background: "#faf7f0",
  border: "1px solid #ded4c7", borderRadius: "12px", boxShadow: "0 15px 45px rgba(48,41,35,.10)",
  boxSizing: "border-box",
};
const fieldStyle = {
  width: "100%", padding: "13px", marginTop: "8px", border: "1px solid #d8cfc1",
  borderRadius: "6px", background: "#fff", boxSizing: "border-box", color: "#302923",
};

async function readResponse(response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || "Request failed.");
  return payload;
}

export function LoginScreen({ onLogin }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetMode, setResetMode] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submitLogin(event) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      onLogin(await readResponse(response));
      setPassword("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitReset(event) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await fetch("/api/auth/password-reset/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: resetToken.trim(), new_password: newPassword }),
      });
      const payload = await readResponse(response);
      setMessage(payload.message || "Password updated. Sign in with your new password.");
      setResetToken(""); setNewPassword(""); setResetMode(false);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={pageStyle}>
      <form onSubmit={resetMode ? submitReset : submitLogin} style={cardStyle}>
        <div style={{
          width: "48px", height: "48px", borderRadius: "10px", display: "grid",
          placeItems: "center", background: "#542638", color: "#fff", marginBottom: "22px",
        }}><span aria-hidden="true" style={{ fontSize: "24px" }}>⚡</span></div>
        <small style={{ color: "#705b4b", letterSpacing: "2px" }}>EV FASTFLEET</small>
        <h1 style={{ color: "#542638", fontFamily: "Georgia, serif", fontSize: "30px", margin: "12px 0 8px" }}>
          {resetMode ? "Reset your password" : "Sign in to FastFleet"}
        </h1>
        <p style={{ color: "#5f554b", fontSize: "14px", lineHeight: 1.6 }}>
          {resetMode
            ? "Enter the one-time reset token supplied by your administrator and choose a new password."
            : "Use the account credentials supplied by your FastFleet administrator."}
        </p>
        {resetMode ? <>
          <label htmlFor="reset-token" style={{ display: "block", marginTop: "22px", fontSize: "14px", color: "#51483e" }}>One-time reset token</label>
          <textarea id="reset-token" required rows={3} value={resetToken} onChange={(event) => setResetToken(event.target.value)} style={{ ...fieldStyle, resize: "vertical" }} />
          <label htmlFor="reset-new-password" style={{ display: "block", marginTop: "16px", fontSize: "14px", color: "#51483e" }}>New password (12+ characters)</label>
          <input id="reset-new-password" required minLength={12} type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} style={fieldStyle} />
        </> : <>
          <label htmlFor="login-email" style={{ display: "block", marginTop: "22px", fontSize: "14px", color: "#51483e" }}>Email address</label>
          <input id="login-email" required type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} style={fieldStyle} />
          <label htmlFor="login-password" style={{ display: "block", marginTop: "16px", fontSize: "14px", color: "#51483e" }}>Password</label>
          <input id="login-password" required type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} style={fieldStyle} />
        </>}
        {error && <p role="alert" style={{ color: "#9b2335", fontSize: "14px", lineHeight: 1.5 }}>{error}</p>}
        {message && <p role="status" style={{ color: "#3f5b45", fontSize: "14px", lineHeight: 1.5 }}>{message}</p>}
        <button type="submit" disabled={busy} style={{
          width: "100%", padding: "14px", marginTop: "22px", border: 0, borderRadius: "6px",
          background: "#542638", color: "#fff", fontWeight: 600, cursor: busy ? "wait" : "pointer",
        }}>{busy ? "Please wait…" : resetMode ? "Set new password" : "Sign in"}</button>
        <button type="button" onClick={() => { setResetMode((value) => !value); setError(""); setMessage(""); }} style={{
          width: "100%", marginTop: "13px", padding: "8px", border: 0, background: "transparent",
          color: "#542638", textDecoration: "underline", cursor: "pointer",
        }}>{resetMode ? "Return to sign in" : "I have a password reset token"}</button>
        <p style={{ fontSize: "12px", lineHeight: 1.6, color: "#65594d", marginTop: "18px" }}>
          Accounts are created by an administrator. Reset tokens are one-time and expire after 15 minutes.
        </p>
      </form>
    </main>
  );
}

export function PasswordChangeScreen({ user, onChanged }) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/auth/change-password", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      const payload = await readResponse(response);
      setAccessToken(payload.access_token);
      onChanged(payload.user);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={pageStyle}>
      <form onSubmit={submit} style={cardStyle}>
        <small style={{ color: "#705b4b", letterSpacing: "2px" }}>EV FASTFLEET ACCOUNT SECURITY</small>
        <h1 style={{ color: "#542638", fontFamily: "Georgia, serif", fontSize: "28px" }}>Set a new password</h1>
        <p style={{ color: "#5f554b", lineHeight: 1.6 }}>{user?.email} must change the temporary password before fleet data is available.</p>
        <label htmlFor="current-password" style={{ display: "block", marginTop: "20px", fontSize: "14px", color: "#51483e" }}>Current password</label>
        <input id="current-password" required type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} style={fieldStyle} />
        <label htmlFor="new-password" style={{ display: "block", marginTop: "16px", fontSize: "14px", color: "#51483e" }}>New password (12+ characters)</label>
        <input id="new-password" required minLength={12} type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} style={fieldStyle} />
        {error && <p role="alert" style={{ color: "#9b2335", fontSize: "14px" }}>{error}</p>}
        <button type="submit" disabled={busy} style={{
          width: "100%", padding: "14px", marginTop: "22px", border: 0, borderRadius: "6px",
          background: "#542638", color: "#fff", fontWeight: 600, cursor: busy ? "wait" : "pointer",
        }}>{busy ? "Saving…" : "Change password"}</button>
      </form>
    </main>
  );
}
