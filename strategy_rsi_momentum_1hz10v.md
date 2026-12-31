# Estrategia: RSI + Momentum (Multiplier Bot) — Deriv 1HZ10V

**Fecha de generación:** 2026-12-31
**Archivo fuente:** `bot_python/multiplier_bot_1.py`
**Símbolo:** `1HZ10V` (índice sintético Deriv, 1 tick/segundo)
**Modo:** Multiplier (contratos MULTUP/MULTDOWN)

---

## 1. Parámetros de la estrategia (CONFIG)

| Parámetro | Env var | Default | Descripción |
|---|---|---|---|
| `rsi_period` | `DERIV_RSI_PERIOD` | 14 | Periodo del RSI (Wilder) |
| `rsi_os` | `DERIV_RSI_OS` | 25.0 | Nivel de sobreventa (oversold) |
| `rsi_ob` | `DERIV_RSI_OB` | 75.0 | Nivel de sobrecompra (overbought) |
| `mom_ticks` | `DERIV_MOM_TICKS` | 3 | Ticks para calcular momentum |
| `mom_thresh` | `DERIV_MOM_THRESH` | 0.30 | Umbral de momentum (en puntos de precio) |
| `tp_points` | `DERIV_TP_POINTS` | 0.50 | Take profit en puntos de precio |
| `sl_points` | `DERIV_SL_POINTS` | 1.05 | Stop loss en puntos de precio |
| `max_hold` | `DERIV_MAX_HOLD` | 35 | Segundos máximos de duración del trade |
| `multiplier` | `DERIV_MULTIPLIER` | 400 | Multiplicador del contrato (400, 1000, 2000, 3000, 4000) |
| `stake` | `DERIV_STAKE` | 5.0 | Stake en USD |
| `symbol` | `DERIV_SYMBOL` | 1HZ10V | Símbolo a operar |
| `cooldown_seconds` | — (hardcoded) | 15 | Cooldown entre trades (índices sintéticos) |
| `granularity` | — (hardcoded) | 60 | Granularidad del historial inicial |

---

## 2. Indicadores

### RSI (Wilder)
```python
def calc_rsi(prices, period=14):
    if len(prices) < period + 1:
        return 50.0
    deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
    gains = [d if d > 0 else 0.0 for d in deltas[-period:]]
    losses = [-d if d < 0 else 0.0 for d in deltas[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period + 1e-12
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))
```

### Momentum
```python
def calc_momentum(prices, ticks=3):
    if len(prices) < ticks + 1:
        return 0.0
    return prices[-1] - prices[-(ticks + 1)]
```

---

## 3. Lógica de entrada (señales)

En cada tick:

1. Se agrega el precio a `prices` (deque con maxlen=500).
2. Se calculan `rsi = calc_rsi(list(prices), rsi_period)` y `mom = calc_momentum(list(prices), mom_ticks)`.
3. Verificaciones previas:
   - Si hay posición abierta o contrato abierto → salir.
   - Si cooldown activo (15s desde último trade) → salir.
   - Si hubo error reciente y aún en cooldown → salir.
4. Señales:
   - **CALL (BUY):** `rsi < rsi_os` (25) **AND** `mom > mom_thresh` (0.30)
   - **PUT (SELL):** `rsi > rsi_ob` (75) **AND** `mom < -mom_thresh` (-0.30)

---

## 4. TP/SL en contrato (Deriv limit_order)

- `tp_value = round(stake × multiplier × (tp_points / price), 2)`, mínimo 0.10
- `sl_value = round(stake × multiplier × (sl_points / price), 2)`, mínimo 0.21
- `price` = precio de entrada (barrier)
- `contract_type`: `"MULTUP"` (CALL) o `"MULTDOWN"` (PUT)
- `limit_order`: `{ "take_profit": tp_value, "stop_loss": sl_value }`

---

## 5. Ejecución de trade (flujo)

1. Señal detectada → `_signal()` registra `last_signal` y lanza `_place_multiplier()`.
2. `_place_multiplier()` intenta 3 veces con 3s de espera entre intentos.
3. `buy_multiplier()`:
   - Envía proposal: `{ proposal: 1, amount: stake, basis: "stake", contract_type: ct, currency: "USD", underlying_symbol: symbol, multiplier: multiplier, limit_order: { take_profit, stop_loss } }`
   - Si OK, envía buy con `proposal_id`.
4. Al comprar: registra `contract_id`, posición, entry price, etc.
5. Monitoreo: se cierra el contrato cuando el tiempo excede `max_hold` (35s) o se recibe evento de cierre.

---

## 6. Flujo de datos en tiempo real

- **WS público:** `wss://api.derivws.com/trading/v1/options/ws/public` → ticks en tiempo real de `1HZ10V`.
- **WS trading (autenticado):** OTP URL `wss://api.derivws.com/trading/v1/options/ws/demo?otp=...` (obtenida vía `POST /trading/v1/options/accounts/{account_id}/otp`).
- **Historial inicial:** 40 ticks vía `ticks_history` (count=40, end="latest") para warmup RSI.
- **Buffer de precios:** deque con maxlen=500.

---

## 7. Endpoints y archivos relevantes

| Archivo | Descripción |
|---|---|
| `bot_python/multiplier_bot_1.py` | Estrategia y bot live |
| `main.py` | FastAPI wrapper (serve /config, /status, /start, /stop, /signals, /logs) |
| `backtest_multiplier_fast.py` | Backtest rápido (close-only) |
| `backtest_multiplier.py` | Backtest completo |
| `config.json` | Configuración persistente (env vars) |
| `app/dashboard/page-multiplier.tsx` | Dashboard frontend |

---

## 8. Datos históricos disponibles

| Archivo | Símbolo | Descripción |
|---|---|---|
| `real_1HZ10V.json` | 1HZ10V | Datos reales de ticks |
| `real_1HZ25V.json` | 1HZ25V | Datos reales de ticks |
| `real_1HZ50V.json` | 1HZ50V | Datos reales de ticks |
| `real_1HZ75V.json` | 1HZ75V | Datos reales de ticks |
| `real_1HZ100V.json` | 1HZ100V | Datos reales de ticks |
| `real_multi_symbol.json` | Múltiples | Datos multi-símbolo |
| `real_prices.json` | — | Precios genéricos |

---

## 9. Backtest (parámetros del backtest)

- `tp_pct` default: 0.005 (0.5% del precio)
- `sl_pct` default: 0.0025 (0.25% del precio)
- `multipliers` default: [100, 200, 300, 400, 500]
- `tp_pcts` default: [0.002, 0.005, 0.01]
- `sl_pcts` default: [0.001, 0.0025, 0.005]
- Modo: close-only (precio de cierre de cada tick)
- Duración máxima: según `max_hold` (35s = 35 ticks)

---

## 10. Notas para backtesting

1. El backtest usa fracciones del precio (`tp_pct`, `sl_pct`), mientras el bot live usa puntos absolutos (`tp_points`, `sl_points`). Para comparar, convertir: `tp_pct = tp_points / price`.
2. El RSI se calcula sobre ticks (no velas), con periodo 14.
3. El momentum es la diferencia de precio en los últimos 3 ticks.
4. Cooldown de 15s entre trades en índices sintéticos.
5. Duración máxima de posición: 35 segundos (max_hold).
6. El bot opera solo cuando no hay posición abierta.
7. Los mínimos de Deriv para `limit_order`: take_profit ≥ 0.10, stop_loss ≥ 0.21.
