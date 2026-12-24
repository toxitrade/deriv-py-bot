#!/usr/bin/env python3
"""Backtest estrategia close-only con datos local R_25 1m (1440 velas).
Importa hma/hma_direction/mladen_flow reales de bot_python.binary.py.
"""
import json
import os
import sys
import time

sys.path.insert(0, "/home/salmarina/deriv-py-bot")

from bot_python.binary import hma, hma_direction, mladen_flow  # noqa: E402

DATA_FILE = "/home/salmarina/deriv/temp/candles_1440_R25_M1.json"

# Parámetros optimizados close-only (render.yaml)
HMA_PERIOD = 20
FLOW_PERIOD = 14
FLOW_SMOOTH = 3
FLOW_THRESHOLD = 0.2
STAKE_BASE = 0.50
MARTINGALE_MULT = 2.4
MAX_MARTINGALE_STEPS = 8
COOLDOWN_SECONDS = 30
PAUSE_LOSSES = 3
PAUSE_SECONDS = 300


def main():
    candles = json.load(open(DATA_FILE))
    # normalizar: ya vienen como {time, open, high, low, close}
    candles.sort(key=lambda c: c["time"])
    prices = [c["close"] for c in candles]
    print(f"Backtest local: {len(candles)} velas 1m ({candles[0]['time']} -> {candles[-1]['time']})")

    hma_series = hma(prices, HMA_PERIOD)
    direction = hma_direction(hma_series)
    flow = mladen_flow(prices, FLOW_PERIOD, FLOW_SMOOTH)

    trades = []
    martingale_step = 0
    consecutive_losses = 0
    balance = 10000.0
    last_trade_epoch = 0
    pending = None  # trade abierto, se resuelve en la siguiente vela

    for i in range(HMA_PERIOD, len(candles)):
        c = candles[i]
        price = c["close"]

        # --- Resolver trade pendiente de la vela anterior ---
        if pending is not None:
            entry_price = pending["entry"]
            side = pending["type"]
            pnl_pts = (price - entry_price) if side == "PUT" else (entry_price - price)
            stake = pending["stake"]
            pnl_usd = round((pnl_pts / entry_price) * stake * 0.8, 2)
            win = pnl_usd > 0
            balance += pnl_usd

            if win:
                martingale_step = 0
                consecutive_losses = 0
            else:
                martingale_step = min(martingale_step + 1, MAX_MARTINGALE_STEPS)
                consecutive_losses += 1

            pending["exit"] = price
            pending["pnl"] = pnl_usd
            pending["win"] = win
            pending["step"] = martingale_step
            trades.append(pending)
            pending = None
            last_trade_epoch = c["time"]

        # Si hay posición activa, esperar a cerrar en siguiente vela
        if pending is not None:
            continue

        hma_cur = hma_series[i]
        hma_prev = hma_series[i - 1] if i > 0 else hma_cur
        hma_slope = hma_cur - hma_prev
        d = direction[i]
        f = flow[i]

        if d is None or f is None or hma_cur is None:
            continue

        price_above = price > hma_cur
        price_below = price < hma_cur
        thr = FLOW_THRESHOLD
        flow_strong_up = f > thr * 0.15 and hma_slope > -0.0001
        flow_strong_down = f < -thr * 0.15 and hma_slope < 0.0001
        hma_flat = abs(hma_slope) < (price * 0.00005)
        dist = abs(price - hma_cur) / price
        too_close = dist < 0.00001

        # Cooldown entre trades (tras cerrar uno)
        if trades and (c["time"] - last_trade_epoch) < COOLDOWN_SECONDS:
            continue

        # Pausa protectora 3 losses -> 5 min
        if consecutive_losses >= PAUSE_LOSSES:
            if (c["time"] - last_trade_epoch) < PAUSE_SECONDS:
                continue
            else:
                consecutive_losses = 0

        stake = round(min(STAKE_BASE * (MARTINGALE_MULT ** martingale_step), 100.0), 2)

        signal = None
        reason = ""
        if d == 1 and flow_strong_up and price_above and not hma_flat and not too_close:
            signal, reason = "PUT", "HMA↑ Flow↑ Precio>HMA DistOK"
        elif d == -1 and flow_strong_down and price_below and not hma_flat and not too_close:
            signal, reason = "CALL", "HMA↓ Flow↓ Precio<HMA DistOK"

        if signal and i + 1 < len(candles):
            pending = {
                "time": c["time"],
                "type": signal,
                "entry": round(price, 4),
                "reason": reason,
                "stake": stake,
            }

    wins = sum(1 for t in trades if t["win"])
    losses = len(trades) - wins
    total_pnl = round(sum(t["pnl"] for t in trades), 2)
    print(f"\n{'='*60}")
    print(f"RESULTADOS BACKTEST (estrategia close-only)")
    print(f"{'='*60}")
    print(f"Trades: {len(trades)} | WIN: {wins} | LOSS: {losses}")
    if trades:
        print(f"Win rate: {wins/len(trades)*100:.1f}%")
    print(f"PnL total: {total_pnl:+.2f} USD")
    print(f"Balance final: {balance:.2f} USD")
    print(f"{'='*60}")
    print("\nÚltimos 10 trades:")
    for t in trades[-10:]:
        print(f"  {time.strftime('%Y-%m-%d %H:%M', time.localtime(t['time']))} "
              f"{t['type']} entry={t['entry']} exit={t['exit']} stake={t['stake']} "
              f"pnl={t['pnl']:+.2f} {'WIN' if t['win'] else 'LOSS'} "
              f"(step={t['step']}) {t['reason']}")
    # Conteo por tipo
    puts = sum(1 for t in trades if t["type"] == "PUT")
    calls = sum(1 for t in trades if t["type"] == "CALL")
    print(f"\nPUTs: {puts} | CALLs: {calls}")


if __name__ == "__main__":
    main()
