'use client';

import * as React from 'react';

export type LogLevel = 'debug' | 'info' | 'warn' | 'error' | 'success';

export interface LogEntry {
  id: number;
  time: string;
  level: LogLevel;
  message: string;
  source?: string;
}

const LEVEL_STYLE: Record<LogLevel, string> = {
  debug: 'text-gray-400 bg-gray-700/30',
  info: 'text-blue-400 bg-blue-500/10',
  warn: 'text-yellow-400 bg-yellow-500/10',
  error: 'text-red-400 bg-red-500/10',
  success: 'text-green-400 bg-green-500/10',
};

const POLL_INTERVAL_MS = 3000;

export function DebugLog() {
  const [logs, setLogs] = React.useState<LogEntry[]>([]);
  const [isMounted, setIsMounted] = React.useState(false);

  React.useEffect(() => {
    setIsMounted(true);

    const fetchLogs = async () => {
      if (!isMounted) return;
      try {
        const res = await fetch('/api/logs?lines=100', { cache: 'no-store' });
        if (!res.ok) return;
        const data = await res.json();
        const rawLogs: string[] = Array.isArray(data.logs) ? data.logs : [];
        if (typeof data.logs === 'string') {
          const lines = (data.logs as string).split('\n').filter(Boolean);
          const parsed = lines.map((line, i) => {
            const level: LogLevel = line.includes('ERROR') ? 'error' :
              line.includes('WARN') ? 'warn' :
              line.includes('INFO') ? 'info' :
              line.includes('DEBUG') ? 'debug' : 'info';
            const sourceMatch = line.match(/\[(\w+)\]/);
            return {
              id: i,
              time: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
              level,
              message: line.trim(),
              source: sourceMatch ? sourceMatch[1] : undefined,
            };
          });
          setLogs(parsed);
        }
      } catch {
        // silencioso
      }
    };

    fetchLogs();
    const timer = setInterval(fetchLogs, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isMounted]);

  return (
    <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
      <div className="flex justify-between items-center mb-2">
        <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
          Debug Log — Render Bot
        </h2>
      </div>
      <div className="h-48 overflow-y-auto font-mono text-xs bg-black/20 rounded border border-gray-800/50 p-2 space-y-0.5">
        {logs.length === 0 ? (
          <div className="text-center text-gray-500 py-4">
            Sin logs aún — inicia el bot en Render para ver conexiones
          </div>
        ) : (
          logs.map((log) => (
            <div key={log.id} className="flex gap-2">
              <span className="text-gray-500 shrink-0 w-24 text-[10px]">
                {log.time}
              </span>
              <span
                className={`px-1 py-0.5 rounded text-[9px] font-bold shrink-0 ${LEVEL_STYLE[log.level]}`}
              >
                {log.level.toUpperCase()}
              </span>
              {log.source && (
                <span className="text-gray-600 shrink-0 text-[9px] w-16">
                  [{log.source}]
                </span>
              )}
              <span className="text-[11px] text-gray-200 truncate">
                {log.message}
              </span>
            </div>
          ))
        )}
      </div>
    </section>
  );
}