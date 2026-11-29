'use client';

import { useState, useEffect, useCallback } from 'react';

const RENDER_API = 'https://deriv-py-bot.onrender.com';

export default function DashboardPage() {
  const [status, setStatus] = useState<any>(null);
  const [metrics, setMetrics] = useState<any>(null);
  const [trades, setTrades] = useState<any[]>([]);
  const [darkMode, setDarkMode] = useState(true);
  const [alert, setAlert] = useState<{ msg: string; type: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem('deriv_bot_theme');
    const initial = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
    setDarkMode(initial);
    document.documentElement.classList.toggle('dark', initial);
    document.documentElement.classList.toggle('light', !initial);
  }, []);

  useEffect(() => {
    localStorage.setItem('deriv_bot_theme', darkMode ? 'dark' : 'light');
    document.documentElement.classList.toggle('dark', darkMode);
    document.documentElement.classList.toggle('light', !darkMode);
  }, [darkMode]);

  const fetchApi = useCallback(async (path: string) => {
    const res = await fetch(`${RENDER_API}${path}`, { cache: 'no-store', mode: 'cors' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  }, []);

  const loadAll = useCallback(async () => {
    try {
      const [s, sig] = await Promise.all([
        fetchApi('/status'),
        fetchApi('/signals'),
      ]);
      setLoadError(null);
      setStatus(s);

      // Trades desde /status
      const rawTrades = Array.isArray(s.trades) ? s.trades : [];
      const processed = rawTrades.map((t: any) => ({
        id: t.contract_id || t.timestamp || '',
        symbol: t.symbol || 'N/A',
        side: t.side || 'N/A',
        entry: t.entry_price != null ? Number(t.entry_price) : 0,
        exit: t.exit_price != null ? Number(t.exit_price) : 0,
        stake: t.stake != null ? Number(t.stake) : 0,
        pnl: t.pnl != null ? Number(t.pnl) : 0,
        resultado: t.win === true ? 'WIN' : t.win === false ? 'LOSS' : '--',
        timestamp: t.entry_time || t.timestamp || '',
        win: t.win,
      }));
      setTrades(processed);

      // Métricas desde trades cerrados
      const closed = processed.filter((t) => t.win !== null && t.win !== undefined);
      const wins = closed.filter((t) => t.win === true).length;
      const losses = closed.filter((t) => t.win === false).length;
      const total = wins + losses;
      const totalPnL = closed.reduce((acc: number, t: any) => acc + (t.pnl || 0), 0);
      setMetrics({
        totalTrades: total,
        wins,
        losses,
        winRate: total > 0 ? (wins / total) * 100 : 0,
        totalPnL,
        winLossRatio: losses > 0 ? wins / losses : total > 0 ? wins : 0,
      });

      // Última señal desde /signals
      const sig = sig as any;
      setStatus((prev) => ({
        ...prev,
        last_signal: {
          side: sig?.side || 'N/A',
          price: sig?.entry_price != null ? Number(sig.entry_price) : 0,
          hma: s.last_hma != null ? Number(s.last_hma) : 0,
          timestamp: sig?.entry_time || last?.entry_time || '-',
        },
      }));
    } catch (e: any) {
      setLoadError(`No se puede conectar con Render: ${e.message}`);
      setStatus(null);
      setMetrics(null);
    }
  }, [fetchApi]);

  useEffect(() => {
    loadAll();
    const iv = setInterval(loadAll, 10000);
    return () => clearInterval(iv);
  }, [loadAll]);

  const startStop = async (action: 'start' | 'stop') => {
    try {
      const res = await fetch(`${RENDER_API}/${action}`, {
        method: 'POST',
        mode: 'cors',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setAlert({ msg: data.status || `${action} completado`, type: 'success' });
      setLoadError(null);
      await new Promise(r => setTimeout(r, 1000));
      await loadAll();
    } catch (e: any) {
      setAlert({ msg: `Error ${action}: ${e.message}`, type: 'error' });
    }
  };

  const pnlColor = (v: number) => (v >= 0 ? 'text-green-400' : 'text-red-400');
  const safeNum = (v: any, def = 0) => {
    return v != null && !isNaN(v) ? Number(v) : def;
  };
  const fmt = (ts?: string) => {
    if (!ts) return '-';
    try { return new Date(ts).toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }); } catch { return ts; }
  };

  const statCard = (title: string, value: string | number, color: string) => (
    <div className="bg-gray-700/50 border border-gray-600 rounded-lg p-3">
      <div className="text-[10px] text-gray-400 uppercase tracking-wider">{title}</div>
      <div className={`font-bold ${color}`}>{value}</div>
    </div>
  );

  return (
    <div className="min-h-screen bg-gray-900 text-gray-100 font-sys text-sm antialiased transition-colors duration-300 overflow-y-auto">
      <header className="bg-gray-800 border-b border-gray-700 p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 sticky top-0 z-50">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded bg-gradient-to-br from-green-500 to-emerald-700 flex items-center justify-center">
            <span className="text-xs font-bold text-white">B</span>
          </div>
          <h1 className="text-lg font-bold tracking-tight">Deriv Bot</h1>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setDarkMode(!darkMode)}
            className="p-2 rounded bg-gray-700 hover:bg-gray-600 text-gray-300 sm:hidden md:block"
            title={darkMode ? 'Modo claro' : 'Modo oscuro'}
          >
            {darkMode ? '☀️' : '🌙'}
          </button>
          <div className="flex gap-1 sm:gap-2">
            <button
              onClick={() => startStop('start')}
              disabled={status === null ? true : status?.bot_running}
              className={`px-3 py-1.5 rounded-lg font-semibold text-xs sm:text-sm ${status === null || status?.bot_running ? 'bg-gray-600 text-gray-300 cursor-not-allowed' : 'bg-green-600 text-white hover:bg-green-500'}`}
            >
              {status === null ? 'Cargando…' : 'Iniciar'}
            </button>
            <button
              onClick={() => startStop('stop')}
              disabled={status === null ? true : !status?.bot_running}
              className={`px-3 py-1.5 rounded-lg font-semibold text-xs sm:text-sm ${status === null || !status?.bot_running ? 'bg-gray-600 text-gray-300 cursor-not-allowed' : 'bg-red-600 text-white hover:bg-red-500'}`}
            >
              {status === null ? 'Cargando…' : 'Detener'}
            </button>
          </div>
        </div>
      </header>

      {loadError && (
        <div className="mx-4 mb-2 p-3 rounded-lg border border-red-500/50 bg-red-500/10 text-red-400 text-xs">
          {loadError}
        </div>
      )}

      {alert && (
        <div className="mx-4 mb-2 p-3 rounded-lg border flex items-center gap-2 text-sm ${
          alert.type === 'success' ? 'bg-green-500/10 border-green-500/50 text-green-400' : 'bg-red-500/10 border-red-500/50 text-red-400'
        }}">
          {alert.msg}
        </div>
      )}

      {status === null && (
        <div className="mx-4 mt-2 p-4 bg-gray-800/50 rounded border border-gray-700 text-center text-sm text-gray-400">
          Conectando con Render…
        </div>
      )}

      {status !== null && (
        <main className="mx-4 pb-6 space-y-4 min-h-[calc(100vh-250px)] overflow-y-auto">
          {/* Estado */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Estado del Bot</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Estado</div>
                <div className={`font-bold ${status?.bot_running ? 'text-green-400' : 'text-red-400'}`}>
                  {status?.bot_running ? 'ACTIVO' : 'DETENIDO'}
                </div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Símbolo</div>
                <div className="font-bold text-blue-300">{status?.current_symbol || 'N/A'}</div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Balance</div>
                <div className={`font-bold ${pnlColor(safeNum(status?.balance))}`}>
                  ${safeNum(status?.balance).toFixed(2)}
                </div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">PnL Diario</div>
                <div className={`font-bold ${pnlColor(safeNum(status?.daily_pnl))}`}>
                  ${safeNum(status?.daily_pnl).toFixed(2)}
                </div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Hora Inicio</div>
                <div className="font-bold text-gray-200">{fmt(status?.session_start_balance !== undefined ? new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' }) : '-')}</div>
              </div>
            </div>
          </section>

          {/* Señal */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Última Señal</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              <div>
                <div className="text-[10px] text-gray-400">Tipo</div>
                <div className={`font-bold capitalize ${status?.last_signal?.side === 'CALL' ? 'text-blue-400' : 'text-pink-400'}`}>
                  {status?.last_signal?.side || 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-gray-400">Precio</div>
                <div className="font-bold text-gray-200">
                  {safeNum(status?.last_signal?.price).toFixed(2)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-gray-400">HMA</div>
                <div className="font-bold text-gray-200">
                  {safeNum(status?.last_signal?.hma).toFixed(2)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-gray-400">Hora</div>
                <div className="font-bold text-gray-200">{fmt(status?.last_signal?.timestamp)}</div>
              </div>
            </div>
          </section>

          {/* Métricas */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Métricas</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Total Trades</div>
                <div className="font-bold text-blue-300">{metrics?.totalTrades ?? 0}</div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Ganados</div>
                <div className="font-bold text-green-400">{metrics?.wins ?? 0}</div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Perdidos</div>
                <div className="font-bold text-red-400">{metrics?.losses ?? 0}</div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Win Rate</div>
                <div className="font-bold text-yellow-400">
                  ${safeNum(metrics?.winRate).toFixed(1)}%
                </div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">PnL Total</div>
                <div className={`font-bold ${pnlColor(safeNum(metrics?.totalPnL))}`}>
                  ${safeNum(metrics?.totalPnL).toFixed(2)}
                </div>
              </div>
              <div className="bg-gray-700/50 rounded p-3">
                <div className="text-[10px] text-gray-400">Ratio W/L</div>
                <div className="font-bold text-purple-400">
                  {safeNum(metrics?.winLossRatio).toFixed(2)}
                </div>
              </div>
            </div>
          </section>

          {/* Configuración */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Configuración</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div>
                <label className="block text-[10px] text-gray-400 mb-1">Símbolo</label>
                <input type="text" defaultValue={status?.current_symbol || '1HZ50V'} className="w-full bg-gray-700 border border-gray-600 rounded px-2 py-1.5 text-xs focus:ring-2 focus:ring-green-500 outline-none" />
              </div>
              <div>
                <label className="block text-[10px] text-gray-400 mb-1">Stake (USD)</label>
                <input type="number" step="0.01" defaultValue={0.5} className="w-full bg-gray-700 border border-gray-600 rounded px-2 py-1.5 text-xs focus:ring-2 focus:ring-green-500 outline-none" />
              </div>
              <div>
                <label className="block text-[10px] text-gray-400 mb-1">HMA Period</label>
                <input type="number" defaultValue={150} className="w-full bg-gray-700 border border-gray-600 rounded px-2 py-1.5 text-xs focus:ring-2 focus:ring-green-500 outline-none" />
              </div>
              <div>
                <label className="block text-[10px] text-gray-400 mb-1">Duración (min)</label>
                <input type="number" defaultValue={1} className="w-full bg-gray-700 border border-gray-600 rounded px-2 py-1.5 text-xs focus:ring-2 focus:ring-green-500 outline-none" />
              </div>
            </div>
          </section>

          {/* Trades */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <div className="flex justify-between items-center mb-2">
              <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Historial de Trades</h2>
              <span className="text-[10px] text-gray-500">{trades.length} trades</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-[10px]">
                <thead>
                  <tr className="text-gray-400 border-b border-gray-700">
                    <th className="text-left p-1.5">Hora</th>
                    <th className="text-left p-1.5">Símbolo</th>
                    <th className="text-left p-1.5">Tipo</th>
                    <th className="text-right p-1.5">Entrada</th>
                    <th className="text-right p-1.5">Salida</th>
                    <th className="text-right p-1.5">Stake</th>
                    <th className="text-right p-1.5">PnL</th>
                    <th className="text-center p-1.5">Resultado</th>
                  </tr>
                </thead>
                <tbody>
                  {trades.length === 0 ? (
                    <tr><td colSpan="8" className="p-3 text-center text-gray-500">Sin trades</td></tr>
                  ) : (
                    trades.map((t: any) => (
                      <tr key={t.id || t.timestamp} className="border-b border-gray-700/50">
                        <td className="p-1.5 text-gray-300">{t.timestamp || '-'}</td>
                        <td className="p-1.5 text-gray-300">{t.symbol || 'N/A'}</td>
                        <td className="p-1.5 text-gray-300 capitalize">{t.side || 'N/A'}</td>
                        <td className="text-right p-1.5 text-gray-300">{safeNum(t.entry).toFixed(2)}</td>
                        <td className="text-right p-1.5 text-gray-300">{safeNum(t.exit).toFixed(2)}</td>
                        <td className="text-right p-1.5 text-gray-300">{safeNum(t.stake).toFixed(2)}</td>
                        <td className={`text-right p-1.5 font-bold ${pnlColor(safeNum(t.pnl))}`}>
                          {safeNum(t.pnl).toFixed(2)}
                        </td>
                        <td className="text-center p-1.5">
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${t.resultado === 'WIN' ? 'bg-green-500/20 text-green-400' : t.resultado === 'LOSS' ? 'bg-red-500/20 text-red-400' : 'bg-gray-600 text-gray-400'}`}>
                            {t.resultado}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Log */}
          <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
            <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Log del Bot</h2>
            <div className="h-32 overflow-y-auto font-mono text-[10px] bg-gray-950 p-2 rounded border border-gray-700">
              {logs.length === 0 ? <p className="text-gray-500 italic">Sin logs disponibles</p> : logs.map((l, i) => <div key={i} className="mb-1 text-gray-300">{l}</div>)}
            </div>
          </section>
        </main>
      )}

      <footer className="mx-4 pt-4 pb-6 border-t border-gray-700 text-center">
        <p className="text-[10px] text-gray-500">Deriv Bot • Datos en tiempo real desde Render • {new Date().toLocaleTimeString('es-AR')}</p>
      </footer>
    </div>
  );
}
