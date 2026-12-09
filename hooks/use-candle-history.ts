'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import type { DerivWS } from '@deriv/core';
import type { Candle } from '@/lib/types';

const MAX_CANDLES = 5000;

interface CandleRaw {
  epoch: number;
  open: string;
  high: string;
  low: string;
  close: string;
}

function parseCandle(raw: CandleRaw): Candle {
  return {
    time: raw.epoch,
    open: parseFloat(raw.open),
    high: parseFloat(raw.high),
    low: parseFloat(raw.low),
    close: parseFloat(raw.close),
  };
}

function upsertCandle(history: Candle[], candle: Candle): Candle[] {
  const existingIndex = history.findIndex((item) => item.time === candle.time);
  const next = [...history];

  if (existingIndex >= 0) {
    next[existingIndex] = candle;
  } else {
    next.push(candle);
  }

  next.sort((a, b) => a.time - b.time);
  return next.slice(-MAX_CANDLES);
}

export interface CandleHistoryState {
  dataHistory: Candle[];
  isHistoryLoaded: boolean;
  latestCandle: Candle | null;
  error: string | null;
}

export function useCandleHistory(
  ws: DerivWS | null,
  symbol: string,
  granularity: number
): CandleHistoryState & {
  setGranularity: (g: number) => void;
  setSymbol: (s: string) => void;
} {
  const [dataHistory, setDataHistory] = useState<Candle[]>([]);
  const [isHistoryLoaded, setIsHistoryLoaded] = useState(false);
  const [latestCandle, setLatestCandle] = useState<Candle | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [localGranularity, setLocalGranularity] = useState(granularity);
  const [localSymbol, setLocalSymbol] = useState(symbol);
  const historyRef = useRef<Candle[]>([]);
  const unsubscribeRef = useRef<(() => void) | null>(null);

  const requestHistory = useCallback(async (
    wsInstance: DerivWS,
    sym: string,
    gran: number,
    isActive: () => boolean
  ) => {
    try {
      const response = await wsInstance.send<{ candles: CandleRaw[] }>({
        ticks_history: sym,
        end: 'latest',
        start: 1,
        style: 'candles',
        granularity: gran,
        adjust_start_time: 1,
      });

      if (!isActive()) return;

      if (response.candles && Array.isArray(response.candles)) {
        historyRef.current = response.candles.map(parseCandle).slice(-MAX_CANDLES);
        setDataHistory(historyRef.current);
        setLatestCandle(historyRef.current[historyRef.current.length - 1] ?? null);
        setIsHistoryLoaded(true);
      }
    } catch (err) {
      if (isActive()) {
        setError(err instanceof Error ? err.message : 'Failed to fetch candle history');
      }
    }
  }, []);

  const subscribeOHLC = useCallback(async (
    wsInstance: DerivWS,
    sym: string,
    gran: number,
    isActive: () => boolean
  ) => {
    try {
      const { unsubscribe } = await wsInstance.subscribe(
        { ticks_history: sym, granularity: gran, style: 'candles' },
        (data: Record<string, unknown>) => {
          if (!isActive() || data.msg_type !== 'ohlc' || !data.ohlc) return;

          const ohlc = data.ohlc as Record<string, unknown>;
          const newCandle: Candle = {
            time: ohlc.epoch as number,
            open: parseFloat(ohlc.open as string),
            high: parseFloat(ohlc.high as string),
            low: parseFloat(ohlc.low as string),
            close: parseFloat(ohlc.close as string),
          };

          historyRef.current = upsertCandle(historyRef.current, newCandle);
          setDataHistory(historyRef.current);
          setLatestCandle(historyRef.current[historyRef.current.length - 1] ?? null);
        }
      );

      // A symbol/granularity change can happen while subscribe() is pending.
      if (isActive()) {
        unsubscribeRef.current = unsubscribe;
      } else {
        unsubscribe();
      }
    } catch (err) {
      if (isActive()) {
        setError(err instanceof Error ? err.message : 'Failed to subscribe to OHLC');
      }
    }
  }, []);

  useEffect(() => {
    if (!ws || !localSymbol) return;

    let active = true;
    historyRef.current = [];
    setDataHistory([]);
    setLatestCandle(null);
    setIsHistoryLoaded(false);
    setError(null);

    const loadAndSubscribe = async () => {
      await requestHistory(ws, localSymbol, localGranularity, () => active);
      if (active) {
        await subscribeOHLC(ws, localSymbol, localGranularity, () => active);
      }
    };

    void loadAndSubscribe();

    return () => {
      active = false;
      if (unsubscribeRef.current) {
        unsubscribeRef.current();
        unsubscribeRef.current = null;
      }
    };
  }, [ws, localSymbol, localGranularity, requestHistory, subscribeOHLC]);

  return {
    dataHistory,
    isHistoryLoaded,
    latestCandle,
    error,
    setGranularity: setLocalGranularity,
    setSymbol: setLocalSymbol,
  };
}
