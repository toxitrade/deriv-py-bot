#!/usr/bin/env python3
"""Tarea de verificación del bot de trading: arranca, espera por señales/trades y reporta cambios de saldo.

Uso:
    python3 verify_bot.py
"""

import json
import sys
import time
import urllib.request
import urllib.error

RENDER_API = "https://deriv-py-bot.onrender.com"


def fetch(method: str, path: str, data: dict | None = None, timeout: int = 30):
    url = f"{RENDER_API}{path}"
    headers = {"Content-Type": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body_text = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            body_text = "<no body>"
        return exc.code, {"error": body_text}
    except Exception as exc:
        return 0, {"error": str(exc)}


def main() -> None:
    print("=" * 60)
    print("TAREA DE VERIFICACIÓN DEL BOT DE TRADING")
    print("=" * 60)

    # 1. Arrancar el bot
    print("\n[1/5] Iniciando el bot en Render...")
    status, resp = fetch("POST", "/start")
    print(f"   POST /start -> HTTP {status}: {json.dumps(resp, ensure_ascii=False)[:300]}")

    time.sleep(3)

    # 2. Verificar saldo inicial
    print("\n[2/5] Verificando saldo inicial...")
    status, resp = fetch("GET", "/status")
    if status == 200:
        balance_inicial = resp.get("balance", 0)
        trades_today = resp.get("trades_today", 0)
        running = resp.get("running", False)
        print(f"   GET /status -> saldo inicial: {balance_inicial} USD")
        print(f"   Trades hoy: {trades_today}, Bot running: {running}")
    else:
        print(f"   GET /status falló: HTTP {status}: {resp}")
        sys.exit(1)

    saldo_inicial = balance_inicial

    # 3. Esperar por señales o trades
    print("\n[3/5] Esperando 660 segundos (~11 min) por señales o trades...")
    time.sleep(660)

    # 4. Verificar saldo final
    print("\n[4/5] Verificando saldo final después de la espera...")
    status, resp = fetch("GET", "/status")
    if status == 200:
        balance_final = resp.get("balance", 0)
        trades_today_final = resp.get("trades_today", 0)
        running = resp.get("running", False)
        print(f"   GET /status -> saldo final: {balance_final} USD")
        print(f"   Trades hoy: {trades_today_final}, Bot running: {running}")
    else:
        print(f"   GET /status falló: HTTP {status}: {resp}")
        sys.exit(1)

    saldo_final = balance_final
    cambio = saldo_final - saldo_inicial

    # 5. Obtener logs y lista de trades
    print("\n[5/5] Obteniendo logs y lista de trades...")
    status, logs_resp = fetch("GET", "/logs?lines=50")
    logs = logs_resp.get("logs", []) if isinstance(logs_resp, dict) else []
    print(f"   GET /logs -> {len(logs)} líneas de log")

    status, trades_resp = fetch("GET", "/trades")
    trades = trades_resp.get("trades", []) if isinstance(trades_resp, dict) else []
    print(f"   GET /trades -> {len(trades)} trades")

    # Reporte final
    print("\n" + "=" * 60)
    print("REPORTE FINAL")
    print("=" * 60)
    print(f"Saldo inicial : {saldo_inicial} USD")
    print(f"Saldo final   : {saldo_final} USD")
    print(f"Cambio        : {cambio:+.4f} USD")
    print(f"Trades totales: {len(trades)}")

    if trades:
        print("\nÚltimos trades:")
        for t in trades[-5:]:
            print(
                f"  - {t.get('entry_time','')} | {t.get('side','')} | "
                f"entry={t.get('entry_price')} | exit={t.get('exit_price')} | "
                f"pnl={t.get('pnl')} | win={t.get('win')} | id={t.get('contract_id')}"
            )

    print("\nÚltimos 5 logs:")
    for line in logs[-5:] if isinstance(logs, list) else []:
        print(f"  {line}")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
