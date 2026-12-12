import { useCallback, useEffect, useRef } from 'react';

/**
 * Web Audio API tactical alarm siren & confirmation chime controller.
 * Explicitly unlocks AudioContext on user gesture to satisfy browser autoplay rules.
 */
export function useAlertSiren({ active, armed, muted }) {
  const ctxRef = useRef(null);
  const timerRef = useRef(null);

  const ensureContext = useCallback(() => {
    if (typeof window === 'undefined') return null;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return null;
    if (!ctxRef.current || ctxRef.current.state === 'closed') {
      ctxRef.current = new AudioCtx();
    }
    if (ctxRef.current.state === 'suspended') {
      ctxRef.current.resume().catch(() => {});
    }
    return ctxRef.current;
  }, []);

  const playConfirmationChime = useCallback(() => {
    const ctx = ensureContext();
    if (!ctx) return;
    try {
      const now = ctx.currentTime;
      const playNote = (freq, startOffset, duration) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, now + startOffset);
        gain.gain.setValueAtTime(0.001, now + startOffset);
        gain.gain.exponentialRampToValueAtTime(0.08, now + startOffset + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + startOffset);
        osc.stop(now + startOffset + duration + 0.02);
      };
      playNote(523.25, 0.0, 0.14);
      playNote(783.99, 0.12, 0.22);
    } catch {
      // Ignore audio errors
    }
  }, [ensureContext]);

  const playEmergencyBurst = useCallback(() => {
    const ctx = ensureContext();
    if (!ctx || ctx.state !== 'running') return;
    try {
      const now = ctx.currentTime;
      const filter = ctx.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.setValueAtTime(2200, now);

      const master = ctx.createGain();
      master.gain.setValueAtTime(0.001, now);
      master.gain.exponentialRampToValueAtTime(0.09, now + 0.04);
      master.gain.setValueAtTime(0.085, now + 0.82);
      master.gain.exponentialRampToValueAtTime(0.001, now + 0.96);

      filter.connect(master);
      master.connect(ctx.destination);

      // Dual-oscillator Hi-Lo tactical emergency siren
      const oscMain = ctx.createOscillator();
      const oscSub = ctx.createOscillator();
      oscMain.type = 'sawtooth';
      oscSub.type = 'triangle';

      // Two-tone sweep: Hi (980Hz) -> Lo (720Hz) -> Hi (980Hz)
      oscMain.frequency.setValueAtTime(720, now);
      oscMain.frequency.exponentialRampToValueAtTime(980, now + 0.22);
      oscMain.frequency.setValueAtTime(980, now + 0.45);
      oscMain.frequency.exponentialRampToValueAtTime(720, now + 0.68);
      oscMain.frequency.exponentialRampToValueAtTime(960, now + 0.92);

      oscSub.frequency.setValueAtTime(360, now);
      oscSub.frequency.exponentialRampToValueAtTime(490, now + 0.22);
      oscSub.frequency.setValueAtTime(490, now + 0.45);
      oscSub.frequency.exponentialRampToValueAtTime(360, now + 0.68);
      oscSub.frequency.exponentialRampToValueAtTime(480, now + 0.92);

      oscMain.connect(filter);
      oscSub.connect(filter);

      oscMain.start(now);
      oscSub.start(now);
      oscMain.stop(now + 0.98);
      oscSub.stop(now + 0.98);
    } catch {
      // Ignore autoplay errors until user gesture unlocks AudioContext
    }
  }, [ensureContext]);

  useEffect(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (!active || !armed || muted) return undefined;

    playEmergencyBurst();
    timerRef.current = setInterval(playEmergencyBurst, 1050);

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [active, armed, muted, playEmergencyBurst]);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (ctxRef.current && ctxRef.current.state !== 'closed') {
        ctxRef.current.close().catch(() => {});
      }
    };
  }, []);

  return {
    unlockAudio: ensureContext,
    playConfirmationChime,
  };
}
