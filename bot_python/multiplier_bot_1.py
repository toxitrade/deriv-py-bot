#!/usr/bin/env python3
"""
Deriv Multiplier Bot — RSI + Momentum (1HZ10V optimizado)
=========================================================
- Base: versión con RpcSocket, reconcile y confirm_closed
- WS: wss://ws.derivws.com/websockets/v3 (authorize) + OTP opcional
- Compra en 2 pasos: proposal → buy
- TP 0.80 pts / SL 1.50 pts (cumple mínimos Deriv)
- Multiplier x400 | Stake $5
- MAX_HOLD 150s solo si el trade está en ganancia (no corta pérdidas por tiempo)
- Cierres confirmados y recuperación de posiciones

Dependencias: pip install websockets

Variables de entorno:
  DERIV_TOKEN, DERIV_APP_ID, DERIV_ACCOUNT_ID, DERIV_DEMO,
  DERIV_SYMBOL, DERIV_STAKE, DERIV_MULTIPLIER,
  DERIV_RSI_PERIOD, DERIV_RSI_OS, DERIV_RSI_OB,
  DERIV_MOM_TICKS, DERIV_MOM_THRESH,
  DERIV_TP_POINTS, DERIV_SL_POINTS, DERIV_MAX_HOLD,
  DERIV_LOG_LEVEL, DERIV_LOG_FILE
"""
from __future__ import annotations

import asyncio
import csv
import json
import logging
import os
import signal
import time
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import websockets

try:
    from bot_python.blob_logger import LocalLogHandler, set_local_handler
except ImportError:
    LocalLogHandler = None
    set_local_handler = None


# =============================================================================
# CONFIG
# =============================================================================
def env_float(k, default):
    try:
        return float(os.getenv(k, default))
    except (ValueError, TypeError):
        return default


def env_int(k, default):
    try:
        return int(os.getenv(k, default))
    except (ValueError, TypeError):
        return default


def env_bool(k, default):
    return os.getenv(k, str(default)).lower() in ("true", "1", "yes", "on")


CONFIG = {
    "symbol": os.getenv("DERIV_SYMBOL", "1HZ10V"),
    "stake": env_float("DERIV_STAKE", 5.0),
    "multiplier": env_int("DERIV_MULTIPLIER", 400),
    "demo": env_bool("DERIV_DEMO", True),
    "rsi_period": env_int("DERIV_RSI_PERIOD", 14),
    "rsi_os": env_float("DERIV_RSI_OS", 25.0),
    "rsi_ob": env_float("DERIV_RSI_OB", 75.0),
    "mom_ticks": env_int("DERIV_MOM_TICKS", 3),
    "mom_thresh": env_float("DERIV_MOM_THRESH", 0.30),
    # Backtest recomendado (Opción B)
    "tp_points": env_float("DERIV_TP_POINTS", 0.80),
    "sl_points": env_float("DERIV_SL_POINTS", 1.50),
    # 150s solo cierra por tiempo si el trade está en ganancia
    "max_hold": env_int("DERIV_MAX_HOLD", 150),
    "account_id": os.getenv("DERIV_ACCOUNT_ID", "").strip(),
    "app_id": os.getenv("DERIV_APP_ID", "1089").strip() or "1089",
    "token": os.getenv("DERIV_TOKEN", "").strip(),
    "log_level": os.getenv("DERIV_LOG_LEVEL", "INFO"),
    "log_file": os.getenv("DERIV_LOG_FILE", "multiplier_bot.log"),
}

# =============================================================================
# LOGGING (dashboard / Render / Vercel)
# =============================================================================
log = logging.getLogger("multiplier_bot")
log.setLevel(getattr(logging, CONFIG["log_level"].upper(), logging.INFO))
fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s", "%Y-%m-%d %H:%M:%S")
sh = logging.StreamHandler()
sh.setFormatter(fmt)
log.addHandler(sh)
try:
    fh = logging.FileHandler(CONFIG["log_file"], encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)
except OSError as exc:
    log.warning("Log de archivo no disponible: %s", exc)
if LocalLogHandler:
    try:
        lh = LocalLogHandler(max_lines=200)
        lh.setFormatter(fmt)
        log.addHandler(lh)
        set_local_handler(lh)
    except Exception as exc:
        log.warning("Log dashboard no disponible: %s", exc)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =============================================================================
# INDICADORES
# =============================================================================
def calc_rsi(prices, period=14) -> float:
    if len(prices) < period + 1:
        return 50.0
    changes = [prices[i] - prices[i - 1] for i in range(len(prices) - period, len(prices))]
    gains = sum(max(x, 0.0) for x in changes) / period
    losses = sum(max(-x, 0.0) for x in changes) / period
    if losses == 0 and gains:
        return 100.0
    if losses == 0:
        return 50.0
    return 100.0 - 100.0 / (1.0 + gains / losses)


def calc_momentum(prices, ticks=3) -> float:
    if len(prices) <= ticks:
        return 0.0
    return prices[-1] - prices[-ticks - 1]


# =============================================================================
# MODELOS
# =============================================================================
@dataclass
class TradeRecord:
    entry_time: str
    exit_time: Optional[str]
    side: str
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
    position: Optional[str] = None  # "long" | "short"
    open_contract_id: Optional[int] = None
    open_entry_price: float = 0.0
    open_entry_time: float = 0.0
    open_side: Optional[str] = None
    stake: float = 0.0
    multiplier: int = 400
    daily_pnl: float = 0.0
    trades: list = field(default_factory=list)
    ticks_received: int = 0
    last_tick_time: Optional[str] = None
    last_trade_error_time: float = 0.0
    last_signal: Optional[dict] = None
    trading_authenticated: bool = False
    balance: float = 0.0
    current_symbol: str = "1HZ10V"


state = BotState()
TRADES_CSV = "trades_multiplier.csv"


def save_trade_to_csv(t: TradeRecord) -> None:
    exists = Path(TRADES_CSV).exists()
    with open(TRADES_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not exists:
            w.writerow(
                [
                    "entry_time",
                    "exit_time",
                    "side",
                    "entry_price",
                    "exit_price",
                    "stake",
                    "multiplier",
                    "pnl",
                    "win",
                    "contract_id",
                    "exit_reason",
                ]
            )
        w.writerow(
            [
                t.entry_time,
                t.exit_time or "",
                t.side,
                t.entry_price,
                t.exit_price if t.exit_price is not None else "",
                t.stake,
                t.multiplier,
                t.pnl if t.pnl is not None else "",
                t.win if t.win is not None else "",
                t.contract_id or "",
                t.exit_reason or "",
            ]
        )


# =============================================================================
# RPC SOCKET (req_id correlacionado)
# =============================================================================
class RpcSocket:
    """Un único receptor; correlaciona respuestas por req_id."""

    def __init__(self, ws):
        self.ws = ws
        self.pending = {}
        self.next_id = 0
        self.reader = asyncio.create_task(self._reader())

    async def _reader(self):
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                rid = msg.get("req_id")
                fut = self.pending.get(rid)
                if fut and not fut.done():
                    fut.set_result(msg)
                elif msg.get("error"):
                    log.error("WS mensaje no solicitado: %s", msg["error"])
        except Exception as exc:
            log.error("Lector trading desconectado: %s", exc)
        finally:
            for fut in self.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError("Trading WS desconectado"))
            self.pending.clear()

    async def request(self, payload: dict, timeout: float = 15):
        if self.reader.done():
            raise ConnectionError("Trading WS no disponible")
        self.next_id += 1
        rid = self.next_id
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        try:
            await self.ws.send(json.dumps({**payload, "req_id": rid}))
            return await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(rid, None)

    async def close(self):
        await self.ws.close()
        self.reader.cancel()
        await asyncio.gather(self.reader, return_exceptions=True)


# =============================================================================
# BOT
# =============================================================================
class MultiplierBot:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.symbol = cfg["symbol"]
        self.stake = cfg["stake"]
        self.multiplier = cfg["multiplier"]
        self.token = cfg["token"]
        self.demo = cfg["demo"]
        self.rsi_period = cfg["rsi_period"]
        self.rsi_os = cfg["rsi_os"]
        self.rsi_ob = cfg["rsi_ob"]
        self.mom_ticks = cfg["mom_ticks"]
        self.mom_thresh = cfg["mom_thresh"]
        self.tp_points = cfg["tp_points"]
        self.sl_points = cfg["sl_points"]
        self.max_hold = cfg["max_hold"]  # 150s; solo cierra si PnL > 0
        self.prices: deque = deque(maxlen=500)
        self.public_ws = None
        self.trading: Optional[RpcSocket] = None
        self.trade_task = None
        self.close_task = None
        self.last_trade_time = 0.0
        self.cooldown_seconds = 3600 if self.symbol.lower().startswith("frx") else 15
        self.unresolved = False
        state.current_symbol = self.symbol

    # ------------------------------------------------------------------
    # Conexión trading: v3 authorize (+ OTP opcional si hay account_id)
    # ------------------------------------------------------------------
    def _otp_sync(self) -> Optional[str]:
        """Obtiene URL OTP si DERIV_ACCOUNT_ID está configurado. Opcional."""
        if not self.cfg["account_id"]:
            return None
        headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
        }
        if self.cfg["app_id"]:
            headers["Deriv-App-ID"] = self.cfg["app_id"]
        url = (
            "https://api.derivws.com/trading/v1/options/accounts/"
            + self.cfg["account_id"]
            + "/otp"
        )
        req = urllib.request.Request(url, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.load(resp)
            ws_url = result.get("data", {}).get("url")
            if ws_url and ws_url.startswith("wss://"):
                return ws_url
        except Exception as exc:
            log.warning("OTP no disponible (%s); se usa authorize v3", exc)
        return None

    async def connect_trading(self):
        state.trading_authenticated = False
        if not self.token:
            log.info("Modo PAPER, sin DERIV_TOKEN")
            return

        app_id = self.cfg["app_id"] or "1089"
        # 1) Intentar OTP si hay account_id
        otp_url = await asyncio.to_thread(self._otp_sync)
        if otp_url:
            log.info("Conectando trading vía OTP...")
            ws = await websockets.connect(otp_url, ping_interval=20, ping_timeout=20)
            self.trading = RpcSocket(ws)
            state.trading_authenticated = True
            log.info("[AUTH OK] Trading WS conectado mediante OTP")
        else:
            # 2) Flujo estándar v3 + authorize
            url = f"wss://ws.derivws.com/websockets/v3?app_id={app_id}"
            log.info("Conectando trading WS v3 %s", url)
            ws = await websockets.connect(url, ping_interval=20, ping_timeout=20)
            self.trading = RpcSocket(ws)
            auth = await self.trading.request({"authorize": self.token})
            if auth.get("error") or auth.get("msg_type") != "authorize":
                err = auth.get("error", {}).get("message", auth)
                log.error("[AUTH ERROR] %s", err)
                await self.trading.close()
                self.trading = None
                state.trading_authenticated = False
                return
            account = auth.get("authorize", {})
            log.info(
                "[AUTH OK] Cuenta %s (virtual=%s)",
                account.get("loginid", "?"),
                account.get("is_virtual", False),
            )
            state.trading_authenticated = True

        # Balance + reconciliación
        try:
            balance = await self.trading.request({"balance": 1})
            if "balance" in balance:
                state.balance = float(balance["balance"].get("balance", 0))
                log.info(
                    "Saldo: %.2f %s",
                    state.balance,
                    balance["balance"].get("currency", "USD"),
                )
        except Exception as exc:
            log.warning("No se pudo obtener saldo: %s", exc)
        await self.reconcile()

    async def reconcile(self):
        if not self.trading:
            return
        try:
            resp = await self.trading.request({"portfolio": 1})
        except Exception as exc:
            log.error("Portfolio falló: %s", exc)
            return
        if resp.get("error"):
            log.error("Portfolio: %s", resp["error"])
            return
        contracts = resp.get("portfolio", {}).get("contracts", [])
        multipliers = [
            c
            for c in contracts
            if str(c.get("contract_type", "")).upper() in ("MULTUP", "MULTDOWN")
        ]
        if len(multipliers) > 1:
            self.unresolved = True
            log.error(
                "Hay %d multipliers abiertos; detener entradas y revisar manualmente",
                len(multipliers),
            )
            return
        if multipliers:
            c = multipliers[0]
            cid = int(c["contract_id"])
            if state.open_contract_id not in (None, cid):
                self.unresolved = True
                log.error(
                    "Contrato local %s distinto de remoto %s",
                    state.open_contract_id,
                    cid,
                )
                return
            state.open_contract_id = cid
            ct = str(c.get("contract_type", "")).upper()
            state.position = "long" if ct == "MULTUP" else "short"
            state.open_side = "CALL" if ct == "MULTUP" else "PUT"
            state.open_entry_price = float(
                c.get("entry_spot")
                or c.get("purchase_spot")
                or state.open_entry_price
                or 0
            )
            state.open_entry_time = float(
                c.get("purchase_time") or state.open_entry_time or time.time()
            )
            self.unresolved = False
            log.warning("Posición recuperada: id=%s tipo=%s", cid, ct)
        elif state.open_contract_id is not None:
            await self.confirm_closed(state.open_contract_id, "RECONCILIATION")
        else:
            self.unresolved = False

    async def confirm_closed(self, cid: int, reason: str) -> bool:
        if not self.trading:
            return False
        try:
            resp = await self.trading.request(
                {"proposal_open_contract": 1, "contract_id": cid}
            )
        except Exception as exc:
            log.error("No se pudo verificar contrato %s: %s", cid, exc)
            return False
        if resp.get("error"):
            log.error("No se pudo verificar contrato %s: %s", cid, resp["error"])
            return False
        c = resp.get("proposal_open_contract", {})
        if not c:
            return False
        is_closed = (
            c.get("is_sold")
            or c.get("is_expired")
            or str(c.get("status", "")).lower() in ("sold", "won", "lost")
        )
        if not is_closed:
            log.warning("Contrato %s sigue abierto o sin confirmación", cid)
            return False

        profit = c.get("profit")
        exit_spot = c.get("exit_spot")
        record = next((t for t in reversed(state.trades) if t.contract_id == cid), None)
        if record is None:
            record = TradeRecord(
                now_str(),
                None,
                state.open_side or "?",
                state.open_entry_price,
                None,
                self.stake,
                self.multiplier,
                None,
                None,
                cid,
                None,
            )
            state.trades.append(record)
        if record.exit_time is None:
            record.exit_time = now_str()
            record.exit_price = float(exit_spot) if exit_spot is not None else None
            record.pnl = float(profit) if profit is not None else None
            record.win = record.pnl > 0 if record.pnl is not None else None
            record.exit_reason = reason
            save_trade_to_csv(record)
            if record.pnl is not None:
                state.daily_pnl += record.pnl
        log.info(
            "[CIERRE CONFIRMADO] id=%s pnl=%s motivo=%s", cid, record.pnl, reason
        )
        if state.open_contract_id == cid:
            state.position = None
            state.open_contract_id = None
            state.open_entry_price = 0.0
            state.open_entry_time = 0.0
            state.open_side = None
        self.unresolved = False
        return True

    async def close_contract(self, cid: int, reason: str):
        if not self.trading or not state.trading_authenticated:
            log.error("Sin conexión trading para cerrar %s", cid)
            self.unresolved = True
            return
        try:
            # Puede haber cerrado ya por limit_order nativo
            if await self.confirm_closed(cid, reason):
                return
            resp = await self.trading.request({"sell": cid, "price": 0})
            if resp.get("error"):
                log.error("[SELL ERROR] id=%s %s", cid, resp["error"])
            elif "sell" in resp:
                log.info("[SELL RESPUESTA] id=%s %s", cid, resp["sell"])
            else:
                log.error("[SELL INDETERMINADO] id=%s %s", cid, resp)
            for _ in range(3):
                if await self.confirm_closed(cid, reason):
                    return
                await asyncio.sleep(2)
            self.unresolved = True
            log.error("Cierre %s no confirmado. Entradas bloqueadas.", cid)
        except Exception as exc:
            self.unresolved = True
            log.error("Cierre %s incierto: %s", cid, exc)

    # ------------------------------------------------------------------
    # Compra en 2 pasos: proposal → buy
    # ------------------------------------------------------------------
    def _limit_order_values(self, price: float) -> tuple[float, float]:
        """Convierte puntos a USD para limit_order (mínimos Deriv: TP≥0.10, SL≥0.21)."""
        p = max(price, 1e-6)
        tp_usd = round(self.stake * self.multiplier * (self.tp_points / p), 2)
        sl_usd = round(self.stake * self.multiplier * (self.sl_points / p), 2)
        # Forzar mínimos de Deriv
        tp_usd = max(tp_usd, 0.10)
        sl_usd = max(sl_usd, 0.21)
        return tp_usd, sl_usd

    async def proposal_multiplier(self, side: str, price: float) -> dict:
        ct = "MULTUP" if side == "CALL" else "MULTDOWN"
        tp_usd, sl_usd = self._limit_order_values(price)
        req = {
            "proposal": 1,
            "amount": self.stake,
            "basis": "stake",
            "contract_type": ct,
            "currency": "USD",
            "symbol": self.symbol,  # correcto (no underlying_symbol)
            "multiplier": self.multiplier,
            "limit_order": {
                "take_profit": tp_usd,
                "stop_loss": sl_usd,
            },
        }
        return await self.trading.request(req)

    async def buy_from_proposal(self, proposal_id: str, price: float) -> dict:
        """Compra usando el id de la proposal (2º paso)."""
        req = {
            "buy": proposal_id,
            "price": self.stake,
        }
        return await self.trading.request(req)

    async def place(self, side: str, price: float):
        self.unresolved = True
        try:
            # Paso 1: proposal
            prop = await self.proposal_multiplier(side, price)
            if prop.get("error"):
                log.error("[PROPOSAL ERROR] %s", prop["error"])
                state.last_trade_error_time = time.time()
                await self.reconcile()
                return
            proposal = prop.get("proposal") or {}
            proposal_id = proposal.get("id")
            if not proposal_id:
                log.error("[PROPOSAL] sin id: %s", prop)
                state.last_trade_error_time = time.time()
                await self.reconcile()
                return
            ask = proposal.get("ask_price")
            log.info(
                "[PROPOSAL OK] id=%s ask=%s tp/sl pts=%.2f/%.2f",
                proposal_id,
                ask,
                self.tp_points,
                self.sl_points,
            )

            # Paso 2: buy con el proposal_id
            resp = await self.buy_from_proposal(str(proposal_id), price)
            if resp.get("error") or not resp.get("buy", {}).get("contract_id"):
                log.error("[BUY ERROR] %s", resp)
                state.last_trade_error_time = time.time()
                await self.reconcile()
                return

            buy = resp["buy"]
            cid = int(buy["contract_id"])
            # Precio de FILL real (no el de la señal)
            fill = None
            for key in (
                "purchase_price",
                "buy_price",
                "start_spot",
                "entry_spot",
                "spot",
            ):
                if buy.get(key) is not None:
                    try:
                        fill = float(buy[key])
                        break
                    except (TypeError, ValueError):
                        pass
            # Confirmar entry_spot del contrato abierto
            try:
                poc = await self.trading.request(
                    {"proposal_open_contract": 1, "contract_id": cid}
                )
                c = poc.get("proposal_open_contract") or {}
                for key in ("entry_spot", "purchase_spot", "entry_tick", "spot"):
                    if c.get(key) is not None:
                        try:
                            fill = float(c[key])
                            break
                        except (TypeError, ValueError):
                            pass
            except Exception as exc:
                log.warning("No se pudo leer fill del contrato %s: %s", cid, exc)
            if fill is None or fill <= 0:
                fill = price
                log.warning(
                    "Fill no disponible; se usa precio de señal %.4f (id=%s)",
                    price,
                    cid,
                )

            state.open_contract_id = cid
            state.position = "long" if side == "CALL" else "short"
            state.open_side = side
            state.open_entry_price = fill
            state.open_entry_time = time.time()
            state.stake = self.stake
            state.multiplier = self.multiplier
            state.trades.append(
                TradeRecord(
                    now_str(),
                    None,
                    side,
                    fill,
                    None,
                    self.stake,
                    self.multiplier,
                    None,
                    None,
                    cid,
                    None,
                )
            )
            self.last_trade_time = time.time()
            self.unresolved = False
            log.info(
                "[BUY OK] id=%s side=%s signal=%.4f fill=%.4f delta=%.4f",
                cid,
                side,
                price,
                fill,
                fill - price,
            )
        except Exception as exc:
            log.error("Compra de estado incierto: %s", exc)
            state.last_trade_error_time = time.time()
            try:
                await self.reconcile()
            except Exception as err:
                log.error("No se pudo reconciliar: %s", err)
        finally:
            if state.open_contract_id is None and not self.unresolved:
                self.last_trade_time = time.time()

    # ------------------------------------------------------------------
    # on_tick — MAX_HOLD solo si PnL positivo
    # ------------------------------------------------------------------
    def on_tick(self, price: float):
        self.prices.append(price)
        state.ticks_received += 1
        state.last_tick_time = now_str()
        if len(self.prices) < 40:
            return

        if state.position:
            pts = (price - state.open_entry_price) * (
                1 if state.position == "long" else -1
            )
            hold = time.time() - state.open_entry_time
            reason = None
            if pts >= self.tp_points:
                reason = "TP"
            elif pts <= -self.sl_points:
                reason = "SL"
            elif self.max_hold and hold >= self.max_hold and pts > 0:
                # Solo cierra por tiempo si el trade está en ganancia
                reason = "TIME_PROFIT"
            # Si hold >= max_hold pero pts <= 0 → NO cerrar (dejar que SL o TP actúen)

            if reason and not (self.close_task and not self.close_task.done()):
                log.info(
                    "[EXIT SOLICITADO] id=%s motivo=%s pts=%.3f hold=%.0fs",
                    state.open_contract_id,
                    reason,
                    pts,
                    hold,
                )
                if state.open_contract_id is not None:
                    self.close_task = asyncio.create_task(
                        self.close_contract(state.open_contract_id, reason)
                    )
                else:
                    # PAPER
                    t = state.trades[-1] if state.trades else None
                    if t and t.exit_time is None:
                        t.exit_time = now_str()
                        t.exit_price = price
                        t.exit_reason = reason
                        t.pnl = (
                            self.stake
                            * self.multiplier
                            * pts
                            / max(state.open_entry_price, 1e-6)
                        )
                        t.win = t.pnl > 0
                        save_trade_to_csv(t)
                    state.position = None
                    state.open_entry_time = 0.0
                    state.open_entry_price = 0.0
            return

        if self.unresolved:
            return
        if self.trade_task and not self.trade_task.done():
            return
        if self.close_task and not self.close_task.done():
            return
        if time.time() - self.last_trade_time < self.cooldown_seconds:
            return
        if time.time() - state.last_trade_error_time < self.cooldown_seconds:
            return

        rsi = calc_rsi(list(self.prices), self.rsi_period)
        mom = calc_momentum(list(self.prices), self.mom_ticks)
        side = None
        if rsi < self.rsi_os and mom > self.mom_thresh:
            side = "CALL"
        elif rsi > self.rsi_ob and mom < -self.mom_thresh:
            side = "PUT"
        if not side:
            return

        state.last_signal = {
            "side": side,
            "entry_price": price,
            "entry_time": now_str(),
            "reason": f"RSI={rsi:.1f} Mom={mom:.3f}",
            "action": side,
        }
        log.info("[SIGNAL] %s %.4f RSI=%.1f Mom=%.3f", side, price, rsi, mom)

        if self.token:
            if not self.trading or not state.trading_authenticated:
                log.error("Trading no conectado; señal descartada")
                return
            self.trade_task = asyncio.create_task(self.place(side, price))
        else:
            # PAPER
            state.position = "long" if side == "CALL" else "short"
            state.open_side = side
            state.open_entry_price = price
            state.open_entry_time = time.time()
            state.trades.append(
                TradeRecord(
                    now_str(),
                    None,
                    side,
                    price,
                    None,
                    self.stake,
                    self.multiplier,
                    None,
                    None,
                    None,
                    None,
                )
            )
            self.last_trade_time = time.time()

    # ------------------------------------------------------------------
    # Public WS (ticks) — v3
    # ------------------------------------------------------------------
    async def connect_public(self):
        app_id = self.cfg["app_id"] or "1089"
        url = f"wss://ws.derivws.com/websockets/v3?app_id={app_id}"
        log.info("Conectando a WS público %s", url)
        self.public_ws = await websockets.connect(
            url, ping_interval=20, ping_timeout=20
        )
        # Warmup
        await self.public_ws.send(
            json.dumps(
                {
                    "ticks_history": self.symbol,
                    "end": "latest",
                    "count": 40,
                    "style": "ticks",
                }
            )
        )
        for _ in range(5):
            msg = json.loads(
                await asyncio.wait_for(self.public_ws.recv(), timeout=15)
            )
            if msg.get("error"):
                raise RuntimeError(str(msg["error"]))
            if "history" in msg:
                self.prices.extend(
                    float(x) for x in msg["history"].get("prices", [])
                )
                log.info("Warmup: %d ticks", len(self.prices))
                break
        await self.public_ws.send(
            json.dumps({"ticks": self.symbol, "subscribe": 1})
        )
        log.info("Suscripción ticks solicitada para %s", self.symbol)

    async def run(self):
        delay = 5
        while state.running:
            try:
                await self.connect_public()
                await self.connect_trading()
                delay = 5
                while state.running:
                    if self.trading and self.trading.reader.done():
                        raise ConnectionError("Trading WS desconectado")
                    try:
                        raw = await asyncio.wait_for(
                            self.public_ws.recv(), timeout=30
                        )
                    except asyncio.TimeoutError:
                        continue
                    msg = json.loads(raw)
                    if msg.get("error"):
                        log.error("[PUBLIC ERROR] %s", msg["error"])
                        continue
                    if msg.get("msg_type") == "tick":
                        quote = msg.get("tick", {}).get("quote")
                        if quote is not None:
                            self.on_tick(float(quote))
                    elif msg.get("msg_type") == "ohlc":
                        quote = msg.get("ohlc", {}).get("close")
                        if quote is not None:
                            self.on_tick(float(quote))
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.error("Conexión perdida: %s. Reconectando en %ss", exc, delay)
            finally:
                state.trading_authenticated = False
                if self.trading:
                    await self.trading.close()
                    self.trading = None
                if self.public_ws:
                    await self.public_ws.close()
                    self.public_ws = None
            if state.running:
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
        log.info("Bot detenido")


def main():
    log.info(
        "Multiplier RSI+Momentum %s stake=%s mult=x%s TP=%.2f SL=%.2f max_hold=%ss(solo+PnL) demo=%s",
        CONFIG["symbol"],
        CONFIG["stake"],
        CONFIG["multiplier"],
        CONFIG["tp_points"],
        CONFIG["sl_points"],
        CONFIG["max_hold"],
        CONFIG["demo"],
    )
    if not CONFIG["token"]:
        log.warning("Sin DERIV_TOKEN → modo PAPER")
    bot = MultiplierBot(CONFIG)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: setattr(state, "running", False))
        except (NotImplementedError, RuntimeError):
            pass
    try:
        loop.run_until_complete(bot.run())
    except KeyboardInterrupt:
        state.running = False
    finally:
        log.info(
            "Trades=%d PnL confirmado=%.2f", len(state.trades), state.daily_pnl
        )
        loop.close()


if __name__ == "__main__":
    main()
