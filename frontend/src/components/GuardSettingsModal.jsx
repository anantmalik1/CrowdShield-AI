import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2, Eye, EyeOff, Info, KeyRound, Phone, Save, Send, ShieldCheck, Sliders, UserCheck, X } from 'lucide-react';
import { HudCorners } from './HudPrimitives.jsx';
import { apiUrl } from '../config/api.js';

export default function GuardSettingsModal({
  isOpen,
  onClose,
  activeCam,
  onSettingsSaved,
  onTestAlertDispatched,
}) {
  const [guardName, setGuardName] = useState('Control Room Guard');
  const [guardPhone, setGuardPhone] = useState('');
  const [telegramToken, setTelegramToken] = useState('');
  const [maskedToken, setMaskedToken] = useState('');
  const [showToken, setShowToken] = useState(false);
  const [telegramChatId, setTelegramChatId] = useState('');
  const [cooldownSeconds, setCooldownSeconds] = useState(120);
  const [criticalThreshold, setCriticalThreshold] = useState(85);
  const [dispatchMode, setDispatchMode] = useState('DRY_RUN');
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    if (!isOpen) return;
    setFeedback(null);
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(apiUrl('/api/settings/alerts'));
        if (!res.ok || cancelled) return;
        const data = await res.json();
        setGuardName(data.guard_name || 'Control Room Guard');
        setGuardPhone(data.guard_phone || '');
        setMaskedToken(data.telegram_bot_token_masked || '');
        setTelegramToken('');
        setTelegramChatId(data.telegram_chat_id || '');
        setCooldownSeconds(Number(data.cooldown_seconds ?? 120));
        setCriticalThreshold(Number(data.critical_threshold ?? 85));
        setDispatchMode(data.dispatch_mode || 'DRY_RUN');
      } catch {
        // Ignore network errors while loading
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isOpen]);

  const saveSettings = async ({ clearTelegram = false } = {}) => {
    setSaving(true);
    setFeedback(null);
    try {
      const payload = {
        guard_name: guardName,
        guard_phone: guardPhone,
        telegram_chat_id: telegramChatId,
        cooldown_seconds: Number(cooldownSeconds),
        critical_threshold: Number(criticalThreshold),
        clear_telegram: clearTelegram,
      };
      if (!clearTelegram && telegramToken.trim()) {
        payload.telegram_bot_token = telegramToken.trim();
      }
      const res = await fetch(apiUrl('/api/settings/alerts'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setFeedback({ type: 'error', text: err.detail || 'Failed to save settings.' });
        return null;
      }
      const saved = await res.json();
      setDispatchMode(saved.dispatch_mode || 'DRY_RUN');
      setMaskedToken(saved.telegram_bot_token_masked || '');
      if (clearTelegram) {
        setTelegramToken('');
        setTelegramChatId('');
      } else {
        setTelegramToken('');
      }
      setFeedback({
        type: 'success',
        text: `Settings saved to .env & active runtime (${saved.dispatch_mode}).`,
      });
      if (typeof onSettingsSaved === 'function') {
        onSettingsSaved(saved);
      }
      return saved;
    } catch {
      setFeedback({ type: 'error', text: 'Backend unreachable while saving alert settings.' });
      return null;
    } finally {
      setSaving(false);
    }
  };

  const handleSaveSubmit = async (e) => {
    e.preventDefault();
    await saveSettings();
  };

  const handleSendTestToGuard = async () => {
    setTesting(true);
    setFeedback(null);
    try {
      const saved = await saveSettings();
      if (!saved) return;
      const res = await fetch(apiUrl('/api/alerts/test'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ camera_id: activeCam || 'cam_01' }),
      });
      if (!res.ok) {
        setFeedback({ type: 'error', text: 'Failed to dispatch test message.' });
        return;
      }
      const data = await res.json();
      const outcomes = Array.isArray(data?.outcomes) ? data.outcomes : [];
      const summary = outcomes
        .map((o) => `${o.channel}: ${o.status}${o.error_message ? ` (${o.error_message})` : ''}`)
        .join(' | ');
      const anyFailed = outcomes.some((o) => o.status === 'FAILED');
      const anySent = outcomes.some((o) => o.status === 'SENT');
      setFeedback({
        type: anyFailed && !anySent ? 'error' : 'success',
        text: `Incident #${data.incident_id} dispatched → ${summary}`,
      });
      if (typeof onTestAlertDispatched === 'function') {
        onTestAlertDispatched(data);
      }
    } catch {
      setFeedback({ type: 'error', text: 'Failed to send test alert to guard.' });
    } finally {
      setTesting(false);
    }
  };

  const isLive = dispatchMode === 'LIVE DISPATCH';

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.94, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.94, y: 12 }}
            transition={{ type: 'spring', stiffness: 280, damping: 24 }}
            className="relative bg-[#091020] border border-cyan-500/45 rounded-xl max-w-xl w-full max-h-[90vh] overflow-y-auto shadow-[0_0_55px_rgba(6,182,212,0.24)]"
            onClick={(e) => e.stopPropagation()}
          >
            <HudCorners tone={isLive ? 'emerald' : 'cyan'} />

            <div className="sticky top-0 z-10 bg-[#091020]/95 backdrop-blur-md flex items-center justify-between px-5 py-3.5 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-5 h-5 text-cyan-400" />
                <div>
                  <h3 className="text-sm font-bold text-white">Security Guard & Live Alert Settings</h3>
                  <p className="text-xs text-slate-400">Persists directly to .env & runtime without restart</p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`px-2.5 py-1 rounded-full border text-xs font-mono font-bold ${
                    isLive
                      ? 'bg-emerald-500/15 border-emerald-500/50 text-emerald-300'
                      : 'bg-amber-500/15 border-amber-500/45 text-amber-200'
                  }`}
                >
                  {dispatchMode}
                </span>
                <button type="button" onClick={onClose} className="p-1.5 rounded hover:bg-slate-800 text-slate-300">
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            <form onSubmit={handleSaveSubmit} className="p-5 space-y-4 text-xs">
              {/* Guard Identity & Phone */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="space-y-1.5">
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                    <UserCheck className="w-3.5 h-3.5 text-cyan-400" /> Guard / Control Room Name
                  </span>
                  <input
                    type="text"
                    value={guardName}
                    onChange={(e) => setGuardName(e.target.value)}
                    placeholder="e.g. Gate A Duty Supervisor"
                    className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-slate-100 focus:outline-none focus:border-cyan-400 text-xs"
                  />
                </label>

                <label className="space-y-1.5">
                  <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                    <Phone className="w-3.5 h-3.5 text-emerald-400" /> Guard Phone (Twilio WhatsApp/SMS)
                  </span>
                  <input
                    type="text"
                    value={guardPhone}
                    onChange={(e) => setGuardPhone(e.target.value)}
                    placeholder="whatsapp:+15551234567"
                    className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-slate-100 focus:outline-none focus:border-cyan-400 font-mono text-xs"
                  />
                </label>
              </div>

              {/* Telegram Bot Credentials */}
              <div className="pt-2 border-t border-slate-800 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label className="space-y-1.5">
                    <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                      <KeyRound className="w-3.5 h-3.5 text-cyan-400" /> Telegram Bot Token
                    </span>
                    <div className="relative">
                      <input
                        type={showToken ? 'text' : 'password'}
                        value={telegramToken}
                        onChange={(e) => setTelegramToken(e.target.value)}
                        placeholder={maskedToken ? `Saved: ${maskedToken} (enter to replace)` : '123456789:ABCdef...'}
                        className="w-full pl-3 pr-9 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-400 font-mono text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => setShowToken((s) => !s)}
                        className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-200"
                        title="Toggle visibility"
                      >
                        {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                    </div>
                  </label>

                  <label className="space-y-1.5">
                    <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                      <Send className="w-3.5 h-3.5 text-cyan-400" /> Security Guard Chat ID
                    </span>
                    <input
                      type="text"
                      value={telegramChatId}
                      onChange={(e) => setTelegramChatId(e.target.value)}
                      placeholder="e.g. 987654321 or -1001234567890"
                      className="w-full px-3 py-2 rounded-lg bg-[#060B18] border border-slate-700 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-400 font-mono text-xs"
                    />
                  </label>
                </div>

                {/* Inline BotFather & userinfobot setup guide */}
                <div className="rounded-lg bg-cyan-950/25 border border-cyan-500/30 p-3 space-y-1 text-xs text-slate-300">
                  <div className="flex items-center gap-1.5 font-semibold text-cyan-300">
                    <Info className="w-4 h-4 shrink-0" /> Quick Telegram Setup (No .env editing required):
                  </div>
                  <p>
                    1. Open <strong className="text-white">@BotFather</strong> in Telegram, send <code className="px-1 py-0.5 rounded bg-slate-900 text-cyan-200">/newbot</code>, and paste the HTTP API Token above.
                  </p>
                  <p>
                    2. Open <strong className="text-white">@userinfobot</strong>, send <code className="px-1 py-0.5 rounded bg-slate-900 text-cyan-200">/start</code> to get your numeric Chat ID, and send <code className="px-1 py-0.5 rounded bg-slate-900 text-cyan-200">/start</code> to your new bot once before clicking <strong>Send Test Message to Guard</strong>.
                  </p>
                </div>
              </div>

              {/* Cooldown & Critical Risk Threshold Sliders */}
              <div className="pt-2 border-t border-slate-800 space-y-3">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
                  <Sliders className="w-3.5 h-3.5 text-cyan-400" /> Alert Trigger & Cooldown Thresholds
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="p-3 rounded-lg bg-[#060B18] border border-slate-800 space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-300 font-medium">Alert Cooldown Timer</span>
                      <span className="font-mono font-bold text-cyan-300">{cooldownSeconds}s</span>
                    </div>
                    <input
                      type="range"
                      min={10}
                      max={300}
                      step={5}
                      value={cooldownSeconds}
                      onChange={(e) => setCooldownSeconds(Number(e.target.value))}
                      className="w-full accent-cyan-400 cursor-pointer"
                    />
                  </div>

                  <div className="p-3 rounded-lg bg-[#060B18] border border-slate-800 space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-300 font-medium">Critical Risk Threshold</span>
                      <span className="font-mono font-bold text-red-300">{criticalThreshold}%</span>
                    </div>
                    <input
                      type="range"
                      min={50}
                      max={95}
                      step={1}
                      value={criticalThreshold}
                      onChange={(e) => setCriticalThreshold(Number(e.target.value))}
                      className="w-full accent-red-400 cursor-pointer"
                    />
                  </div>
                </div>
              </div>

              {feedback && (
                <div
                  className={`px-3 py-2.5 rounded-lg border text-xs font-mono flex items-start gap-2 ${
                    feedback.type === 'error'
                      ? 'bg-red-950/40 border-red-500/50 text-red-200'
                      : 'bg-emerald-950/40 border-emerald-500/50 text-emerald-200'
                  }`}
                >
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{feedback.text}</span>
                </div>
              )}

              {/* Actions */}
              <div className="pt-2 border-t border-slate-800 flex flex-wrap items-center justify-between gap-2">
                {maskedToken ? (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => saveSettings({ clearTelegram: true })}
                    className="px-3 py-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 text-xs text-slate-300 transition"
                  >
                    Clear Telegram Keys
                  </button>
                ) : (
                  <span className="text-xs text-slate-400 font-mono">Saved directly to .env</span>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={saving || testing}
                    onClick={handleSendTestToGuard}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-orange-500/20 hover:bg-orange-500/30 border border-orange-500/50 text-xs font-semibold text-orange-200 transition"
                  >
                    <Send className="w-3.5 h-3.5" /> {testing ? 'Sending...' : 'Send Test Message to Guard'}
                  </button>
                  <button
                    type="submit"
                    disabled={saving || testing}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-bold transition"
                  >
                    <Save className="w-3.5 h-3.5" /> {saving ? 'Saving...' : 'Save Settings'}
                  </button>
                </div>
              </div>
            </form>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
