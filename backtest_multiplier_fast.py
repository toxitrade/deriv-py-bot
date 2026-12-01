#!/usr/bin/env python3
"""
Backtester OPTIMIZADO de Multipliers — Deriv HMA + Mladen Flow
=============================================================

Hace sweep de parámetros sobre velas históricas.
Precalcula indicadores una sola vez por combinación de parámetros de indicadores
para ser rápido.

Uso:
  python3 backtest_multiplier_fast.py [data_file] [symbol]
"""

import csv
import itertools
import json
import math
import os
import sys
from typing import Deque, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bot_python.binary import _wma, hma, hma_direction, mladen_flow  # noqa: E402


def load_candles(path: str) -> List[dict]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict) and "candles" in data:
        candles = data["candles"]
    elif isinstance(data, list):
        candles = data
    else:
        raise ValueError(f"Formato de JSON no reconocido en {path}")

    out = []
    for c in candles:
        out.append({
            "epoch": int(c.get("epoch", 0)),
            "open": float(c.get("open", 0)),
            "high": float(c.get("high", 0)),
            "low": float(c.get("low", 0)),
            "close": float(c.get("close", 0)),
        })
    return sorted(out, key=lambda x: x["epoch"])


def compute_indicators(
    prices: List[float],
    hma_period: int,
    flow_period: int,
    flow_smooth: int,
) -> tuple:
    """Precalcula HMA direction y flow para todas las velas."""
    hma_series = hma(prices, hma_period)
    direction = hma_direction(hma_series)
    flow = mladen_flow(prices, flow_period, flow_smooth)
    return hma_series, direction, flow


def run_backtest_fast(
    candles: List[dict],
    symbol: str,
    stake: float = 10.0,
    multiplier: int = 100,
    hma_period: int = 20,
    flow_period: int = 14,
    flow_smooth: int = 3,
    flow_threshold: float = 0.0,
    tp_pct: float = 0.005,
    sl_pct: float = 0.0025,
    hma_series: List[Optional[float]] = None,
    direction: List[Optional[int]] = None,
    flow: List[Optional[float]] = None,
) -> dict:
    """Ejecuta backtest con indicadores precalculados."""
    position: Optional[str] = None
    entry_price: float = 0.0
    entry_time: int = 0

    trades: List[dict] = []

    for i, candle in enumerate(candles):
        close = candle["close"]
        epoch = candle["epoch"]

        if i < 50:
            continue

        d = direction[i]
        f = flow[i]
        if d is None or f is None:
            continue

        thr = flow_threshold

        if position is not None:
            if position == "long":
                price_move = (close - entry_price) / entry_price
                signal_exit = (d == -1 or f < 0.0)
                tp_hit = price_move >= tp_pct
                sl_hit = price_move <= -sl_pct
            else:
                price_move = (entry_price - close) / entry_price
                signal_exit = (d == 1 or f > 0.0)
                tp_hit = price_move >= tp_pct
                sl_hit = price_move <= -sl_pct

            if tp_hit:
                exit_reason = "TP"
            elif sl_hit:
                exit_reason = "SL"
            elif signal_exit:
                exit_reason = "señal"
            else:
                continue

            if exit_reason == "TP":
                pnl = stake * multiplier * tp_pct
                win = True
            elif exit_reason == "SL":
                pnl = -stake * multiplier * sl_pct
                win = False
            elif position == "long":
                win = close > entry_price
                pnl = stake * multiplier * price_move
            else:
                win = close < entry_price
                pnl = stake * multiplier * price_move

            trades.append({
                "entry_time": entry_time,
                "exit_time": epoch,
                "side": position,
                "entry_price": entry_price,
                "exit_price": close,
                "stake": stake,
                "multiplier": multiplier,
                "pnl": pnl,
                "win": win,
                "exit_reason": exit_reason,
            })

            position = None

        else:
            if d == 1 and f > thr:
                position = "long"
                entry_price = close
                entry_time = epoch
            elif d == -1 and f < -thr:
                position = "short"
                entry_price = close
                entry_time = epoch

    total_trades = len(trades)
    wins = [t for t in trades if t["win"]]
    losses = [t for t in trades if not t["win"]]
    total_pnl = sum(t["pnl"] for t in trades)
    win_rate = (len(wins) / total_trades * 100) if total_trades > 0 else 0
    avg_win = sum(t["pnl"] for t in wins) / len(wins) if wins else 0
    avg_loss = sum(t["pnl"] for t in losses) / len(losses) if losses else 0

    return {
        "symbol": symbol,
        "stake": stake,
        "multiplier": multiplier,
        "hma_period": hma_period,
        "flow_period": flow_period,
        "flow_smooth": flow_smooth,
        "flow_threshold": flow_threshold,
        "tp_pct": tp_pct,
        "sl_pct": sl_pct,
        "trades": total_trades,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(win_rate, 2),
        "pnl": round(total_pnl, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "profit_factor": round(
            sum(t["pnl"] for t in wins) / abs(sum(t["pnl"] for t in losses)), 2
        ) if losses else float("inf"),
    }


def sweep_parameters_fast(
    candles: List[dict],
    symbol: str,
    hma_periods: List[int] = None,
    flow_periods: List[int] = None,
    flow_smooths: List[int] = None,
    flow_thresholds: List[float] = None,
    multipliers: List[int] = None,
    tp_pcts: List[float] = None,
    sl_pcts: List[float] = None,
    top_n: int = 10,
) -> List[dict]:
    hma_periods = hma_periods or [10, 20, 30]
    flow_periods = flow_periods or [10, 14, 20]
    flow_smooths = flow_smooths or [2, 3, 5]
    flow_thresholds = flow_thresholds or [0.0, 0.1, 0.2]
    multipliers = multipliers or [50, 100, 200]
    tp_pcts = tp_pcts or [0.002, 0.005, 0.01]
    sl_pcts = sl_pcts or [0.001, 0.0025, 0.005]

    prices = [c["close"] for c in candles]

    # Precalcular indicadores para cada combinación de parámetros de indicadores
    indicator_combos = list(itertools.product(
        hma_periods, flow_periods, flow_smooths
    ))
    indicator_cache = {}
    for hp, fp, fs in indicator_combos:
        hma_s, dir_s, flow_s = compute_indicators(prices, hp, fp, fs)
        indicator_cache[(hp, fp, fs)] = (hma_s, dir_s, flow_s)

    total_combos = (
        len(indicator_combos) * len(flow_thresholds) *
        len(multipliers) * len(tp_pcts) * len(sl_pcts)
    )
    print(f"\nIniciando sweep optimizado: {total_combos} combinaciones")
    print(f"  Combinaciones de indicadores: {len(indicator_combos)} (precalculadas)")
    print(f"  TP/SL/threshold/multiplier: {len(flow_thresholds)*len(multipliers)*len(tp_pcts)*len(sl_pcts)} por indicador\n")

    results: List[dict] = []
    count = 0

    for (hp, fp, fs), (hma_s, dir_s, flow_s) in indicator_cache.items():
        for ft in flow_thresholds:
            for mult in multipliers:
                for tp in tp_pcts:
                    for sl in sl_pcts:
                        count += 1
                        r = run_backtest_fast(
                            candles, symbol,
                            hma_period=hp,
                            flow_period=fp,
                            flow_smooth=fs,
                            flow_threshold=ft,
                            multiplier=mult,
                            tp_pct=tp,
                            sl_pct=sl,
                            hma_series=hma_s,
                            direction=dir_s,
                            flow=flow_s,
                        )
                        results.append(r)

                        if count % 200 == 0:
                            print(f"  Procesadas {count}/{total_combos}...")

    results.sort(key=lambda x: x["pnl"], reverse=True)

    print(f"\n{'='*90}")
    print(f"TOP {top_n} CONFIGURACIONES (por PnL)")
    print(f"{'='*90}")
    print(
        f"{'#':<3} {'PnL':>10} {'Trades':>7} {'Win%':>7} {'W':>4} {'L':>4} "
        f"{'Mult':>5} {'HMA':>5} {'Flow':>6} {'Smth':>6} {'Thr':>6} "
        f"{'TP%':>7} {'SL%':>7} {'PF':>7}"
    )
    print("-" * 90)

    for i, r in enumerate(results[:top_n], 1):
        print(
            f"{i:<3} {r['pnl']:>10.2f} {r['trades']:>7} {r['win_rate']:>7.1f} "
            f"{r['wins']:>4} {r['losses']:>4} {r['multiplier']:>5} "
            f"{r['hma_period']:>5} {r['flow_period']:>6} {r['flow_smooth']:>6} "
            f"{r['flow_threshold']:>6.1f} {r['tp_pct']*100:>6.2f}% "
            f"{r['sl_pct']*100:>6.2f}% {r['profit_factor']:>7}"
        )

    csv_path = f"backtest_multiplier_results_{symbol}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    print(f"\nResultados guardados en: {csv_path}")

    return results


def main():
    data_file = sys.argv[1] if len(sys.argv) > 1 else \
        "../scripts/backtest/data/R_25-60.json"
    symbol = sys.argv[2] if len(sys.argv) > 2 else "R_25"

    print(f"Cargando velas desde: {data_file}")
    candles = load_candles(data_file)
    print(f"Velas cargadas: {len(candles)}")

    results = sweep_parameters_fast(candles, symbol)

    if results:
        best = results[0]
        print(f"\n{'='*90}")
        print("MEJOR CONFIGURACIÓN:")
        print(f"{'='*90}")
        for k, v in best.items():
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
