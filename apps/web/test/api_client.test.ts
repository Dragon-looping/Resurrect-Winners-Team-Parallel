import { afterEach, beforeEach, describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  apiFetch,
  getDefaultApiBaseUrl,
  normalizeBaseUrl,
  OPERATOR_ACCESS_REQUIRED,
  openEventStream,
  setOperatorKey
} from '../src/shared/apiClient.ts';

class MemoryStorage {
  private values = new Map<string, string>();
  getItem(key: string) { return this.values.get(key) ?? null; }
  setItem(key: string, value: string) { this.values.set(key, value); }
  removeItem(key: string) { this.values.delete(key); }
}

const originalFetch = globalThis.fetch;
const patched = ['window', 'localStorage', 'sessionStorage'] as const;
const originals = patched.map(name => Object.getOwnPropertyDescriptor(globalThis, name));

describe('API client', () => {
  beforeEach(() => {
    const values = [new EventTarget(), new MemoryStorage(), new MemoryStorage()];
    patched.forEach((name, i) =>
      Object.defineProperty(globalThis, name, { value: values[i], configurable: true, writable: true }));
  });
  afterEach(() => {
    globalThis.fetch = originalFetch;
    patched.forEach((name, i) => {
      const original = originals[i];
      if (original) Object.defineProperty(globalThis, name, original);
      else delete (globalThis as Record<string, unknown>)[name];
    });
  });

  it('normalizes base URLs and defaults to the local API', () => {
    assert.equal(normalizeBaseUrl('https://api.example.com/api/'), 'https://api.example.com');
    assert.equal(normalizeBaseUrl('https://api.example.com//'), 'https://api.example.com');
    assert.equal(getDefaultApiBaseUrl(), 'http://localhost:8000');
  });

  it('sends the operator key to the API only', async () => {
    const sent: Array<string | null> = [];
    globalThis.fetch = (async (_url: string, init?: RequestInit) => {
      sent.push(new Headers(init?.headers).get('X-Operator-Key'));
      return new Response('{}');
    }) as typeof fetch;
    setOperatorKey(' key-1 ');
    await apiFetch('http://localhost:8000/orders', { headers: { 'Content-Type': 'application/json' } });
    await apiFetch('http://localhost:8000.evil.example/orders');
    assert.deepEqual(sent, ['key-1', null]);
  });

  it('asks for a key on 401 and discards a rejected one', async () => {
    globalThis.fetch = (async () => new Response('{}', { status: 401 })) as typeof fetch;
    const rejected: boolean[] = [];
    window.addEventListener(OPERATOR_ACCESS_REQUIRED, event =>
      rejected.push((event as CustomEvent<{ rejected: boolean }>).detail.rejected));
    await apiFetch('http://localhost:8000/orders');
    setOperatorKey('wrong');
    await apiFetch('http://localhost:8000/orders');
    await apiFetch('http://localhost:8000/orders');
    assert.deepEqual(rejected, [false, true, false]);
  });

  it('reads named stream events split across chunks and reports a disconnect', async () => {
    const chunks = ['event: connected\nda', 'ta: {"a":1}\n\n: keep-alive\n\n', 'data: {"b":2}\n\n'];
    globalThis.fetch = (async () => new Response(new ReadableStream({
      start(controller) {
        chunks.forEach(chunk => controller.enqueue(new TextEncoder().encode(chunk)));
        controller.close();
      }
    }))) as typeof fetch;
    const received: string[] = [];
    await new Promise<void>(resolve => {
      const close = openEventStream('http://localhost:8000/stream', data => received.push(data), () => {
        close();
        // The retry is scheduled after this callback, so cancel it on the next tick.
        setTimeout(() => { close(); resolve(); });
      });
    });
    assert.deepEqual(received, ['{"a":1}', '{"b":2}']);
  });
});
