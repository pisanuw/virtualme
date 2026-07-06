import { useState, useRef, useEffect, useCallback } from "react";
import "./App.css";
import AdminPage from "./AdminPage.jsx";
import { authFetch } from "./auth.js";

const API_URL = import.meta.env.VITE_API_URL || "";
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";

// Branding — set these in frontend/.env so you don't have to edit code.
const PERSONA_NAME = import.meta.env.VITE_PERSONA_NAME || "Alex Rivera";
const PERSONA_TAGLINE =
  import.meta.env.VITE_PERSONA_TAGLINE ||
  `Chat with a digital version of ${PERSONA_NAME}.`;

// Initials for the little avatar circle (e.g. "Alex Rivera" -> "AR").
const INITIALS = PERSONA_NAME.split(/\s+/)
  .filter(Boolean)
  .slice(0, 2)
  .map((w) => w[0].toUpperCase())
  .join("");

// Generic starter questions. Edit these to fit your persona.
const SAMPLE_QUESTIONS = [
  "Tell me about yourself",
  "What do you do for work?",
  "What are you into outside of work?",
  "What's a project you're proud of?",
  "What do you think about AI?",
  "What's your teaching or work philosophy?",
  "Where did you grow up?",
  "What's something people get wrong about you?",
];

function pickSuggestions() {
  return [...SAMPLE_QUESTIONS].sort(() => Math.random() - 0.5).slice(0, 4);
}

function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sessionId, setSessionId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [remaining, setRemaining] = useState(null);
  const [error, setError] = useState(null);
  const [lastUsage, setLastUsage] = useState(null);
  const [sessionUsage, setSessionUsage] = useState({ input: 0, output: 0 });
  const [user, setUser] = useState(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);
  const [showKeyInput, setShowKeyInput] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [apiKeyLoading, setApiKeyLoading] = useState(false);
  const [apiKeyError, setApiKeyError] = useState(null);
  const [shownSuggestions, setShownSuggestions] = useState(pickSuggestions);
  const googleBtnRef = useRef(null);
  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);
  const streamingRef = useRef("");

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Check for an existing sign-in on load (token in localStorage)
  useEffect(() => {
    if (!localStorage.getItem("auth_token")) {
      setAuthChecked(true);
      return;
    }
    authFetch(`${API_URL}/api/auth/me`)
      .then((r) => r.json())
      .then((data) => {
        if (data.user) setUser(data.user);
        else localStorage.removeItem("auth_token");
      })
      .catch(() => localStorage.removeItem("auth_token"))
      .finally(() => setAuthChecked(true));
  }, []);

  // Keep the sign-in callback in a ref so Google's SDK always calls the
  // latest version. Assigned in an effect (not during render) to keep React happy.
  const googleCallbackRef = useRef(null);
  useEffect(() => {
    googleCallbackRef.current = async (response) => {
      try {
        const res = await fetch(`${API_URL}/api/auth/google`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ credential: response.credential }),
        });
        if (!res.ok) throw new Error("Auth failed");
        const data = await res.json();
        if (data.token) localStorage.setItem("auth_token", data.token);
        setUser(data);
        window.google?.accounts?.id?.cancel();
        if (googleBtnRef.current) googleBtnRef.current.innerHTML = "";
      } catch {
        setError("Sign-in failed. Please try again.");
      }
    };
  });

  // Load Google Identity Services and render the sign-in button
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !authChecked || user) return;

    function initGoogle() {
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (resp) => googleCallbackRef.current(resp),
      });
      if (googleBtnRef.current) {
        window.google.accounts.id.renderButton(googleBtnRef.current, {
          type: "standard",
          theme: "outline",
          size: "medium",
          text: "signin_with",
        });
      }
    }

    if (window.google?.accounts?.id) {
      initGoogle();
      return;
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = initGoogle;
    document.head.appendChild(script);
    return () => {
      document.head.removeChild(script);
    };
  }, [user, authChecked]);

  async function handleSignOut() {
    authFetch(`${API_URL}/api/auth/logout`, { method: "POST" }).catch(() => {});
    localStorage.removeItem("auth_token");
    setUser(null);
    setShowAdmin(false);
    setShowKeyInput(false);
    window.google?.accounts.id.disableAutoSelect();
  }

  async function saveApiKey(e) {
    e.preventDefault();
    if (!apiKeyInput.trim()) return;
    setApiKeyLoading(true);
    setApiKeyError(null);
    try {
      const res = await authFetch(`${API_URL}/api/user/apikey`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: apiKeyInput.trim() }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({ detail: "Failed" }));
        throw new Error(data.detail || "Failed to save key");
      }
      setUser((prev) => ({ ...prev, has_api_key: true }));
      setApiKeyInput("");
      setShowKeyInput(false);
    } catch (err) {
      setApiKeyError(err.message);
    } finally {
      setApiKeyLoading(false);
    }
  }

  async function clearApiKey() {
    try {
      await authFetch(`${API_URL}/api/user/apikey`, { method: "DELETE" });
      setUser((prev) => ({ ...prev, has_api_key: false }));
    } catch {
      /* ignore */
    }
  }

  async function sendMessage(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;

    setInput("");
    setError(null);
    streamingRef.current = "";

    setMessages((prev) => [
      ...prev,
      { role: "user", content: text, timestamp: new Date() },
      { role: "assistant", content: "", timestamp: new Date() },
    ]);
    setLoading(true);

    try {
      const res = await authFetch(`${API_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          session_id: sessionId,
          message: text,
          use_own_key: !!user?.has_api_key,
        }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Server error" }));
        throw new Error(err.detail || `Error ${res.status}`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const payload = line.slice(6);
          if (payload === "[DONE]") continue;
          try {
            const data = JSON.parse(payload);
            if (data.type === "chunk") {
              streamingRef.current += data.text;
              const currentText = streamingRef.current;
              setMessages((prev) => {
                const updated = [...prev];
                updated[updated.length - 1] = {
                  ...updated[updated.length - 1],
                  content: currentText,
                };
                return updated;
              });
              scrollToBottom();
            } else if (data.type === "done") {
              setSessionId(data.session_id);
              setRemaining(data.messages_remaining);
              if (data.usage) {
                setLastUsage(data.usage);
                setSessionUsage((prev) => ({
                  input: prev.input + data.usage.input_tokens,
                  output: prev.output + data.usage.output_tokens,
                }));
              }
            } else if (data.type === "error") {
              throw new Error(data.text);
            }
          } catch (parseErr) {
            if (parseErr instanceof Error && parseErr.message) throw parseErr;
          }
        }
      }
    } catch (err) {
      setError(err.message);
      if (!streamingRef.current) {
        setMessages((prev) => prev.slice(0, -1));
      }
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  function startNewSession() {
    setMessages([]);
    setSessionId(null);
    setRemaining(null);
    setError(null);
    setLastUsage(null);
    setSessionUsage({ input: 0, output: 0 });
    setShownSuggestions(pickSuggestions());
    inputRef.current?.focus();
  }

  function handleSuggestion(text) {
    setInput(text);
    inputRef.current?.focus();
  }

  if (showAdmin && user?.is_admin) {
    return <AdminPage onBack={() => setShowAdmin(false)} />;
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-top">
          <div>
            <h1>{PERSONA_NAME}</h1>
            <p className="subtitle">{PERSONA_TAGLINE}</p>
          </div>
          <div className="auth-area" key={user ? "in" : "out"}>
            {user ? (
              <div className="user-info">
                {user.picture && (
                  <img src={user.picture} alt="" className="user-avatar" referrerPolicy="no-referrer" />
                )}
                <span className="user-name">{user.name}</span>
                {user.has_api_key ? (
                  <button className="key-badge" onClick={clearApiKey} title="Using your API key. Click to remove.">
                    Your key
                  </button>
                ) : (
                  <button className="key-btn" onClick={() => setShowKeyInput(!showKeyInput)} title="Use your own Anthropic API key">
                    Add key
                  </button>
                )}
                {user.is_admin && (
                  <button className="admin-link" onClick={() => setShowAdmin(true)}>
                    Admin
                  </button>
                )}
                <button className="sign-out-btn" onClick={handleSignOut}>
                  Sign out
                </button>
              </div>
            ) : (
              GOOGLE_CLIENT_ID && authChecked && <div ref={googleBtnRef} className="google-btn-container" />
            )}
          </div>
        </div>
      </header>

      {showKeyInput && (
        <div className="key-input-bar">
          <form onSubmit={saveApiKey} className="key-form">
            <input
              type="password"
              value={apiKeyInput}
              onChange={(e) => setApiKeyInput(e.target.value)}
              placeholder="sk-ant-api03-..."
              disabled={apiKeyLoading}
              autoFocus
            />
            <button type="submit" disabled={apiKeyLoading || !apiKeyInput.trim()}>
              {apiKeyLoading ? "Checking..." : "Save"}
            </button>
            <button type="button" onClick={() => { setShowKeyInput(false); setApiKeyError(null); }}>
              Cancel
            </button>
          </form>
          {apiKeyError && <p className="key-error">{apiKeyError}</p>}
          <p className="key-hint">Your key is validated and kept in memory for this session only. It is never logged.</p>
        </div>
      )}

      <main className="chat-container">
        {messages.length === 0 && (
          <div className="welcome">
            <div className="welcome-avatar">{INITIALS}</div>
            <h2>Hi, I'm the digital version of {PERSONA_NAME}.</h2>
            <p>Ask me about my work, my interests, my opinions, or anything else.</p>
            <div className="suggestions">
              {shownSuggestions.map((q) => (
                <button key={q} onClick={() => handleSuggestion(q)}>
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="messages">
          {messages.map((msg, i) => (
            <div key={i} className={`message ${msg.role}`}>
              {msg.role === "assistant" && <div className="avatar">{INITIALS}</div>}
              <div className="bubble">
                {msg.content}
                {loading && msg.role === "assistant" && i === messages.length - 1 && (
                  <span className="cursor">|</span>
                )}
                {msg.timestamp && (
                  <span className="msg-time">
                    {msg.timestamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                )}
              </div>
            </div>
          ))}
          {error && <div className="error-message">{error}</div>}
          <div ref={messagesEndRef} />
        </div>
      </main>

      <footer className="input-area">
        <form onSubmit={sendMessage} className="input-form">
          <textarea
            ref={inputRef}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = Math.min(e.target.scrollHeight, 200) + "px";
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.ctrlKey && !e.shiftKey) {
                e.preventDefault();
                sendMessage(e);
              }
            }}
            placeholder={`Ask ${PERSONA_NAME} anything...`}
            disabled={loading}
            maxLength={2000}
            rows={1}
          />
          <button type="submit" disabled={loading || !input.trim()}>
            Send
          </button>
        </form>
        <div className="footer-info">
          {lastUsage && (
            <span className="token-info" title="Last message and cumulative session token usage.">
              Last: {lastUsage.input_tokens}/{lastUsage.output_tokens} | Session: {sessionUsage.input}/{sessionUsage.output}
            </span>
          )}
          {remaining !== null && <span className="remaining">{remaining} messages remaining</span>}
          <button className="new-session" onClick={startNewSession}>
            New conversation
          </button>
        </div>
      </footer>
    </div>
  );
}

export default App;
