'use client';
import { useEffect, useRef, useState } from 'react';

const STORAGE_KEY = 'floating-clock-pos';

export default function FloatingClock() {
  const [pos, setPos] = useState({ x: 20, y: 20 });
  const [time, setTime] = useState('');
  const dragging = useRef(false);
  const offset = useRef({ x: 0, y: 0 });

  useEffect(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      try { setPos(JSON.parse(saved)); } catch {}
    }
    const tick = () => {
      const d = new Date();
      setTime(d.toLocaleTimeString('es-AR', { timeZone: 'America/Argentina/Buenos_Aires', hour: '2-digit', minute: '2-digit', second: '2-digit' }));
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);

  const onDown = (e: React.MouseEvent | React.TouchEvent) => {
    dragging.current = true;
    const clientX = 'touches' in e ? e.touches[0].clientX : e.clientX;
    const clientY = 'touches' in e ? e.touches[0].clientY : e.clientY;
    offset.current = { x: clientX - pos.x, y: clientY - pos.y };
  };

  useEffect(() => {
    const onMove = (e: MouseEvent | TouchEvent) => {
      if (!dragging.current) return;
      const clientX = 'touches' in e ? (e as TouchEvent).touches[0].clientX : (e as MouseEvent).clientX;
      const clientY = 'touches' in e ? (e as TouchEvent).touches[0].clientY : (e as MouseEvent).clientY;
      const newPos = { x: clientX - offset.current.x, y: clientY - offset.current.y };
      setPos(newPos);
    };
    const onUp = () => {
      if (dragging.current) {
        dragging.current = false;
        setPos(p => { localStorage.setItem(STORAGE_KEY, JSON.stringify(p)); return p; });
      }
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    window.addEventListener('touchmove', onMove);
    window.addEventListener('touchend', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      window.removeEventListener('touchmove', onMove);
      window.removeEventListener('touchend', onUp);
    };
  }, []);

  return (
    <div
      onMouseDown={onDown}
      onTouchStart={onDown}
      style={{ position: 'fixed', left: pos.x, top: pos.y, zIndex: 9999, cursor: 'move', userSelect: 'none' }}
      className="bg-gray-800/90 border border-gray-600 rounded-lg px-3 py-1.5 text-xs font-mono text-green-400 shadow-lg"
    >
      {time} GMT-3
    </div>
  );
}
