import { useState, useEffect, useCallback } from "react";
import { authFetch } from "./auth.js";

const API_URL = import.meta.env.VITE_API_URL || "";

const TONE_TRAITS = ["friendliness", "enthusiasm", "verbosity", "humor", "sharing"];
const TONE_LEVELS = ["low", "medium", "high"];

function AdminPage({ onBack }) {
  const [tab, setTab] = useState("cost");
  const [config, setConfig] = useState(null);
  const [usage, setUsage] = useState(null);
  const [persona, setPersona] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [saved, setSaved] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadConfig = useCallback(async () => {
    const res = await authFetch(`${API_URL}/api/admin/config`);
    const data = await res.json();
    setConfig(data.config);
    setUsage(data.usage);
    setPersona(data.persona);
    setLoading(false);
  }, []);

  const loadAnalytics = useCallback(async () => {
    const res = await authFetch(`${API_URL}/api/admin/analytics?days=7`);
    setAnalytics(await res.json());
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  useEffect(() => {
    if (tab === "analytics") loadAnalytics();
  }, [tab, loadAnalytics]);

  function flash(msg) {
    setSaved(msg);
    setTimeout(() => setSaved(null), 2500);
  }

  async function saveCost(e) {
    e.preventDefault();
    const body = {
      daily_input_token_limit: Number(config.daily_input_token_limit),
      daily_output_token_limit: Number(config.daily_output_token_limit),
      monthly_cost_limit_usd: Number(config.monthly_cost_limit_usd),
      model: config.model,
    };
    await authFetch(`${API_URL}/api/admin/config`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    flash("Saved");
    loadConfig();
  }

  async function setTone(trait, level) {
    setPersona((p) => ({ ...p, [trait]: level }));
    await authFetch(`${API_URL}/api/admin/persona`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [trait]: level }),
    });
    flash("Tone updated");
  }

  if (loading) return <div className="admin-loading">Loading admin...</div>;

  return (
    <div className="app">
      <header className="header">
        <div className="header-top">
          <div>
            <h1>Admin</h1>
            <div className="admin-tabs">
              {["cost", "persona", "analytics"].map((t) => (
                <button key={t} className={`tab-btn ${tab === t ? "active" : ""}`} onClick={() => setTab(t)}>
                  {t === "cost" ? "Cost & Model" : t === "persona" ? "Tone" : "Activity"}
                </button>
              ))}
            </div>
          </div>
          <button className="back-btn" onClick={onBack}>
            &larr; Back to chat
          </button>
        </div>
      </header>

      <main className="admin-container">
        {saved && <div className="success-message">{saved}</div>}

        {tab === "cost" && (
          <>
            <div className="admin-section">
              <h2>Usage</h2>
              <div className="stats-grid">
                <div className="stat-card">
                  <span className="stat-label">Today's cost</span>
                  <span className="stat-value">${usage.today.cost_usd.toFixed(2)}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">This month</span>
                  <span className="stat-value">${usage.month.cost_usd.toFixed(2)}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Monthly cap</span>
                  <span className="stat-value">${usage.month.limit_usd}</span>
                </div>
              </div>
            </div>

            <div className="admin-section">
              <h2>Model</h2>
              <div className="tone-selector">
                {Object.entries(config.model_options).map(([key, opt]) => (
                  <button
                    key={key}
                    className={`tone-btn ${config.model === key ? "active" : ""}`}
                    onClick={() => setConfig((c) => ({ ...c, model: key }))}
                    title={`$${opt.input_cost_per_million}/$${opt.output_cost_per_million} per 1M tokens`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="admin-section">
              <h2>Cost limits</h2>
              <form className="config-form" onSubmit={saveCost}>
                <div className="config-field">
                  <label>Daily input token limit</label>
                  <input
                    type="number"
                    value={config.daily_input_token_limit}
                    onChange={(e) => setConfig((c) => ({ ...c, daily_input_token_limit: e.target.value }))}
                  />
                </div>
                <div className="config-field">
                  <label>Daily output token limit</label>
                  <input
                    type="number"
                    value={config.daily_output_token_limit}
                    onChange={(e) => setConfig((c) => ({ ...c, daily_output_token_limit: e.target.value }))}
                  />
                </div>
                <div className="config-field">
                  <label>Monthly cost cap (USD)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={config.monthly_cost_limit_usd}
                    onChange={(e) => setConfig((c) => ({ ...c, monthly_cost_limit_usd: e.target.value }))}
                  />
                  <span className="field-hint">The server stops answering (on the shared key) once a limit is reached.</span>
                </div>
                <button type="submit" className="save-btn">
                  Save
                </button>
              </form>
            </div>
          </>
        )}

        {tab === "persona" && (
          <div className="admin-section">
            <h2>Tone</h2>
            <p className="field-hint" style={{ marginBottom: 16 }}>
              Nudge how the persona comes across. These layer on top of the persona/ files.
            </p>
            {TONE_TRAITS.map((trait) => (
              <div key={trait} style={{ marginBottom: 16 }}>
                <label style={{ display: "block", marginBottom: 6, textTransform: "capitalize", fontWeight: 600, fontSize: "0.9rem" }}>
                  {trait}
                </label>
                <div className="tone-selector">
                  {TONE_LEVELS.map((level) => (
                    <button
                      key={level}
                      className={`tone-btn ${persona[trait] === level ? "active" : ""}`}
                      onClick={() => setTone(trait, level)}
                    >
                      {level}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "analytics" && analytics && (
          <>
            <div className="admin-section">
              <h2>Totals</h2>
              <div className="stats-grid">
                <div className="stat-card">
                  <span className="stat-label">Conversations</span>
                  <span className="stat-value">{analytics.summary.total_conversations}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Messages</span>
                  <span className="stat-value">{analytics.summary.total_messages}</span>
                </div>
                <div className="stat-card">
                  <span className="stat-label">Signed-in chats</span>
                  <span className="stat-value">{analytics.summary.signed_in_conversations}</span>
                </div>
              </div>
            </div>

            <div className="admin-section">
              <h2>Last 7 days</h2>
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Conversations</th>
                      <th>Messages</th>
                      <th>Input tokens</th>
                      <th>Output tokens</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.daily.map((d) => (
                      <tr key={d.date} className={d.messages === 0 ? "row-zero" : ""}>
                        <td className="cell-nowrap">{d.date}</td>
                        <td>{d.conversations}</td>
                        <td>{d.messages}</td>
                        <td>{d.input_tokens.toLocaleString()}</td>
                        <td>{d.output_tokens.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="admin-section">
              <h2>Recent conversations</h2>
              <div className="analytics-table-wrap">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Started</th>
                      <th>Messages</th>
                      <th>First question</th>
                      <th>User</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.recent_conversations.map((c) => (
                      <tr key={c.session_id}>
                        <td className="cell-nowrap">{new Date(c.started_at).toLocaleString()}</td>
                        <td>{c.message_count}</td>
                        <td className="cell-question">{c.first_question}</td>
                        <td>{c.user_email || "anonymous"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

export default AdminPage;
