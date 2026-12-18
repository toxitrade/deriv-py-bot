'use client';

import * as React from 'react';
import { useLogger, type LogEntry, type LogLevel } from '@/lib/logger';

export function DebugLog() {
  const { logs, clearLogs } = useLogger();

  const LEVEL_STYLE: Record<LogLevel, string> = {
    debug: 'text-gray-400 bg-gray-700/30',
    info: 'text-blue-400 bg-blue-500/10',
    warn: 'text-yellow-400 bg-yellow-500/10',
    error: 'text-red-400 bg-red-500/10',
    success: 'text-green-400 bg-green-500/10',
  };

  return (
    <section className="bg-gray-800 border border-gray-700 rounded-xl p-3">
      <div className="flex justify-between items-center mb-2">
        <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
          Debug Log
        </h2>
        <button
          onClick={clearLogs}
          className="text-[10px] text-red-500 hover:text-red-400 underline"
        >
          Limpiar
        </button>
      </div>
      <div className="h-48 overflow-y-auto font-mono text-xs bg-black/20 rounded border border-gray-800/50 p-2 space-y-0.5">
        {logs.length === 0 ? (
          <div className="text-center text-gray-500 py-4">
            Sin logs aún — inicia el bot para ver conexiones
          </div>
        ) : (
          logs.map((log: LogEntry) => (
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