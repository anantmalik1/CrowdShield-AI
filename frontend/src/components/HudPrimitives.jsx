import React, { useEffect, useRef, useState } from 'react';

/**
 * Smooth rolling numeric counter for tactical HUD telemetry readouts.
 */
export function AnimatedNumber({ value, decimals = 0, suffix = '', prefix = '', className = '' }) {
  const target = Number.isFinite(Number(value)) ? Number(value) : 0;
  const [display, setDisplay] = useState(target);
  const currentRef = useRef(target);

  useEffect(() => {
    const startVal = currentRef.current;
    const diff = target - startVal;
    if (Math.abs(diff) < 0.0001) {
      currentRef.current = target;
      setDisplay(target);
      return undefined;
    }

    let rafId = null;
    const duration = 360;
    const startTime = performance.now();

    const step = (now) => {
      const t = Math.min(1, (now - startTime) / duration);
      // Cubic ease-out
      const eased = 1 - Math.pow(1 - t, 3);
      const next = startVal + diff * eased;
      currentRef.current = next;
      setDisplay(next);
      if (t < 1) {
        rafId = requestAnimationFrame(step);
      } else {
        currentRef.current = target;
        setDisplay(target);
      }
    };

    rafId = requestAnimationFrame(step);
    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, [target]);

  const formatted = Number.isFinite(display) ? display.toFixed(decimals) : (0).toFixed(decimals);
  return (
    <span className={`tabular-nums ${className}`}>
      {prefix}
      {formatted}
      {suffix}
    </span>
  );
}

const BRACKET_TONES = {
  cyan: 'border-cyan-400/70',
  amber: 'border-amber-400/80',
  red: 'border-red-500/90',
  emerald: 'border-emerald-400/70',
};

/**
 * Animated tactical HUD corner brackets.
 */
export function HudCorners({ tone = 'cyan', size = 'w-2.5 h-2.5' }) {
  const borderCls = BRACKET_TONES[tone] || BRACKET_TONES.cyan;
  return (
    <>
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute top-0 left-0 ${size} border-t-2 border-l-2 rounded-tl-sm ${borderCls} hud-corner-glow`}
      />
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute top-0 right-0 ${size} border-t-2 border-r-2 rounded-tr-sm ${borderCls} hud-corner-glow`}
      />
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute bottom-0 left-0 ${size} border-b-2 border-l-2 rounded-bl-sm ${borderCls} hud-corner-glow`}
      />
      <span
        aria-hidden="true"
        className={`pointer-events-none absolute bottom-0 right-0 ${size} border-b-2 border-r-2 rounded-br-sm ${borderCls} hud-corner-glow`}
      />
    </>
  );
}

/**
 * Frosted glass sci-fi tactical panel container.
 */
export function HudPanel({
  children,
  className = '',
  tone = 'cyan',
  scanline = false,
}) {
  const ringBorder =
    tone === 'red'
      ? 'border-red-500/40 shadow-[0_0_28px_rgba(239,68,68,0.16)]'
      : tone === 'amber'
      ? 'border-amber-500/35 shadow-[0_0_24px_rgba(245,158,11,0.12)]'
      : 'border-cyan-500/20 shadow-[0_0_28px_rgba(6,182,212,0.08)]';

  return (
    <div className={`relative rounded-xl border hud-panel overflow-hidden ${ringBorder} ${className}`}>
      <HudCorners tone={tone} />
      {scanline && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-1/4 hud-scanline z-10"
        />
      )}
      {children}
    </div>
  );
}
