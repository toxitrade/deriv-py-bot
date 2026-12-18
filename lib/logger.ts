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

class Logger {
  private logs: LogEntry[] = [];
  private listeners: Set<(logs: LogEntry[]) => void> = new Set();
  private logIdCounter = 0;
  private maxLogs = 200;

  private addLog(level: LogLevel, message: string, source?: string) {
    const entry: LogEntry = {
      id: ++this.logIdCounter,
      time: new Date().toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      level,
      message,
      source,
    };
    this.logs = [entry, ...this.logs].slice(0, this.maxLogs);
    this.listeners.forEach(cb => cb([...this.logs]));
  }

  debug(message: string, source?: string) { this.addLog('debug', message, source); }
  info(message: string, source?: string) { this.addLog('info', message, source); }
  warn(message: string, source?: string) { this.addLog('warn', message, source); }
  error(message: string, source?: string) { this.addLog('error', message, source); }
  success(message: string, source?: string) { this.addLog('success', message, source); }

  subscribe(callback: (logs: LogEntry[]) => void): () => void {
    this.listeners.add(callback);
    callback([...this.logs]);
    return () => this.listeners.delete(callback);
  }

  getLogs(): LogEntry[] {
    return [...this.logs];
  }

  clearLogs() {
    this.logs = [];
    this.listeners.forEach(cb => cb([]));
  }
}

export const logger = new Logger();

export function useLogger() {
  const [logs, setLogs] = React.useState<LogEntry[]>([]);
  React.useEffect(() => {
    const unsub = logger.subscribe(setLogs);
    return unsub;
  }, []);
  return { logs, logger, clearLogs: () => logger.clearLogs() };
}