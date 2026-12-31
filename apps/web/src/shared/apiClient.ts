/** Single source for the backend URL and operator access used by every live adapter. */

const LOCAL_API_BASE_URL = 'http://localhost:8000';
const SAVED_API_BASE_URL = 'setuvyuha_api_base_url';
const OPERATOR_KEY = 'setuvyuha_operator_key';

export const OPERATOR_ACCESS_REQUIRED = 'setuvyuha:operator-access-required';

export function normalizeBaseUrl(url: string): string {
  return url.trim().replace(/\/+$/, '').replace(/\/api$/, '');
}

/** The deployed URL wins over a value saved by an earlier build or a local session. */
export function getDefaultApiBaseUrl(): string {
  const configured = normalizeBaseUrl(import.meta.env?.VITE_API_BASE_URL ?? '');
  if (configured) return configured;
  const saved = typeof window !== 'undefined' ? localStorage.getItem(SAVED_API_BASE_URL) : null;
  return normalizeBaseUrl(saved ?? '') || LOCAL_API_BASE_URL;
}

export function setOperatorKey(key: string): void {
  if (key.trim()) sessionStorage.setItem(OPERATOR_KEY, key.trim());
  else sessionStorage.removeItem(OPERATOR_KEY);
}

function getOperatorKey(): string | null {
  return typeof window !== 'undefined' ? sessionStorage.getItem(OPERATOR_KEY) : null;
}

/** fetch() that adds the operator key for our API and asks for one when it is rejected. */
export async function apiFetch(url: string, init: RequestInit = {}): Promise<Response> {
  const key = url.startsWith(`${getDefaultApiBaseUrl()}/`) ? getOperatorKey() : null;
  let request = init;
  if (key) {
    const headers = new Headers(init.headers);
    headers.set('X-Operator-Key', key);
    request = { ...init, headers };
  }
  const response = await fetch(url, request);
  if (response.status === 401 && typeof window !== 'undefined') {
    if (key) setOperatorKey('');
    window.dispatchEvent(new CustomEvent(OPERATOR_ACCESS_REQUIRED, { detail: { rejected: Boolean(key) } }));
  }
  return response;
}

const STREAM_RETRY_MS = 5000;

/** Server-Sent Events over fetch, because EventSource cannot send the operator key. */
export function openEventStream(
  url: string,
  onData: (data: string) => void,
  onDisconnect: () => void
): () => void {
  const controller = new AbortController();
  let retry: ReturnType<typeof setTimeout> | undefined;

  async function connect() {
    let denied = false;
    try {
      const response = await apiFetch(url, {
        headers: { Accept: 'text/event-stream' },
        signal: controller.signal
      });
      denied = response.status === 401;
      if (response.ok && response.body) {
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = '';
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += value;
          const messages = buffer.split('\n\n');
          buffer = messages.pop() ?? '';
          for (const message of messages) {
            const data = message
              .split('\n')
              .filter(line => line.startsWith('data:'))
              .map(line => line.slice(5).trim())
              .join('\n');
            if (data) onData(data);
          }
        }
      }
    } catch {
      // Network failure or abort; handled below.
    }
    if (controller.signal.aborted) return;
    onDisconnect();
    if (!denied) retry = setTimeout(connect, STREAM_RETRY_MS);
  }

  void connect();
  return () => {
    controller.abort();
    clearTimeout(retry);
  };
}
