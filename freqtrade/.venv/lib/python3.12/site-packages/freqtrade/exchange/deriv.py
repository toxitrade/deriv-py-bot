"""Deriv (deriv.com) exchange adapter for freqtrade (skeleton).

Deriv is not supported by ccxt. This adapter wraps the Deriv WebSocket API
(https://api.deriv.com/) behind freqtrade's Exchange interface. Only the
minimum surface needed for dry-run/backtest + simple spot-like contracts is
implemented; many methods raise NotImplementedError and must be filled in.

Authentication: set in config.json:
    "exchange": {"name": "deriv", "key": "<api_token>", "secret": ""}
and optionally "deriv_account_type": "demo"|"real".
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Dict, List, Optional

import websocket

from freqtrade.exchange import Exchange
from freqtrade.exchange.exchange_types import Ticker, OHLCVResponse


class Deriv(Exchange):
    _supported = True

    def __init__(self, config: dict, validate: bool = True, user_id: Optional[int] = None) -> None:
        super().__init__(config, validate, user_id)
        self._token = config.get("exchange", {}).get("key", "")
        self._app_id = config.get("deriv_app_id", 1089)
        self._ws_url = f"wss://ws.binaryws.com/websockets/v3?app_id={self._app_id}"
        self._ws: Optional[websocket.WebSocket] = None
        self._lock = threading.Lock()
        self._req_id = 0
        self._connect()

    # ---------- transport ----------
    def _connect(self) -> None:
        self._ws = websocket.create_connection(self._ws_url, timeout=30)
        # authorize
        self._send({"authorize": self._token})
        resp = self._recv()
        if resp.get("error"):
            raise RuntimeError(f"Deriv authorize failed: {resp['error']}")
        self._account = resp.get("authorize", {})

    def _send(self, payload: dict) -> int:
        self._req_id += 1
        payload["req_id"] = self._req_id
        assert self._ws is not None
        self._ws.send(json.dumps(payload))
        return self._req_id

    def _recv(self) -> dict:
        assert self._ws is not None
        return json.loads(self._ws.recv())

    def _call(self, payload: dict) -> dict:
        with self._lock:
            rid = self._send(payload)
            while True:
                r = self._recv()
                if r.get("req_id") == rid:
                    return r

    # ---------- Exchange interface ----------
    def _init(self) -> None:
        # pairs are configured via config["exchange"]["pair_whitelist"]
        pass

    def fetch_ticker(self, pair: str, params: Optional[dict] = None) -> Ticker:
        # Deriv ticks: use "ticks" or "candles" endpoint; here we request a single tick
        r = self._call({"ticks": pair, "subscribe": 0})
        tick = r.get("tick", {})
        price = float(tick.get("quote", 0.0))
        return {
            "symbol": pair,
            "last": price,
            "bid": price,
            "ask": price,
            "high": price,
            "low": price,
            "baseVolume": 0.0,
            "quoteVolume": 0.0,
            "info": tick,
        }

    def fetch_ohlcv(self, pair: str, timeframe: str = "1m", since: Optional[int] = None,
                    limit: int = 500, params: Optional[dict] = None) -> List[list]:
        # Map timeframe -> granularity seconds
        tf_map = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400}
        gran = tf_map.get(timeframe, 60)
        payload = {"ticks_history": pair, "adjust_start_time": 1, "count": limit,
                   "end": "latest", "granularity": gran, "style": "candles"}
        if since:
            payload["start"] = since
        r = self._call(payload)
        candles = r.get("candles", [])
        out = []
        for c in candles:
            out.append([int(c["epoch"]) * 1000, float(c["open"]), float(c["high"]),
                        float(c["low"]), float(c["close"]), float(c.get("volume", 0))])
        return out

    def fetch_balance(self, params: Optional[dict] = None) -> dict:
        r = self._call({"balance": 1})
        bal = r.get("balance", {})
        amount = float(bal.get("balance", 0.0))
        currency = bal.get("currency", "USD")
        return {currency: {"free": amount, "used": 0.0, "total": amount}, "total": {currency: amount}}

    def create_order(self, pair: str, ordertype: str, side: str, amount: float,
                     rate: Optional[float] = None, params: Optional[dict] = None) -> dict:
        params = params or {}
        # Deriv binary contract: map side -> contract_type
        contract_type = "CALL" if side.lower() == "buy" else "PUT"
        duration = params.get("duration", 5)
        duration_unit = params.get("duration_unit", "m")
        payload = {
            "buy": 1,
            "price": amount,
            "parameters": {
                "amount": amount,
                "basis": "stake",
                "contract_type": contract_type,
                "currency": self._account.get("currency", "USD"),
                "duration": duration,
                "duration_unit": duration_unit,
                "symbol": pair,
            },
        }
        r = self._call(payload)
        buy = r.get("buy", {})
        return {"id": buy.get("contract_id"), "symbol": pair, "type": ordertype,
                "side": side, "amount": amount, "price": buy.get("buy_price"),
                "status": "open", "info": buy}

    def cancel_order(self, order_id: str, pair: str, params: Optional[dict] = None) -> dict:
        r = self._call({"sell": order_id, "price": 0})
        return r

    # unsupported / not implemented
    def fetch_orders(self, *a, **k):
        raise NotImplementedError

    def fetch_open_orders(self, *a, **k):
        raise NotImplementedError

    def fetch_trades(self, *a, **k):
        raise NotImplementedError
