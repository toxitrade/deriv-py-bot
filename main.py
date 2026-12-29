#!/usr/bin/env python3
"""FastAPI wrapper for the Deriv trading bots."""

import asyncio
import json
import logging
import math
import os
import sys
import threading
import urllib.request
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot_python.blob_logger import LocalLogHandler, get_local_handler
from bot_python.binary import HMAFlowBot, state as binary_state
from bot_python.multiplier_bot import MultiplierBot, state as multiplier_state

CONFIG_FILE = "config.json"


def _sanitize(value: Any) -> Any:
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def _load_persistent_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}


def _save_persistent_config(config: dict) -> None:
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as handle:
            json.dump(config, handle, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(f"No se pudo guardar config.json: {exc}")


PERSISTENT_CONFIG = _load_persistent_config()


def _get_env(name: str, default: str) -> str:
    if name in PERSISTENT_CONFIG and PERSISTENT_CONFIG[name] not in (None, ""):
        return str(PERSISTENT_CONFIG[name])
    value = os.environ.get(name)
    return value if value not in (None, "") else default


BOT_MODE = _get_env("DERIV_BOT_MODE", "binary").lower()
_bot: Optional[Any] = None
_bot_thread: Optional[threading.Thread] = None
_bot_running = False


def _build_config() -> dict:
    mode = _get_env("DERIV_BOT_MODE", "binary").lower()
    common = {
        "symbol": _get_env("DERIV_SYMBOL", "1HZ50V"),
        "stake": float(_get_env("DERIV_STAKE", "10.0")),
        "demo": True,
        "hma_period": int(_get_env("DERIV_HMA_PERIOD", "10")),
        "flow_period": int(_get_env("DERIV_FLOW_PERIOD", "10")),
        "flow_smooth": int(_get_env("DERIV_FLOW_SMOOTH", "5")),
        "flow_threshold": float(_get_env("DERIV_FLOW_THRESHOLD", "0.2")),
        "account_id": _get_env("DERIV_ACCOUNT_ID", ""),
        "app_id": _get_env("DERIV_APP_ID", ""),
        "log_level": _get_env("DERIV_LOG_LEVEL", "INFO"),
        "log_file": _get_env("DERIV_LOG_FILE", "multiplier_bot.log" if mode == "multiplier" else "bot_1hz50v.log"),
        "token": _get_env("DERIV_TOKEN", ""),
    }
    if mode == "multiplier":
        common.update({
            "multiplier": int(_get_env("DERIV_MULTIPLIER", "500")),
            "tp_pct": float(_get_env("DERIV_TP_PCT", "0.008")),
            "sl_pct": float(_get_env("DERIV_SL_PCT", "0.001")),
        })
    else:
        common.update({
            "duration": int(_get_env("DERIV_DURATION", "1")),
            "duration_unit": _get_env("DERIV_DURATION_UNIT", "m"),
            "martingale_multiplier": float(_get_env("DERIV_MARTINGALE_MULT", "2.0")),
            "max_martingale_steps": int(_get_env("DERIV_MAX_MARTINGALE_STEPS", "5")),
            "max_stake": float(_get_env("DERIV_MAX_STAKE", "100.0")),
            "cooldown_seconds": int(_get_env("DERIV_COOLDOWN_SECONDS", "30")),
        })
    return common


def _get_state():
    return multiplier_state if BOT_MODE == "multiplier" else binary_state


def _now_string() -> str:
    state = _get_state()
    return getattr(state, "now_str", lambda: __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S"))()


async def _run_bot_loop() -> None:
    global _bot, _bot_running
    config = _build_config()
    state = _get_state()

    if BOT_MODE == "multiplier":
        _bot = MultiplierBot(config)
    else:
        _bot = HMAFlowBot(config)

    now = getattr(state, "session_start_time", None)
    if now is None:
        try:
            module = sys.modules[_bot.__class__.__module__]
            now = module.now_str()
        except Exception:
            now = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state.session_start_time = now

    _bot_running = True
    try:
        while _bot_running:
            try:
                await _bot.run()
                if _bot_running:
                    await asyncio.sleep(2)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                print(f"[BOT] Error en run(): {exc}. Reiniciando en 5s...")
                await asyncio.sleep(5)
    finally:
        _bot_running = False


def _run_bot_loop_sync() -> None:
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(_run_bot_loop())
    finally:
        loop.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bot_running
    yield
    _bot_running = False
    if _bot_thread is not None and _bot_thread.is_alive():
        _bot_thread.join(timeout=10)


app = FastAPI(title="Deriv Trading Bot", version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://deriv-py-bot.vercel.app", "https://deriv-py-bot.onrender.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"service": "Deriv Trading Bot", "mode": BOT_MODE, "running": _bot_running}


@app.get("/health")
async def health():
    return {"status": "ok", "running": _bot_running, "mode": BOT_MODE}


@app.get("/config")
async def get_config():
    config = _build_config()
    return {
        "mode": BOT_MODE,
        "symbol": config["symbol"],
        "stake": config["stake"],
        "demo": config["demo"],
        "account_id": config["account_id"],
        "app_id": config["app_id"],
        "hma_period": config["hma_period"],
        "flow_period": config["flow_period"],
        "flow_smooth": config["flow_smooth"],
        "flow_threshold": config["flow_threshold"],
        "duration": config.get("duration"),
        "duration_unit": config.get("duration_unit"),
        "martingale_multiplier": config.get("martingale_multiplier"),
        "max_martingale_steps": config.get("max_martingale_steps"),
        "multiplier": config.get("multiplier"),
        "tp_pct": config.get("tp_pct"),
        "sl_pct": config.get("sl_pct"),
        "log_level": config["log_level"],
        "log_file": config["log_file"],
        "token_configured": bool(config["token"]),
    }


@app.post("/config")
async def set_config(updates: dict):
    global BOT_MODE
    key_map = {
        "mode": "DERIV_BOT_MODE", "symbol": "DERIV_SYMBOL", "stake": "DERIV_STAKE",
        "account_id": "DERIV_ACCOUNT_ID", "app_id": "DERIV_APP_ID",
        "hma_period": "DERIV_HMA_PERIOD", "flow_period": "DERIV_FLOW_PERIOD",
        "flow_smooth": "DERIV_FLOW_SMOOTH", "flow_threshold": "DERIV_FLOW_THRESHOLD",
        "duration": "DERIV_DURATION", "duration_unit": "DERIV_DURATION_UNIT",
        "martingale_multiplier": "DERIV_MARTINGALE_MULT",
        "max_martingale_steps": "DERIV_MAX_MARTINGALE_STEPS",
        "multiplier": "DERIV_MULTIPLIER", "tp_pct": "DERIV_TP_PCT", "sl_pct": "DERIV_SL_PCT",
    }
    for key, value in updates.items():
        if key in key_map:
            PERSISTENT_CONFIG[key_map[key]] = value
    _save_persistent_config(PERSISTENT_CONFIG)
    BOT_MODE = str(PERSISTENT_CONFIG.get("DERIV_BOT_MODE", BOT_MODE)).lower()
    return {"status": "saved", "mode": BOT_MODE, "config": await get_config()}


@app.get("/status")
async def status():
    state = _get_state()
    if not _bot_running:
        return {"running": False, "message": "Bot no iniciado", "mode": BOT_MODE}

    trades = []
    for trade in getattr(state, "trades", [])[-20:]:
        trades.append({
            "entry_time": getattr(trade, "entry_time", None),
            "exit_time": getattr(trade, "exit_time", None),
            "side": getattr(trade, "side", None),
            "entry_price": getattr(trade, "entry_price", None),
            "exit_price": getattr(trade, "exit_price", None),
            "stake": getattr(trade, "stake", None),
            "pnl": getattr(trade, "pnl", None),
            "win": getattr(trade, "win", None),
            "contract_id": getattr(trade, "contract_id", None),
            "symbol": getattr(trade, "symbol", None),
        })

    response = {
        "running": _bot_running,
        "mode": BOT_MODE,
        "symbol": getattr(state, "current_symbol", ""),
        "position": getattr(state, "position", None),
        "open_side": getattr(state, "open_side", None),
        "open_entry_price": getattr(state, "open_entry_price", None),
        "last_signal": getattr(state, "last_signal", None),
        "trading_authenticated": getattr(state, "trading_authenticated", False),
        "trades_today": getattr(state, "trades_today", 0),
        "ticks_received": getattr(state, "ticks_received", 0),
        "balance": getattr(state, "balance", 0),
        "daily_pnl": getattr(state, "daily_pnl", 0),
        "session_start_balance": getattr(state, "session_start_balance", None),
        "session_start_time": getattr(state, "session_start_time", None),
        "last_price": _sanitize(getattr(state, "last_price", None)),
        "last_hma": _sanitize(getattr(state, "last_hma", None)),
        "last_flow": _sanitize(getattr(state, "last_flow", None)),
        "last_direction": getattr(state, "last_direction", None),
        "trades": trades,
    }
    if BOT_MODE == "binary":
        response["martingale_step"] = getattr(state, "martingale_step", 0)
    else:
        response["multiplier"] = getattr(state, "multiplier", 0)
    return response


@app.get("/signals")
async def signals():
    state = _get_state()
    last_signal = getattr(state, "last_signal", None)
    if isinstance(last_signal, dict):
        return {
            "signal": str(last_signal.get("side", "")).lower(),
            "side": last_signal.get("side", ""),
            "symbol": getattr(state, "current_symbol", ""),
            "entry_price": last_signal.get("entry_price"),
            "entry_time": last_signal.get("entry_time"),
            "reason": last_signal.get("reason"),
            "position": getattr(state, "position", None),
            "mode": BOT_MODE,
        }
    if not getattr(state, "trades", []):
        return {"signal": None, "message": "Sin trades aún", "mode": BOT_MODE}
    trade = state.trades[-1]
    return {
        "signal": getattr(trade, "side", "").lower(),
        "side": getattr(trade, "side", ""),
        "symbol": getattr(state, "current_symbol", ""),
        "entry_price": getattr(trade, "entry_price", None),
        "entry_time": getattr(trade, "entry_time", None),
        "position": getattr(state, "position", None),
        "mode": BOT_MODE,
    }


@app.post("/start")
async def start_bot():
    global _bot_thread, _bot_running
    if _bot_running:
        return {"status": "already_running", "mode": BOT_MODE}
    state = _get_state()
    state.running = True
    state.position = None
    state.open_contract_id = None
    state.last_trade_error_time = 0
    _bot_thread = threading.Thread(target=_run_bot_loop_sync, daemon=True)
    _bot_thread.start()
    return {"status": "started", "mode": BOT_MODE, "trade_mode": "DEMO"}


@app.post("/stop")
async def stop_bot():
    global _bot_thread, _bot_running
    _bot_running = False
    state = _get_state()
    state.running = False
    if _bot_thread and _bot_thread.is_alive():
        _bot_thread.join(timeout=10)
    _bot_thread = None
    return {"status": "stopped", "mode": BOT_MODE}


@app.get("/logs")
async def logs(lines: int = 50):
    # Prioridad: logs en memoria del LocalLogHandler (captura stdout del bot en Render)
    handler = get_local_handler()
    if handler is not None:
        mem_lines = handler.get_lines()
        tail = mem_lines[-lines:] if lines > 0 else mem_lines
        return {"log_file": "memory (LocalLogHandler)", "lines": len(tail), "logs": "\n".join(tail)}

    # Fallback: leer archivo de log del disco
    log_file = _build_config().get("log_file", "bot_1hz50v.log")
    try:
        with open(log_file, "r", encoding="utf-8") as handle:
            all_lines = handle.readlines()
        tail = all_lines[-lines:] if lines > 0 else all_lines
        return {"log_file": log_file, "lines": len(tail), "logs": "".join(tail)}
    except FileNotFoundError:
        return {"log_file": log_file, "lines": 0, "logs": "Archivo de log no encontrado aún"}
    except OSError as exc:
        return {"log_file": log_file, "lines": 0, "logs": f"Error leyendo log: {exc}"}


@app.post("/trades")
async def add_trade(trade: dict):
    state = _get_state()
    if not _bot_running:
        return {"error": "Bot no iniciado"}
    if not hasattr(state, "trades"):
        state.trades = []
    state.trades.append(trade)
    # Mantener solo los últimos 50
    if len(state.trades) > 50:
        state.trades = state.trades[-50:]
    return {"success": True, "count": len(state.trades)}


@app.get("/trades")
async def list_trades():
    state = _get_state()
    if not hasattr(state, "trades"):
        state.trades = []
    trades_out = []
    for t in state.trades[-20:]:
        if isinstance(t, dict):
            trades_out.append(t)
        else:
            trades_out.append({
                "entry_time": getattr(t, "entry_time", None),
                "exit_time": getattr(t, "exit_time", None),
                "side": getattr(t, "side", None),
                "entry_price": getattr(t, "entry_price", None),
                "exit_price": getattr(t, "exit_price", None),
                "stake": getattr(t, "stake", None),
                "pnl": getattr(t, "pnl", None),
                "win": getattr(t, "win", None),
                "contract_id": getattr(t, "contract_id", None),
                "symbol": getattr(t, "symbol", None),
            })
    return {"trades": trades_out, "count": len(trades_out)}


@app.delete("/trades")
async def clear_trades():
    state = _get_state()
    state.trades = []
    return {"success": True, "count": 0}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
