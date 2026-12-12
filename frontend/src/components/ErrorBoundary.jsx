import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('CrowdShield UI ErrorBoundary caught error:', error, errorInfo);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
    if (typeof this.props.onReset === 'function') {
      this.props.onReset();
    }
  };

  render() {
    if (this.state.hasError) {
      const message = this.state.error?.message || 'Unexpected rendering error';
      if (this.props.compact) {
        return (
          <div className="bg-[#0B111C] border border-red-500/40 rounded-xl p-4 h-full flex flex-col items-center justify-center text-center gap-3">
            <AlertTriangle className="w-6 h-6 text-red-400" />
            <div>
              <div className="text-xs font-mono font-semibold uppercase text-red-300">
                {this.props.title || 'Panel Render Error'}
              </div>
              <p className="text-[11px] font-mono text-slate-400 mt-1 break-all max-w-sm">{message}</p>
            </div>
            <button
              type="button"
              onClick={this.handleReset}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-mono text-slate-200 transition"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Retry Panel
            </button>
          </div>
        );
      }

      return (
        <div className="min-h-screen bg-[#06090F] text-slate-100 flex items-center justify-center p-6">
          <div className="max-w-lg w-full bg-[#0B111C] border border-red-500/40 rounded-xl p-6 space-y-4 shadow-2xl">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-red-500/15 border border-red-500/30">
                <AlertTriangle className="w-5 h-5 text-red-400" />
              </div>
              <div>
                <h1 className="text-sm font-bold tracking-wide text-white">CROWDSHIELD AI • UI RECOVERY</h1>
                <p className="text-xs text-slate-400">A component error occurred while rendering telemetry.</p>
              </div>
            </div>
            <div className="p-3 rounded-lg bg-[#06090F] border border-slate-800 text-xs font-mono text-red-300 break-words">
              {message}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={this.handleReset}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-semibold transition"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Retry Render
              </button>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-200 transition"
              >
                Reload Page
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
