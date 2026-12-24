"use client";
import { useEffect, useState } from 'react';
import { MultiplierDashboardPage } from './page-multiplier';
import { BinaryDashboardPage } from './page-binary';

export default function DashboardPage() {
  const [mode, setMode] = useState<'multiplier' | 'binary' | null>(null);

  useEffect(() => {
    fetch('https://deriv-py-bot.onrender.com/config', { cache: 'no-store' })
      .then((r) => r.json())
      .then((cfg: any) => setMode(cfg.mode === 'binary' ? 'binary' : 'multiplier'))
      .catch(() => setMode('multiplier'));
  }, []);

  if (!mode) return null;

  return mode === 'binary' ? <BinaryDashboardPage /> : <MultiplierDashboardPage />;
}
