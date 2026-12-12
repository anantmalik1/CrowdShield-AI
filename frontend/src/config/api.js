/**
 * Resolve backend HTTP and WebSocket base URLs dynamically.
 * - Production (FastAPI static serving / Hugging Face Spaces): uses same-origin (`window.location`).
 * - Vite dev mode (`import.meta.env.DEV`): falls back to `http://localhost:8000` / `ws://localhost:8000`
 *   (or `VITE_API_BASE_URL` / `VITE_WS_BASE_URL` if configured).
 */
export function getApiBaseUrl() {
  if (typeof window === 'undefined') {
    return '';
  }
  if (import.meta.env ? import.meta.env.DEV : false) {
    const devUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    return String(devUrl).replace(/\/+$/, '');
  }
  return window.location.origin;
}

export function getWsBaseUrl() {
  if (typeof window === 'undefined') {
    return '';
  }
  if (import.meta.env ? import.meta.env.DEV : false) {
    const devWs = import.meta.env.VITE_WS_BASE_URL || 'ws://localhost:8000';
    return String(devWs).replace(/\/+$/, '');
  }
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  return `${proto}//${window.location.host}`;
}

export function apiUrl(path) {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${getApiBaseUrl()}${normalized}`;
}

export function wsUrl(path) {
  const normalized = path.startsWith('/') ? path : `/${path}`;
  return `${getWsBaseUrl()}${normalized}`;
}
