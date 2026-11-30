# Plan: Dashboard UX mejoras (refresh 1s señales/indicadores, trades on open/close, reloj flotante GMT-3)

**Goal:** Actualizar el dashboard para refrescar señal e indicadores cada 1s, refrescar lista de trades al abrir/cerrar operación, y agregar reloj flotante draggable en GMT-3.

**Architecture:** Client component con polling 1s para `/signals` y `/status`; trades se refrescan en cada ciclo. Reloj flotante con `position: fixed`, drag via mouse/touch handlers.

**Tech Stack:** Next.js (App Router), React, Tailwind.

---

## Tasks

### Task 1: Convertir dashboard a client component con polling 1s
- Modify: `app/dashboard/page.tsx` → client component con `useEffect` + `setInterval(1000)` llamando `/status` y `/signals`.
- Mantener SSR inicial.

### Task 2: Refrescar trades al abrir/cerrar
- En el mismo polling, actualizar `trades` cuando cambie count o último trade.

### Task 3: Reloj flotante draggable GMT-3
- Crear `components/dashboard/FloatingClock.tsx`: reloj con `Intl.DateTimeFormat('es-AR', { timeZone: 'America/Argentina/Buenos_Aires' })`, actualización 1s, drag con mouse/touch, posición persistida en localStorage.

### Task 4: Integrar reloj en dashboard
- Importar FloatingClock en dashboard.

## Verificación
- `npm run build`, `npx tsc --noEmit`.
- Probar drag en viewport.

## Riesgos
- Polling 1s puede ser pesado; usar abort controller.
- GMT-3 = America/Argentina/Buenos_Aires (sin DST).

---
Plan guardado para ejecución posterior.