#!/usr/bin/env python3
"""Backtest HMA + Flow estrategia con 4 hs de velas 1m de Deriv (1HZ50V)."""
import asyncio
import json
import math
import os
import sys
import websockets

DERIV_TOKEN = os.environ.get("DERIV_TOKEN")
APP_ID = os.environ.get("DERIV_APP_ID", "358RYB5DzX4uJoXl82iyk")
SYMBOL = os.environ.get("DERIV_SYMBOL", "1HZ50V")
WS_URL = f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}"

# Parámetros optimizados close-only
HMA_PERIOD = 20
FLOW_PERIOD = 14
FLOW_SMOOTH = 3
FLOW_THRESHOLD = 0.2
STAKE_BASE = 0.50
MARTINGALE_MULT = 2.4
MAX_MARTINGALE_STEPS = 8
COOLDOWN_SECONDS = 30
DURATION_MIN = 1

CANDLES_NEEDED = 4 * 60  # 4 horas = 240 velas 1m


def wma(values, period):
    out = [None] * len(values)
    if period <= 0:
        return out
    wsum = sum(range(1, period + 1))
    for i in range(period - 1, len(values)):
        window = values[i - period + 1 : i + 1]
        valid = [(j + 1) * v for j, v in enumerate(window)
                 if not (isinstance(v, float) and math.isnan(v))]
        if valid:
            out[i] = sum(valid) / wsum
    return out


def hma(values, period):
    n = max(1, period)
    half = max(1, n // 2)
    sqrt_n = max(1, round(math.sqrt(n)))
    wma_half = wma(values, half)
    wma_full = wma(values, n)
    raw = [None] * len(values)
    for i in range(len(values)):
        if wma_half[i] is not None and wma_full[i] is not None:
            raw[i] = 2.0 * wma_half[i] - wma_full[i]
    raw_floats = [r if r is not None else float("nan") for r in raw]
    return wma(raw_floats, sqrt_n)


def hma_direction(hma_series):
    out = [None] * len(hma_series)
    for i in range(1, len(hma_series)):
        cur, prev = hma_series[i], hma_series[i - 1]
        if cur is None or prev is None:
            continue
        if cur > prev:
            out[i] = 1
        elif cur < prev:
            out[i] = -1
        else:
            out[i] = 0
    return out


def mladen_flow(prices, period=14, smooth=3):
    n = max(1, period)
    s = max(1, smooth)
    if len(prices) < n + 1:
        return [None] * len(prices)
    flow = []
    for i in range(len(prices)):
        if i < n:
            flow.append(None)
            continue
        window = prices[i - n + 1 : i + 1]
        hi = max(window)
        lo = min(window)
        close = prices[i]
        if hi == lo:
            norm = 0.0
        else:
            norm = (close - lo) / (hi - lo)  # 0 a 1
        centered = (norm - 0.5) * 2  # -1 a 1
        flow.append(centered)
    # Suavizar con WMA
    flow_f = [f if f is not None else 0.0 for f in flow]
    smoothed = wma(flow_f, s)
    return smoothed


async def fetch_candles(ws, symbol, count):
    req = {
        "ticks_history": symbol,
        "adjust_start_time": 1,
        "end": "latest",
        "start": 1,
        "style": "candles",
        "granularity": 60,
        "count": count,
    }
    await ws.send(json.dumps(req))
    resp = json.loads(await ws.recv())
    candles = resp.get("candles", [])
    return [{"epoch": c["epoch"], "open": float(c["open"]), "high": float(c["high"]),
             "low": float(c["low"]), "close": float(c["close"])} for c in candles]


async def main():
    if not DERIV_TOKEN:
        print("ERROR: Define DERIV_TOKEN")
        sys.exit(1)

    async with websockets.connect(WS_URL) as ws:
        await ws.send(json.dumps({"authorize": DERIV_TOKEN}))
        auth = json.loads(await ws.recv())
        if "error" in auth:
            print("ERROR auth:", json.dumps(auth, ensure_ascii=False))
            return

        candles = await fetch_candles(ws, SYMBOL, CANDLES_NEEDED)
        if len(candles) < HMA_PERIOD + 10:
            print(f"ERROR: solo {len(candles)} velas cargadas")
            return
        print(f"Backtest: {len(candles)} velas 1m de {SYMBOL}")
        print(f"Rango: {candles[0]['epoch']} a {candles[-1]['epoch']}")

    close_prices = [c["close"] for c in candles]
    hma_series = hma(close_prices, HMA_PERIOD)
    direction = hma_direction(hma_series)
    flow = mladen_flow(close_prices, FLOW_PERIOD, FLOW_SMOOTH)

    trades = []
    martingale_step = 0
    consecutive_losses = 0
    balance = 10000.0
    last_trade_time = 0

    for i in range(HMA_PERIOD, len(candles)):
        c = candles[i]
        price = c["close"]
        hma_cur = hma_series[i]
        hma_prev = hma_series[i - 1] if i > 0 else hma_cur
        hma_slope = hma_cur - hma_prev
        d = direction[i]
        f = flow[i]

        if d is None or f is None:
            continue

        thr = FLOW_THRESHOLD
        price_above_hma = price > hma_cur
        price_below_hma = price < hma_cur
        flow_strong_up = f > thr * 0.15 and hma_slope > -0.0001
        flow_strong_down = f < -thr * 0.15 and hma_slope < 0.0001
        hma_flat = abs(hma_slope) < (price * 0.00005)
        price_hma_dist = abs(price - hma_cur) / price
        price_too_close = price_hma_dist < 0.00001

        # Cooldown
        if trades and c["epoch"] - last_trade_time < COOLDOWN_SECONDS:
            continue

        # Pausa protectora
        if consecutive_losses >= 3:
            if c["epoch"] - last_trade_time < 300:
                continue
            else:
                consecutive_losses = 0

        stake = round(min(STAKE_BASE * (MARTINGALE_MULT ** martingale_step), 100.0), 2)

        signal = None
        if d == 1 and flow_strong_up and price_above_hma and not hma_flat and not price_too_close:
            signal = ("PUT", "HMA↑ Flow↑ Precio>HMA")
        elif d == -1 and flow_strong_down and price_below_hma and not hma_flat and not price_too_close:
            signal = ("CALL", "HMA↓ Flow↓ Precio<HMA")

        if signal:
            contract_type, reason = signal
            # Resultado: vela siguiente (close de i+1 vs precio de entrada)
            if i + 1 < len(candles):
                next_close = candles[i + 1]["close"]
                if contract_type == "PUT":
                    pnl = price - next_close  # PUT gana si baja
                else:
                    pnl = next_close - price  # CALL gana si sube
                pnl_usd = round(pnl / price * stake * 0.8, 2)  # ~80% payout
                win = pnl_usd > 0
                balance += pnl_usd

                if win:
                    martingale_step = 0
                    consecutive_losses = 0
                else:
                    martingale_step = min(martingale_step + 1, MAX_MARTINGALE_STEPS)
                    consecutive_losses += 1

                trades.append({
                    "epoch": c["epoch"],
                    "type": contract_type,
                    "entry": round(price, 4),
                    "exit": round(next_close, 4),
                    "stake": stake,
                    "pnl": pnl_usd,
                    "win": win,
                    "reason": reason,
                    "martingale_step": martingale_step,
                })
                last_trade_time = c["epoch"]

    print(f"\n{'='*60}")
    print(f"RESULTADOS BACKTEST ({len(trades)} trades)")
    print(f"{'='*60}")
    wins = sum(1 for t in trades if t["win"])
    losses = len(trades) - wins
    total_pnl = round(sum(t["pnl"] for t in trades), 2)
    print(f"Trades: {len(trades)} | WIN: {wins} | LOSS: {losses}")
    print(f"Win rate: {wins/len(trades)*100:.1f}%" if trades else "Win rate: N/A")
    print(f"PnL total: {total_pnl:+.2f} USD")
    print(f"Balance final: {balance:.2f} USD")
    print(f"{'='*60}")
    print("\nÚltimos 10 trades:")
    for t in trades[-10:]:
        print(f"  {t['epoch']} {t['type']} entry={t['entry']} exit={t['exit']} "
              f"stake={t['stake']} pnl={t['pnl']:+.2f} {'WIN' if t['win'] else 'LOSS'} "
              f"(mart={t['martingale_step']}) {t['reason']}")


if __name__ == "__main__":
    asyncio.run(main())
