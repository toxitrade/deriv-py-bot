# Plan: Migración completa a Vercel (Frontend + Backend + Bot)

## ⚠️ Advertencia importante

**Vercel NO está diseñado para ejecutar bots de trading 24/7.** Es una plataforma serverless/edge para frontend y APIs de corta duración.

### Limitaciones de Vercel para un bot de trading:

| Característica | Vercel Hobby | Vercel Pro | Requisito del Bot |
|----------------|--------------|------------|-------------------|
| Tiempo de ejecución | 10s por request | 900s (15 min) | 24/7 continuo |
| WebSocket persistente | ❌ No soportado | ❌ No soportado | Sí (Deriv WebSocket) |
| Procesos en background | ❌ No | ❌ No | Sí |
| Cron jobs | 1 vez/día | Hasta 1/min | Cada pocos segundos |
| Estado entre requests | ❌ Stateless | ❌ Stateless | Sí (posición, martingale, etc.) |

**Conclusión:** El bot de trading NO puede correr en Vercel de forma confiable para trading en vivo. Necesitas un servidor persistente (Render, Railway, VPS, etc.) para el bot, y Vercel solo para el frontend.

---

## Opción A: Híbrido (Recomendado) — Estado actual

| Componente | Plataforma | Razón |
|------------|-----------|-------|
| Frontend (Next.js) | Vercel | Edge, rápido, gratuito |
| API proxy | Vercel | Middleware entre frontend y bot |
| Bot Python (trading) | Render | WebSocket persistente, 24/7 |
| Almacenamiento (config, trades) | Vercel Blob | Compartido entre frontend y bot |
| Uptime pinger | Systemd local | Mantiene Render despierto |

**Estado:** ✅ Ya implementado y funcionando.

---

## Opción B: Todo en Render

| Componente | Plataforma | Razón |
|------------|-----------|-------|
| Frontend + Backend | Render | Todo en uno, WebSocket persistente |
| Bot Python | Render | Mismo servicio que el backend |
| Almacenamiento | Render Disk o Redis | Persistencia |

**Ventaja:** Menos plataformas que mantener, WebSocket nativo.

**Desventaja:** Render free tier se duerme, necesita uptime bot.

---

## Opción C: Todo en Railway

| Componente | Plataforma | Razón |
|------------|-----------|-------|
| Frontend + Backend + Bot | Railway | Soporte nativo para WebSocket, procesos largos, deploy automático |

**Ventaja:** Railway soporta procesos de fondo y WebSocket mejor que Render/Vercel.

**Desventaja:** Pago después de trial gratuito.

---

## Plan de migración (si eliges Opción B o C)

### Fase 1: Preparar el backend para Render/Railway

1. Unificar FastAPI + bot en un solo servicio
2. Agregar WebSocket endpoint para el frontend
3. Configurar variables de entorno (DERIV_TOKEN, etc.)
4. Probar en local

### Fase 2: Mover frontend a la plataforma elegida

1. Desplegar Next.js en la plataforma
2. Configurar variables de entorno (API_URL)
3. Probar conexión frontend ↔ backend

### Fase 3: Configurar almacenamiento compartido

1. Crear base de datos (Redis/Postgres) para config y trades
2. Configurar ambos servicios para leer/escribir desde la BD

### Fase 4: Configurar uptime

1. Si usas Render free: mantener uptime bot local o servicio externo
2. Si usas Railway/Render paid: no necesario

---

## Recomendación

**Mantén la arquitectura actual (Opción A Híbrido):**

- **Vercel** para el frontend (ya funciona, es gratuito y rápido)
- **Render** para el bot de Python (WebSocket persistente, 24/7)
- **Vercel Blob** para configuración compartida
- **Systemd local** para el uptime bot

Esta es la arquitectura más estable y económica. Mover el bot a Vercel no es viable técnicamente.

---

## Archivos del plan

- `/home/salmarina/deriv-py-bot/plan_vercel_render.md` — Plan actual (híbrido)
- `main.py` — Backend FastAPI en Render
- `bot_python/bot_1hz50v.py` — Bot de trading en Render
- `app/dashboard/page.tsx` — Frontend en Vercel
- `.env` — Variables de entorno locales
- `.env.local` — Variables de Vercel (Blob token)

¿Quieres que proceda con alguna de estas opciones o prefieres mantener la arquitectura híbrida actual?
