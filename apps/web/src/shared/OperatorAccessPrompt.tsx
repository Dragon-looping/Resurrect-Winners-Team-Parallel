import React, { useEffect, useState } from 'react';
import { OPERATOR_ACCESS_REQUIRED, setOperatorKey } from './apiClient.ts';

/** Appears only after the API rejects a request for missing or invalid operator access. */
export const OperatorAccessPrompt: React.FC = () => {
  const [state, setState] = useState<{ rejected: boolean } | null>(null);
  const [key, setKey] = useState('');

  useEffect(() => {
    const show = (event: Event) => {
      const { rejected } = (event as CustomEvent<{ rejected: boolean }>).detail;
      setState(current => ({ rejected: rejected || Boolean(current?.rejected) }));
    };
    window.addEventListener(OPERATOR_ACCESS_REQUIRED, show);
    return () => window.removeEventListener(OPERATOR_ACCESS_REQUIRED, show);
  }, []);

  if (!state) return null;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!key.trim()) return;
    setOperatorKey(key);
    window.location.reload();
  };

  return (
    <form
      className="ruled-box"
      onSubmit={submit}
      style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.75rem', margin: '1rem', padding: '0.85rem 1rem', background: 'var(--surface)' }}
    >
      <label htmlFor="operator-key" role="status">
        {state.rejected
          ? 'That operator access key was not accepted. Enter it again.'
          : 'Live data requires an operator access key.'}
      </label>
      <input
        id="operator-key"
        type="password"
        autoComplete="off"
        value={key}
        onChange={event => setKey(event.target.value)}
        style={{ flex: '1 1 200px', minWidth: 0, padding: '0.45rem 0.6rem', border: '1px solid var(--rule)' }}
      />
      <button type="submit" style={{ padding: '0.45rem 0.9rem', border: '1px solid var(--ink)', background: 'var(--ink)', color: 'var(--surface)' }}>
        Unlock live data
      </button>
    </form>
  );
};
