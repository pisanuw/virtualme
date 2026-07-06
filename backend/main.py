"""FastAPI backend for the digital-persona chat app.

This file is persona-agnostic. Everything that makes the bot a specific
person lives in the persona/ markdown files. Here we just:
  - build the system prompt from persona/
  - stream chat responses from Claude
  - (optionally) support Google Sign-In + an admin page
  - track lightweight usage and enforce cost limits
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date
from typing import Optional

import anthropic
import jwt
from dotenv import load_dotenv
from fastapi import Cookie, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import analytics
from persona import (
    get_system_prompt,
    get_tone_block,
    reload_system_prompt,
    persona_config,
    VALID_LEVELS,
)

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

load_dotenv()

# ── Auth config (all optional — the chat works without any of this) ────────
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
JWT_SECRET = os.getenv("JWT_SECRET", os.urandom(32).hex())
ADMIN_EMAILS = [
    e.strip().lower()
    for e in os.getenv("ADMIN_EMAILS", "").split(",")
    if e.strip()
]

# CORS: comma-separated list of allowed website origins (for production).
# localhost is always allowed so local development works out of the box.
_extra_origins = [
    o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
]
ALLOWED_ORIGINS = _extra_origins + [
    "http://localhost:5173",
    "http://localhost:4173",
]

# ── Rate limiting (simple in-memory guards) ────────────────────────────────
sessions: dict[str, list[dict]] = {}
rate_limits: dict[str, list[float]] = defaultdict(list)
MAX_MESSAGES_PER_SESSION = int(os.getenv("MAX_MESSAGES_PER_SESSION", "50"))
MAX_MESSAGES_PER_MINUTE = int(os.getenv("MAX_MESSAGES_PER_MINUTE", "5"))
SESSION_TTL_SECONDS = 3600

# ── Model options (admin can switch between these) ─────────────────────────
MODEL_OPTIONS = {
    "haiku": {
        "id": "claude-haiku-4-5",
        "label": "Haiku 4.5 (budget)",
        "input_cost_per_million": 1.0,
        "output_cost_per_million": 5.0,
    },
    "sonnet": {
        "id": "claude-sonnet-4-6",
        "label": "Sonnet 4.6 (default)",
        "input_cost_per_million": 3.0,
        "output_cost_per_million": 15.0,
    },
    "opus": {
        "id": "claude-opus-4-8",
        "label": "Opus 4.8 (premium)",
        "input_cost_per_million": 5.0,
        "output_cost_per_million": 25.0,
    },
}
DEFAULT_MODEL = "sonnet"

_model_key = os.getenv("CHAT_MODEL", DEFAULT_MODEL).lower()
if _model_key not in MODEL_OPTIONS:
    _model_key = DEFAULT_MODEL
_model = MODEL_OPTIONS[_model_key]

# ── Cost controls (loaded from .env, overridable by admin at runtime) ──────
cost_config = {
    "daily_input_token_limit": int(os.getenv("DAILY_INPUT_TOKEN_LIMIT", "2000000")),
    "daily_output_token_limit": int(os.getenv("DAILY_OUTPUT_TOKEN_LIMIT", "500000")),
    "monthly_cost_limit_usd": float(os.getenv("MONTHLY_COST_LIMIT_USD", "50.0")),
    "model": _model_key,
    "input_cost_per_token": _model["input_cost_per_million"] / 1_000_000,
    "output_cost_per_token": _model["output_cost_per_million"] / 1_000_000,
}

# ── Per-user API keys (email -> Anthropic API key), stored in memory ───────
user_api_keys: dict[str, str] = {}

client: Optional[anthropic.Anthropic] = None


def get_today() -> str:
    return date.today().isoformat()


def get_month() -> str:
    return date.today().strftime("%Y-%m")


def _current_model_id() -> str:
    return MODEL_OPTIONS[cost_config["model"]]["id"]


def _set_model(key: str):
    m = MODEL_OPTIONS[key]
    cost_config["model"] = key
    cost_config["input_cost_per_token"] = m["input_cost_per_million"] / 1_000_000
    cost_config["output_cost_per_token"] = m["output_cost_per_million"] / 1_000_000


def check_cost_limits():
    today = get_today()
    day_usage = analytics.get_day_usage(today)
    hint = " Sign in and add your own Anthropic API key to keep chatting."
    if day_usage["input_tokens"] >= cost_config["daily_input_token_limit"]:
        raise HTTPException(status_code=429, detail="Daily usage limit reached." + hint)
    if day_usage["output_tokens"] >= cost_config["daily_output_token_limit"]:
        raise HTTPException(status_code=429, detail="Daily usage limit reached." + hint)
    month_cost = analytics.get_month_cost(
        get_month(), cost_config["input_cost_per_token"], cost_config["output_cost_per_token"]
    )
    if month_cost >= cost_config["monthly_cost_limit_usd"]:
        raise HTTPException(status_code=429, detail="Monthly budget reached." + hint)


# ── Auth helpers ───────────────────────────────────────────────────────────

def create_jwt(email: str, name: str, picture: str) -> str:
    return jwt.encode(
        {"email": email, "name": name, "picture": picture, "exp": time.time() + 86400},
        JWT_SECRET,
        algorithm="HS256",
    )


def decode_jwt(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except (jwt.InvalidTokenError, jwt.ExpiredSignatureError):
        return None


def resolve_token(auth_token: Optional[str], authorization: Optional[str]) -> Optional[str]:
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:]
    return auth_token


def get_current_user(token: Optional[str]) -> Optional[dict]:
    return decode_jwt(token) if token else None


def require_admin(token: Optional[str]) -> dict:
    user = get_current_user(token)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user["email"].lower() not in ADMIN_EMAILS:
        raise HTTPException(status_code=403, detail="Not authorized")
    return user


def _friendly_api_error(e: anthropic.APIError) -> str:
    status = getattr(e, "status_code", None)
    msg = str(getattr(e, "message", ""))
    if status == 429 or "rate_limit" in msg:
        return "Rate limit exceeded, try again in a minute."
    if status == 401 or "authentication" in msg.lower():
        return "The API key is invalid or expired."
    if status == 400 or "invalid_request" in msg:
        return "The request was too large. Try a shorter conversation."
    if status == 529 or "overloaded" in msg.lower():
        return "The model is overloaded right now, try again in a moment."
    if status and status >= 500:
        return "Model service error, try again in a moment."
    return "Something went wrong, please try again."


# ── App lifecycle ──────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    global client
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set. Copy backend/.env.example to backend/.env and add your key.")
    client = anthropic.Anthropic(api_key=api_key)
    log.info("System prompt loaded: %s characters", f"{len(get_system_prompt()):,}")
    if ADMIN_EMAILS:
        log.info("Admin emails: %s", ADMIN_EMAILS)

    # Restore any admin settings saved to the database
    saved = analytics.load_settings()
    for key in ("daily_input_token_limit", "daily_output_token_limit"):
        if key in saved:
            cost_config[key] = int(saved[key])
    if "monthly_cost_limit_usd" in saved:
        cost_config["monthly_cost_limit_usd"] = float(saved["monthly_cost_limit_usd"])
    if "model" in saved and saved["model"] in MODEL_OPTIONS:
        _set_model(saved["model"])
    for key in ("friendliness", "enthusiasm", "verbosity", "humor", "sharing"):
        if f"persona_{key}" in saved:
            persona_config[key] = saved[f"persona_{key}"]
    yield


app = FastAPI(title="Digital Persona Chat", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Auth endpoints (only active if GOOGLE_CLIENT_ID is set) ─────────────────

class GoogleAuthRequest(BaseModel):
    credential: str


@app.post("/api/auth/google")
async def auth_google(req: GoogleAuthRequest, response: Response):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=400, detail="Sign-in is not configured on this server.")
    # Imported lazily so google-auth is only needed when sign-in is enabled
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token
    try:
        idinfo = google_id_token.verify_oauth2_token(
            req.credential, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    email = idinfo["email"]
    name = idinfo.get("name", email)
    picture = idinfo.get("picture", "")
    token = create_jwt(email, name, picture)
    response.set_cookie("auth_token", token, httponly=True, samesite="lax", max_age=86400, secure=False)
    return {
        "email": email,
        "name": name,
        "picture": picture,
        "is_admin": email.lower() in ADMIN_EMAILS,
        "token": token,
    }


@app.post("/api/auth/logout")
async def auth_logout(response: Response):
    response.delete_cookie("auth_token")
    return {"ok": True}


@app.get("/api/auth/me")
async def auth_me(
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    user = get_current_user(resolve_token(auth_token, authorization))
    if not user:
        return {"user": None}
    return {
        "user": {
            "email": user["email"],
            "name": user["name"],
            "picture": user.get("picture", ""),
            "is_admin": user["email"].lower() in ADMIN_EMAILS,
            "has_api_key": user["email"].lower() in user_api_keys,
        }
    }


# ── User API key (BYOK) endpoints ──────────────────────────────────────────

class ApiKeyRequest(BaseModel):
    api_key: str


@app.put("/api/user/apikey")
async def set_user_apikey(
    req: ApiKeyRequest,
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    user = get_current_user(resolve_token(auth_token, authorization))
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    key = req.api_key.strip()
    if not key.startswith("sk-ant-"):
        raise HTTPException(status_code=400, detail="Invalid API key format")
    try:
        anthropic.Anthropic(api_key=key).messages.create(
            model=_current_model_id(),
            max_tokens=1,
            messages=[{"role": "user", "content": "hi"}],
        )
    except anthropic.AuthenticationError:
        raise HTTPException(status_code=400, detail="API key is invalid or expired")
    except anthropic.APIError:
        pass  # Non-auth errors (rate limit, etc.) still mean the key is valid
    user_api_keys[user["email"].lower()] = key
    return {"has_key": True}


@app.delete("/api/user/apikey")
async def clear_user_apikey(
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    user = get_current_user(resolve_token(auth_token, authorization))
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user_api_keys.pop(user["email"].lower(), None)
    return {"has_key": False}


# ── Admin endpoints ────────────────────────────────────────────────────────

@app.get("/api/admin/config")
async def admin_get_config(
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    require_admin(resolve_token(auth_token, authorization))
    today, month = get_today(), get_month()
    day_usage = analytics.get_day_usage(today)
    month_cost = analytics.get_month_cost(
        month, cost_config["input_cost_per_token"], cost_config["output_cost_per_token"]
    )
    day_cost = (
        day_usage["input_tokens"] * cost_config["input_cost_per_token"]
        + day_usage["output_tokens"] * cost_config["output_cost_per_token"]
    )
    return {
        "config": {
            "daily_input_token_limit": cost_config["daily_input_token_limit"],
            "daily_output_token_limit": cost_config["daily_output_token_limit"],
            "monthly_cost_limit_usd": cost_config["monthly_cost_limit_usd"],
            "model": cost_config["model"],
            "model_options": {
                k: {"label": v["label"],
                    "input_cost_per_million": v["input_cost_per_million"],
                    "output_cost_per_million": v["output_cost_per_million"]}
                for k, v in MODEL_OPTIONS.items()
            },
        },
        "usage": {
            "today": {"date": today, **day_usage, "cost_usd": round(day_cost, 4)},
            "month": {"month": month, "cost_usd": round(month_cost, 4),
                      "limit_usd": cost_config["monthly_cost_limit_usd"]},
        },
        "sessions": {"active": len(sessions)},
        "persona": dict(persona_config),
    }


class ConfigUpdate(BaseModel):
    daily_input_token_limit: Optional[int] = None
    daily_output_token_limit: Optional[int] = None
    monthly_cost_limit_usd: Optional[float] = None
    model: Optional[str] = None


@app.put("/api/admin/config")
async def admin_update_config(
    req: ConfigUpdate,
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    require_admin(resolve_token(auth_token, authorization))
    if req.daily_input_token_limit is not None:
        cost_config["daily_input_token_limit"] = req.daily_input_token_limit
        analytics.save_setting("daily_input_token_limit", str(req.daily_input_token_limit))
    if req.daily_output_token_limit is not None:
        cost_config["daily_output_token_limit"] = req.daily_output_token_limit
        analytics.save_setting("daily_output_token_limit", str(req.daily_output_token_limit))
    if req.monthly_cost_limit_usd is not None:
        cost_config["monthly_cost_limit_usd"] = req.monthly_cost_limit_usd
        analytics.save_setting("monthly_cost_limit_usd", str(req.monthly_cost_limit_usd))
    if req.model is not None:
        key = req.model.lower()
        if key not in MODEL_OPTIONS:
            raise HTTPException(status_code=400, detail=f"Unknown model: {key}")
        _set_model(key)
        analytics.save_setting("model", key)
    return {"message": "Config updated"}


class PersonaUpdate(BaseModel):
    friendliness: Optional[str] = None
    enthusiasm: Optional[str] = None
    verbosity: Optional[str] = None
    humor: Optional[str] = None
    sharing: Optional[str] = None


@app.put("/api/admin/persona")
async def admin_update_persona(
    req: PersonaUpdate,
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    require_admin(resolve_token(auth_token, authorization))
    for field in ["friendliness", "enthusiasm", "verbosity", "humor", "sharing"]:
        value = getattr(req, field)
        if value is not None:
            value = value.lower()
            if value not in VALID_LEVELS:
                raise HTTPException(status_code=400, detail=f"Invalid value for {field}")
            persona_config[field] = value
            analytics.save_setting(f"persona_{field}", value)
    reload_system_prompt()
    return {"persona": dict(persona_config), "message": "Persona updated"}


@app.get("/api/admin/analytics")
async def admin_analytics(
    days: int = 7,
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    require_admin(resolve_token(auth_token, authorization))
    return {
        "summary": analytics.get_summary(),
        "daily": analytics.get_daily_stats(days),
        "recent_conversations": analytics.get_recent_conversations(50),
    }


# ── Chat endpoint ──────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str
    use_own_key: bool = False


def cleanup_old_sessions():
    now = time.time()
    expired = [
        sid for sid, ts in rate_limits.items()
        if ts and now - ts[-1] > SESSION_TTL_SECONDS
    ]
    for sid in expired:
        sessions.pop(sid, None)
        rate_limits.pop(sid, None)


def check_rate_limit(session_id: str):
    now = time.time()
    recent = [t for t in rate_limits[session_id] if now - t < 60]
    rate_limits[session_id] = recent
    if len(recent) >= MAX_MESSAGES_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Too many messages. Please wait a moment.")
    history = sessions.get(session_id, [])
    if sum(1 for m in history if m["role"] == "user") >= MAX_MESSAGES_PER_SESSION:
        raise HTTPException(
            status_code=429,
            detail="Session limit reached. Start a new conversation, or sign in with your own API key.",
        )


@app.post("/api/chat")
async def chat(
    req: ChatRequest,
    request: Request,
    auth_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
):
    """Streaming chat endpoint. Returns Server-Sent Events with token chunks."""
    cleanup_old_sessions()

    client_info = {
        "ip": request.headers.get("x-forwarded-for", request.client.host if request.client else "unknown"),
        "user_agent": request.headers.get("user-agent", "unknown"),
    }

    using_own_key = False
    chat_client = client
    user = get_current_user(resolve_token(auth_token, authorization))
    if user and req.use_own_key:
        user_key = user_api_keys.get(user["email"].lower())
        if user_key:
            chat_client = anthropic.Anthropic(api_key=user_key)
            using_own_key = True

    if not using_own_key:
        check_cost_limits()

    session_id = req.session_id or str(uuid.uuid4())

    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    if len(req.message) > 2000:
        raise HTTPException(status_code=400, detail="Message too long (max 2000 characters).")

    check_rate_limit(session_id)

    if session_id not in sessions:
        sessions[session_id] = []
    history = sessions[session_id]
    history.append({"role": "user", "content": req.message})

    system_prompt = [{
        "type": "text",
        "text": get_system_prompt() + get_tone_block(),
        "cache_control": {"type": "ephemeral"},
    }]

    async def event_stream():
        full_reply = []
        input_tokens = output_tokens = 0
        try:
            with chat_client.messages.stream(
                model=_current_model_id(),
                max_tokens=1024,
                system=system_prompt,
                messages=history,
            ) as stream:
                for text in stream.text_stream:
                    full_reply.append(text)
                    yield f"data: {json.dumps({'type': 'chunk', 'text': text})}\n\n"
                final = stream.get_final_message()
                input_tokens = final.usage.input_tokens
                output_tokens = final.usage.output_tokens
        except anthropic.APIError as e:
            history.pop()
            yield f"data: {json.dumps({'type': 'error', 'text': _friendly_api_error(e)})}\n\n"
            yield "data: [DONE]\n\n"
            return

        reply = "".join(full_reply)
        history.append({"role": "assistant", "content": reply})
        rate_limits[session_id].append(time.time())

        analytics.record_message(
            session_id=session_id,
            user_message=req.message,
            assistant_reply=reply,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            user_email=user["email"] if user else None,
            using_own_key=using_own_key,
            client_info=client_info,
        )

        remaining = MAX_MESSAGES_PER_SESSION - sum(1 for m in history if m["role"] == "user")
        yield f"data: {json.dumps({'type': 'done', 'session_id': session_id, 'messages_remaining': remaining, 'usage': {'input_tokens': input_tokens, 'output_tokens': output_tokens}})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@app.get("/api/health")
async def health():
    return {"status": "ok", "prompt_length": len(get_system_prompt())}
