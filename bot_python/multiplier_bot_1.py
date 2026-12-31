#!/usr/bin/env python3
"""
Multiplier Bot — Deriv RSI + Momentum (1HZ10V optimizado)
=========================================================

Estrategia: RSI(14) 25/75 + Momentum(3 ticks) ±0.30
TP: 0.40 puntos | SL: 0.65 puntos | Max Hold: 35s

Contratos con multiplicador (leverage): x50, x75, x100, etc.
Sin tiempo de expiración fijo: salida por TP / SL / tiempo / señal.

Modos:
  python3 multiplier_bot.py              # PAPER (sin token, solo señales)
  DERIV_TOKEN=xxx python3 multiplier_bot.py  # DEMO (contratos reales)

Variables de entorno:
  DERIV_TOKEN        Token de API de Deriv (demo). Sin él va en PAPER.
  DERIV_SYMBOL       Símbolo (default: 1HZ10V)
  DERIV_STAKE        Stake por contrato (default: 5.0)
  DERIV_MULTIPLIER   Multiplicador de apalancamiento (default: 75)
  DERIV_DEMO         true|false (default: true)
  DERIV_RSI_PERIOD   RSI period (default: 14)
  DERIV_RSI_OS       RSI oversold (default: 25)
  DERIV_RSI_OB       RSI overbought (default: 75)
  DERIV_MOM_TICKS    Momentum lookback ticks (default: 3)
  DERIV_MOM_THRESH   Momentum threshold (default: 0.30)
  DERIV_TP_POINTS    Take profit en puntos (default: 0.40)
  DERIV_SL_POINTS    Stop loss en puntos (default: 0.65)
  DERIV_MAX_HOLD     Max hold seconds (default: 35)
  DERIV_LOG_LEVEL    INFO | DEBUG | WARNING (default: INFO)
  DERIV_LOG_FILE     Archivo de log (default: multiplier_bot.log)
  DERIV_APP_ID       App ID de Deriv
  DERIV_ACCOUNT_ID   Account ID (para OTP si aplica)
"""

from __future__ import annotations

from bot_python.blob_logger import LocalLogHandler, set_local_handler

import asyncio
import csv
import json
import logging
import math
import os
import signal
import sys
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Deque, List, Optional

try:
    import websockets
except ImportError:
    print("ERROR: falta la librería 'websockets'. Instala con: pip install websockets")
    sys.exit(1)


# ============================================================================
# CONFIGURACIÓN
# ============================================================================
def env_str(name: str, default: str) -> str:
    return os.environ.get(name, default)


def env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def env_bool(name: str, default: bool) -> bool:
    v = os.environ.get(name, "")
    if not v:
        return default
    return v.lower() in ("1", "true", "yes", "on")


CONFIG = {
    "symbol": env_str("DERIV_SYMBOL", "1HZ10V"),
    "stake": env_float("DERIV_STAKE", 5.0),
    "multiplier": env_int("DERIV_MULTIPLIER", 400),
    "demo": env_bool("DERIV_DEMO", True),
    # --- Estrategia RSI + Momentum (mejor backtest 1HZ10V) ---
    "rsi_period": env_int("DERIV_RSI_PERIOD", 14),
    "rsi_os": env_float("DERIV_RSI_OS", 25.0),
    "rsi_ob": env_float("DERIV_RSI_OB", 75.0),
    "mom_ticks": env_int("DERIV_MOM_TICKS", 3),
    "mom_thresh": env_float("DERIV_MOM_THRESH", 0.30),
    "tp_pct": env_float("DERIV_TP_PCT", 0.00005),
    "sl_pct": env_float("DERIV_SL_PCT", 0.000105),
    "max_hold": env_int("DERIV_MAX_HOLD", 35),
    "account_id": env_str("DERIV_ACCOUNT_ID", ""),
    "app_id": env_str("DERIV_APP_ID", ""),
    "log_level": env_str("DERIV_LOG_LEVEL", "INFO"),
    "log_file": env_str("DERIV_LOG_FILE", "multiplier_bot.log"),
    "token": env_str("DERIV_TOKEN", "").strip(),
    # Claves esperadas por main.py / dashboard (este bot no usa HMA/flow)
    "hma_period": 0,
    "flow_period": 0,
    "flow_smooth": 0,
    "flow_threshold": 0.0,
}

WARMUP_TICKS = 40
OTP_BASE = "https://api.derivws.com"
APP_ID = env_str("DERIV_APP_ID", "")
TICK_BUFFER = 500
RECONNECT_BASE_DELAY = 5
MAX_CANDLES = 300
WARMUP_CANDLES = 40

# ============================================================================
# LOGGING (mantiene dashboard / Render / Vercel)
# ============================================================================
def setup_logging() -> logging.Logger:
    logger = logging.getLogger("multiplier_bot")
    logger.setLevel(getattr(logging, CONFIG["log_level"].upper(), logging.INFO))
    logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    try:
        fh = logging.FileHandler(CONFIG["log_file"], encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception as e:
        logger.warning(f"No se pudo abrir archivo de log {CONFIG['log_file']}: {e}")

    # Handler local para el dashboard (lee de /logs de Render)
    try:
        local_handler = LocalLogHandler(max_lines=200)
        local_handler.setFormatter(fmt)
        logger.addHandler(local_handler)
        set_local_handler(local_handler)
        logger.info("LocalLogHandler activo: logs disponibles en /logs de Render")
    except Exception as e:
        logger.warning(f"No se pudo inicializar LocalLogHandler: {e}")

    return logger


log = setup_logging()


# ============================================================================
# INDICADORES — RSI + Momentum
# ============================================================================
def calc_rsi(prices: List[float], period: int = 14) -> float:
    """RSI clásico (Wilder) sobre la lista de precios."""
    if len(prices) < period + 1:
        return 50.0
    deltas = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
    gains = [d if d > 0 else 0.0 for d in deltas[-period:]]
    losses = [-d if d < 0 else 0.0 for d in deltas[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period + 1e-12
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def calc_momentum(prices: List[float], ticks: int = 3) -> float:
    """Cambio de precio en los últimos N ticks."""
    if len(prices) < ticks + 1:
        return 0.0
    return prices[-1] - prices[-(ticks + 1)]


# ============================================================================
# MODELOS DE DATOS
# ============================================================================
@dataclass
class TradeRecord:
    entry_time: str
    exit_time: Optional[str]
    side: str  # CALL / PUT
    entry_price: float
    exit_price: Optional[float]
    stake: float
    multiplier: int
    pnl: Optional[float]
    win: Optional[bool]
    contract_id: Optional[int]
    exit_reason: Optional[str]


@dataclass
class BotState:
    running: bool = True
    position: Optional[str] = None  # "long" / "short" / None
    open_contract_id: Optional[int] = None
    open_entry_price: float = 0.0
    open_entry_time: float = 0.0
    open_side: Optional[str] = None
    stake: float = 0.0
    multiplier: int = 75
    daily_pnl: float = 0.0
    trades: List[TradeRecord] = field(default_factory=list)
    ticks_received: int = 0
    last_tick_time: Optional[str] = None
    last_trade_error_time: float = 0
    last_signal: Optional[dict] = None
    trading_authenticated: bool = False
    balance: float = 0.0
    current_symbol: str = "1HZ10V"


state = BotState()


# ============================================================================
# PERSISTENCIA (CSV de trades)
# ============================================================================
TRADES_CSV = "trades_multiplier.csv"


def save_trade_to_csv(trade: TradeRecord) -> None:
    file_exists = os.path.exists(TRADES_CSV)
    with open(TRADES_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow([
                "entry_time", "exit_time", "side", "entry_price",
                "exit_price", "stake", "multiplier", "pnl", "win",
                "contract_id", "exit_reason",
            ])
        writer.writerow([
            trade.entry_time,
            trade.exit_time or "",
            trade.side,
            f"{trade.entry_price:.4f}",
            f"{trade.exit_price:.4f}" if trade.exit_price is not None else "",
            trade.stake,
            trade.multiplier,
            f"{trade.pnl:.2f}" if trade.pnl is not None else "",
            trade.win if trade.win is not None else "",
            trade.contract_id if trade.contract_id is not None else "",
            trade.exit_reason or "",
        ])


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ============================================================================
# BOT
# ============================================================================
class MultiplierBot:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.token = cfg["token"]
        self.symbol = cfg["symbol"]
        self.stake = float(cfg["stake"])
        state.current_symbol = self.symbol
        self.multiplier = int(cfg["multiplier"])
        self.demo = bool(cfg["demo"])

        # Estrategia RSI + Momentum
        self.rsi_period = int(cfg["rsi_period"])
        self.rsi_os = float(cfg["rsi_os"])
        self.rsi_ob = float(cfg["rsi_ob"])
        self.mom_ticks = int(cfg["mom_ticks"])
        self.mom_thresh = float(cfg["mom_thresh"])
        self.tp_pct = float(cfg["tp_pct"])
        self.sl_pct = float(cfg["sl_pct"])
        self.max_hold = int(cfg["max_hold"])

        self.prices: Deque[float] = deque(maxlen=TICK_BUFFER)
        self.public_ws = None
        self.trading_ws = None
        self.trading_ws_url = None

        # Cooldown y granularidad según símbolo
        if self.symbol.lower().startswith("frx"):
            self.cooldown_seconds = 3600
            self.granularity = 60
        else:
            # Índices sintéticos 1s → cooldown corto
            self.cooldown_seconds = 15
            self.granularity = 60

        self.last_trade_time = 0.0

    def _log(self, level: str, msg: str) -> None:
        getattr(log, level.lower(), log.info)(msg)

    # ------------------------------------------------------------------
    # WebSocket helpers
    # ------------------------------------------------------------------
    async def _send(self, ws, msg: dict) -> dict:
        # Agregar req_id para rastrear la respuesta (convención de Deriv API)
        msg = dict(msg)
        msg.setdefault("req_id", int(time.time() * 1000))
        await ws.send(json.dumps(msg))
        raw = await ws.recv()
        return json.loads(raw)

    async def connect_public(self) -> None:
        # Endpoint público estándar de Deriv Options API
        public_ws_url = "wss://api.derivws.com/trading/v1/options/ws/public"
        self._log("info", f"Conectando a WebSocket público ({public_ws_url})...")
        self.public_ws = await websockets.connect(public_ws_url)
        self._log("info", "WebSocket público conectado")

    async def subscribe_ticks(self) -> None:
        # Preferimos ticks en tiempo real para índices 1s
        req = {
            "ticks": self.symbol,
            "subscribe": 1,
        }
        await self._send(self.public_ws, req)
        self._log("info", f"Suscrito a ticks en tiempo real de {self.symbol}")

    async def connect_trading(self) -> None:
        if not self.token:
            state.trading_authenticated = False
            self._log("warning", "Sin DERIV_TOKEN — modo PAPER (sin operaciones reales)")
            return

        # 1) Obtener URL de trading autenticada vía OTP cuando hay account_id.
        #    La URL devuelta tiene la forma wss://api.derivws.com/trading/v1/options/ws/demo?otp=...
        otp_url = None
        if self.cfg.get("account_id"):
            try:
                otp_url = await asyncio.get_running_loop().run_in_executor(
                    None, self._fetch_otp_url
                )
            except Exception as e:
                self._log("error", f"[AUTH OTP] No se pudo obtener URL OTP: {e}")
                otp_url = None

        if otp_url:
            self._log("info", "Conectando a trading WS con OTP (deriv API v1)...")
            self.trading_ws = await websockets.connect(otp_url)
            self.trading_ws_url = otp_url
            state.trading_authenticated = True
            self._log("info", "[AUTH OK] Sesión autenticada vía OTP")
            await self.fetch_balance()
            return

        # 2) Fallback: authorize clásico (modo demo sin account_id)
        app_id = self.cfg.get("app_id") or APP_ID or "1089"
        trading_ws_url = f"wss://ws.derivws.com/websockets/v3?app_id={app_id}"
        self._log("info", f"Conectando a trading WS ({trading_ws_url})...")
        self.trading_ws = await websockets.connect(trading_ws_url)

        try:
            auth = await self._send(self.trading_ws, {"authorize": self.token})
        except Exception as e:
            self._log("error", f"[AUTH CONNECT ERROR] Falló el handshake de authorize: {e}")
            try:
                await self.trading_ws.close()
            except Exception:
                pass
            self.trading_ws = None
            state.trading_authenticated = False
            return

        # Loguear respuesta sin exponer el token
        authorize_block = auth.get("authorize", {})
        self._log(
            "debug",
            f"[AUTH RESP] msg_type={auth.get('msg_type')} req_id={auth.get('req_id')} "
            f"error={auth.get('error')} loginid={str(authorize_block.get('loginid',''))[:4]}*** "
            f"is_virtual={authorize_block.get('is_virtual')}",
        )
        if auth.get("error") or auth.get("msg_type") != "authorize":
            error = auth.get("error", {}).get("message", "Error de autorización")
            self._log("error", f"[AUTH ERROR] {error}")
            await self.trading_ws.close()
            self.trading_ws = None
            state.trading_authenticated = False
            return

        account = auth.get("authorize", {})
        self._log(
            "info",
            f"[AUTH OK] Cuenta {account.get('loginid', 'demo')} autorizada "
            f"(is_virtual={account.get('is_virtual', False)})",
        )
        self.trading_ws_url = trading_ws_url
        state.trading_authenticated = True
        await self.fetch_balance()

    async def fetch_balance(self) -> None:
        if not self.trading_ws:
            return
        try:
            resp = await self._send(self.trading_ws, {"balance": 1})
            balance_data = resp.get("balance", {})
            if balance_data:
                balance = balance_data.get("balance", 0)
                currency = balance_data.get("currency", "USD")
                state.balance = float(balance)
                self._log("info", f"Saldo de cuenta: {balance} {currency}")
            else:
                self._log("warning", "No se pudo obtener saldo")
        except Exception as e:
            self._log("error", f"Error obteniendo saldo: {e}")

    def reload_config(self) -> None:
        """Recarga la configuración desde config.json (compatible con dashboard)."""
        config_path = os.path.join(os.path.dirname(__file__), '..', '..', 'config.json')
        old_symbol = self.symbol
        try:
            with open(config_path, 'r') as f:
                cfg = json.load(f)
            new_symbol = cfg.get("DERIV_SYMBOL", self.symbol)
        except Exception:
            new_symbol = os.environ.get("DERIV_SYMBOL", self.symbol)
        if new_symbol != old_symbol:
            self.symbol = new_symbol
            state.current_symbol = new_symbol
            self._log("info", f"Símbolo actualizado: {old_symbol} -> {new_symbol}")
            asyncio.create_task(self.resubscribe_symbol())

    async def resubscribe_symbol(self) -> None:
        try:
            if self.public_ws:
                await self.public_ws.close()
            await self.connect_public()
            await self.subscribe_ticks()
            self._log("info", f"Reconectado y suscrito a {self.symbol}")
        except Exception as e:
            self._log("error", f"Error resuscribiendo a {self.symbol}: {e}")

    def _fetch_otp_url(self) -> Optional[str]:
        account_id = self.cfg.get("account_id") or ""
        if not account_id:
            return None
        url = f"{OTP_BASE}/trading/v1/options/accounts/{account_id}/otp"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        app_id = self.cfg.get("app_id") or APP_ID
        if app_id:
            headers["Deriv-App-ID"] = app_id
        req = urllib.request.Request(url, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data.get("data", {}).get("url")
        except Exception as e:
            self._log("error", f"Fallo al obtener OTP: {e}")
            return None

    async def buy_multiplier(self, contract_type: str, barrier: float) -> dict:
        """
        Compra un contrato multiplier siguiendo el patrón de Deriv API:
        1. Enviar proposal para validar contrato y obtener proposal_id
        2. Enviar buy con el proposal_id para ejecutar la orden

        contract_type: 'CALL' / 'PUT'  →  MULTUP / MULTDOWN
        Usa TP/SL en puntos convertidos a valor monetario.
        """
        ct = "MULTUP" if contract_type.upper() in ("CALL", "MULTUP", "UP") else "MULTDOWN"

        price = barrier if barrier > 0 else 1.0
        # TP/SL del limit_order en USD: stake * multiplier * porcentaje del índice
        tp_value = round(self.stake * self.multiplier * self.tp_pct, 2)
        sl_value = round(self.stake * self.multiplier * self.sl_pct, 2)
        # Deriv exige mínimos en limit_order: take_profit >= 0.10 y stop_loss >= 0.21
        tp_value = max(tp_value, 0.10)
        sl_value = max(sl_value, 0.21)
        # Deriv limita el tamaño del limit_order (hasta ~0.98 del stake)
        tp_value = min(tp_value, round(self.stake * 0.90, 2))
        sl_value = min(sl_value, round(self.stake * 0.90, 2))

        # PASO 1: Obtener proposal para validar el contrato
        proposal_req = {
            "proposal": 1,
            "amount": self.stake,
            "basis": "stake",
            "contract_type": ct,
            "currency": "USD",
            "underlying_symbol": self.symbol,
            "multiplier": self.multiplier,
            "limit_order": {
                "take_profit": tp_value,
                "stop_loss": sl_value,
            },
        }
        prop_resp = await self._send(self.trading_ws, proposal_req)

        if "error" in prop_resp:
            self._log("error", f"[PROPOSAL ERROR] {prop_resp.get('error')}")
            state.last_trade_error_time = time.time()
            state.position = None
            return prop_resp

        proposal_id = prop_resp.get("proposal", {}).get("id")
        if not proposal_id:
            self._log("error", f"[PROPOSAL ERROR] No proposal id en respuesta: {prop_resp}")
            state.last_trade_error_time = time.time()
            state.position = None
            return {"error": f"No proposal id en respuesta: {prop_resp}"}

        self._log("info", f"[PROPOSAL] id={proposal_id} type={ct} barrier={barrier:.4f} mult={self.multiplier}x")

        # PASO 2: Comprar usando el proposal_id
        buy_req = {
            "buy": proposal_id,
            "price": self.stake,
        }
        resp = await self._send(self.trading_ws, buy_req)
        self._log("verbose", f"[BUY REQUEST] symbol={self.symbol} ct={ct} stake={self.stake} mult={self.multiplier} "
                         f"tp={tp_value} sl={sl_value} barrier={barrier} proposal_id={proposal_id}")
        return resp

    async def sell_contract(self, contract_id: int) -> dict:
        req = {"sell": contract_id, "price": 0}
        resp = await self._send(self.trading_ws, req)
        return resp

    # ------------------------------------------------------------------
    # Strategy: on_tick  (RSI + Momentum)
    # ------------------------------------------------------------------
    def on_tick(self, price: float) -> None:
        self.prices.append(price)
        state.ticks_received += 1
        state.last_tick_time = now_str()

        if len(self.prices) < WARMUP_TICKS:
            return

        plist = list(self.prices)
        rsi = calc_rsi(plist, self.rsi_period)
        mom = calc_momentum(plist, self.mom_ticks)

        now = now_str()
        now_ts = time.time()

        # ---- Si hay posición abierta, revisar salida (TP / SL / TIME) ----
        if state.position is not None:
            hold_time = now_ts - state.open_entry_time
            if state.position == "long":
                pts = price - state.open_entry_price
                price_move_pct = pts / state.open_entry_price if state.open_entry_price else 0
            else:
                pts = state.open_entry_price - price
                price_move_pct = pts / state.open_entry_price if state.open_entry_price else 0

            tp_hit = price_move_pct >= self.tp_pct
            sl_hit = price_move_pct <= -self.sl_pct
            time_hit = hold_time >= self.max_hold

            if tp_hit:
                exit_reason = "TP"
            elif sl_hit:
                exit_reason = "SL"
            elif time_hit:
                exit_reason = "TIME"
            else:
                return

            side_txt = "LONG" if state.position == "long" else "SHORT"
            self._log("info",
                      f"[{now}] EXIT {side_txt} @ {price:.4f} | {exit_reason} | "
                      f"pts={pts:.3f} hold={hold_time:.0f}s")

            price_move_pct = pts / state.open_entry_price if state.open_entry_price else 0
            pnl = self.stake * self.multiplier * price_move_pct
            win = pnl > 0

            if state.trades:
                t = state.trades[-1]
                t.exit_time = now
                t.exit_price = price
                t.pnl = pnl
                t.win = win
                t.exit_reason = exit_reason
                save_trade_to_csv(t)

            self._log("info",
                      f"  [PAPER PnL] {side_txt} stake={self.stake:.2f} "
                      f"mult={self.multiplier}x pnl={pnl:+.2f} USD "
                      f"({'WIN' if win else 'LOSS'})")

            if state.open_contract_id is not None and self.trading_ws and self.token:
                asyncio.create_task(self._close_contract(state.open_contract_id))
            self._close_position()
            return

        # ---- Sin posición: buscar entrada ----
        if state.position is not None or state.open_contract_id is not None:
            return

        if self.last_trade_time and now_ts - self.last_trade_time < self.cooldown_seconds:
            return

        if state.last_trade_error_time > 0 and now_ts - state.last_trade_error_time < self.cooldown_seconds:
            return

        # Señales RSI + Momentum
        if rsi < self.rsi_os and mom > self.mom_thresh:
            self._signal(now, price, "BUY (CALL)", f"RSI={rsi:.1f}<{self.rsi_os} + Mom={mom:.3f}", "CALL", price)
        elif rsi > self.rsi_ob and mom < -self.mom_thresh:
            self._signal(now, price, "SELL (PUT)", f"RSI={rsi:.1f}>{self.rsi_ob} + Mom={mom:.3f}", "PUT", price)

    def _signal(self, now: str, price: float, action: str, reason: str,
                contract_type: str, barrier: float) -> None:
        state.last_signal = {
            "side": contract_type,
            "entry_price": price,
            "entry_time": now,
            "reason": reason,
            "action": action,
        }
        self._log("info",
                  f"[{now}] {action} @ {price:.4f} | stake={self.stake:.2f} "
                  f"mult={self.multiplier}x | {reason}")

        if contract_type and self.token and self.trading_ws:
            state.last_trade_error_time = time.time()
            asyncio.create_task(self._place_multiplier(action, contract_type, barrier))
        elif contract_type and not self.token:
            self._log("info", "  [PAPER] sin token — no se coloca operación")
            self.last_trade_time = time.time()
            side = "CALL" if contract_type == "CALL" else "PUT"
            state.position = "long" if contract_type == "CALL" else "short"
            state.open_side = side
            state.open_entry_price = price
            state.open_entry_time = time.time()
            state.stake = self.stake
            state.multiplier = self.multiplier
            state.trades.append(TradeRecord(
                entry_time=now, exit_time=None, side=side,
                entry_price=price, exit_price=None, stake=self.stake,
                multiplier=self.multiplier, pnl=None, win=None,
                contract_id=None, exit_reason=None,
            ))
        else:
            self._log("error", "[SIGNAL] Token configurado pero trading_ws no conectado")

    async def _place_multiplier(self, action: str, contract_type: str, barrier: float) -> None:
        try:
            resp = None
            for attempt in range(1, 4):
                resp = await self.buy_multiplier(contract_type, barrier)
                if "error" not in resp and resp.get("buy", {}).get("contract_id"):
                    break
                self._log("warning", f"[TRADE INTENTO {attempt}/3] falló: {resp}")
                if attempt < 3:
                    await asyncio.sleep(3)
            if not resp or "error" in resp or not resp.get("buy", {}).get("contract_id"):
                self._log("error", "[TRADE ERROR] Orden descartada tras 3 intentos")
                state.last_trade_error_time = time.time()
                state.position = None
                return

            buy = resp.get("buy", {})
            contract_id = buy.get("contract_id")
            if not contract_id:
                self._log("error", f"[TRADE ERROR] No contract_id: {resp}")
                state.last_trade_error_time = time.time()
                state.position = None
                return

            state.open_contract_id = contract_id
            side = "CALL" if contract_type == "CALL" else "PUT"
            state.position = "long" if contract_type == "CALL" else "short"
            state.open_side = side
            state.open_entry_price = barrier
            state.open_entry_time = time.time()
            state.stake = self.stake
            state.multiplier = self.multiplier
            state.last_trade_error_time = 0
            self.last_trade_time = time.time()

            state.trades.append(TradeRecord(
                entry_time=now_str(), exit_time=None, side=side,
                entry_price=barrier, exit_price=None, stake=self.stake,
                multiplier=self.multiplier, pnl=None, win=None,
                contract_id=contract_id, exit_reason=None,
            ))
            self._log("info",
                      f"  [TRADE] id={contract_id} type={contract_type} "
                      f"barrier={barrier:.4f} mult={self.multiplier}x "
                      f"tx={buy.get('transaction_id')}")
        except Exception as e:
            self._log("error", f"[TRADE EXCEPTION] {e}")
            state.last_trade_error_time = time.time()
            state.position = None

    async def _close_contract(self, contract_id: int) -> None:
        try:
            resp = await self.sell_contract(contract_id)
            if "error" in resp:
                self._log("error", f"[SELL ERROR] id={contract_id}: {resp['error']}")
            else:
                sell = resp.get("sell", {})
                sell_price = sell.get("sell_price")
                profit = sell.get("profit")
                self._log("info",
                          f"  [CONTRATO CERRADO] id={contract_id} "
                          f"sell_price={sell_price} profit={profit}")
                if profit is not None:
                    state.daily_pnl += float(profit)
                    if state.trades:
                        state.trades[-1].exit_price = float(sell_price) if sell_price else None
                        state.trades[-1].pnl = float(profit)
                        state.trades[-1].win = float(profit) > 0
                        state.trades[-1].exit_time = now_str()
                        save_trade_to_csv(state.trades[-1])
        except Exception as e:
            self._log("error", f"[SELL EXCEPTION] id={contract_id}: {e}")

    async def _load_initial_history(self) -> None:
        """Carga historial de ticks para calentar RSI."""
        req = {
            "ticks_history": self.symbol,
            "adjust_start_time": 1,
            "end": "latest",
            "start": 1,
            "style": "ticks",
            "count": WARMUP_TICKS,
        }
        try:
            resp = await self._send(self.public_ws, req)
            history = resp.get("history", {})
            prices = history.get("prices", [])
            for p in prices:
                self.prices.append(float(p))
            self._log("info", f"Historial inicial cargado: {len(prices)} ticks (warmup RSI)")
        except Exception as e:
            self._log("warning", f"No se pudo cargar historial inicial: {e}")

    def _close_position(self) -> None:
        state.position = None
        state.open_contract_id = None
        state.open_entry_price = 0.0
        state.open_entry_time = 0.0
        state.open_side = None

    # ------------------------------------------------------------------
    # Main loop with reconnection
    # ------------------------------------------------------------------
    async def run(self) -> None:
        reconnect_delay = RECONNECT_BASE_DELAY
        while state.running:
            try:
                await self.connect_public()
                await self.subscribe_ticks()
                await self._load_initial_history()
                await self.connect_trading()
                reconnect_delay = RECONNECT_BASE_DELAY

                while state.running:
                    try:
                        raw = await asyncio.wait_for(self.public_ws.recv(), timeout=30)
                    except asyncio.TimeoutError:
                        continue
                    msg = json.loads(raw)

                    if msg.get("msg_type") == "tick":
                        tick = msg.get("tick", {})
                        price = float(tick.get("quote"))
                        self.on_tick(price)
                    elif msg.get("msg_type") == "ohlc":
                        candle = msg.get("ohlc", {})
                        price = float(candle.get("close"))
                        self.on_tick(price)
                    elif msg.get("msg_type") == "error":
                        self._log("error", f"[public] {msg['error']}")
            except asyncio.CancelledError:
                break
            except Exception as e:
                self._log("error", f"Conexión perdida: {e}. Reconectando en {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, 60)

        if self.public_ws:
            await self.public_ws.close()
        if self.trading_ws:
            await self.trading_ws.close()
        self._log("info", "Bot detenido")


# ============================================================================
# ENTRY POINT
# ============================================================================
def main() -> None:
    print("=" * 60)
    print("Multiplier Bot — Deriv RSI + Momentum (1HZ10V)")
    print("=" * 60)
    print(f"Símbolo       : {CONFIG['symbol']}")
    print(f"Stake         : {CONFIG['stake']} USD")
    print(f"Multiplier    : x{CONFIG['multiplier']}")
    print(f"RSI           : {CONFIG['rsi_period']} | OS={CONFIG['rsi_os']} OB={CONFIG['rsi_ob']}")
    print(f"Momentum      : {CONFIG['mom_ticks']} ticks | thresh={CONFIG['mom_thresh']}")
    print(f"TP / SL       : {CONFIG['tp_points']} / {CONFIG['sl_points']} puntos")
    print(f"Max Hold      : {CONFIG['max_hold']}s")
    print(f"Demo          : {CONFIG['demo']}")
    print(f"Token         : {'configurado' if CONFIG['token'] else 'NO (PAPER mode)'}")
    print(f"Log archivo   : {CONFIG['log_file']}")
    print("=" * 60)

    if not CONFIG["token"]:
        print("\nAVISO: Ejecutando en MODO PAPER (solo señales, sin operaciones reales).")
        print("Para operar en demo, exporta DERIV_TOKEN antes de iniciar.\n")

    bot = MultiplierBot(CONFIG)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def handle_signal(sig):
        log.info(f"Señal {sig.name} recibida — deteniendo bot...")
        state.running = False

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_signal, sig)
        except NotImplementedError:
            pass

    try:
        loop.run_until_complete(bot.run())
    except KeyboardInterrupt:
        state.running = False
        log.info("\nInterrumpido por usuario")
    finally:
        if state.trades:
            wins = [t for t in state.trades if t.win]
            losses = [t for t in state.trades if t.win is False]
            total_pnl = sum((t.pnl or 0) for t in state.trades)
            log.info("=" * 60)
            log.info("RESUMEN DE SESIÓN")
            log.info(f"  Trades totales : {len(state.trades)}")
            log.info(f"  Ganadores      : {len(wins)}")
            log.info(f"  Perdedores     : {len(losses)}")
            log.info(f"  PnL total      : {total_pnl:.2f} USD")
            log.info(f"  Ticks recibidos: {state.ticks_received}")
            log.info("=" * 60)
        loop.close()


if __name__ == "__main__":
    main()
