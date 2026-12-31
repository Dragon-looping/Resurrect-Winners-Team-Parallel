import { afterEach, describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { LiveApiPlannerAdapter } from '../src/planner/adapters/plannerAdapter.ts';
import { defaultArrivalDate } from '../src/shared/dates.ts';

const originalFetch = globalThis.fetch;

function mockApi(statusReply: { code: number; body: unknown }, order: Record<string, unknown>) {
  const sent: unknown[] = [];
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = new URL(String(input)).pathname;
    const json = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
    if (path === '/orders/7/status') {
      sent.push(JSON.parse(String(init?.body)));
      if (statusReply.code === 200) order.status = 'CONFIRMED';
      return json(statusReply.body, statusReply.code);
    }
    if (path === '/orders/7') return json(order);
    return json([]);
  }) as typeof fetch;
  return sent;
}

const newOrder = () => ({
  id: 7, order_number: 'LIVE-7', customer_name: 'Test', plant_id: 1, sku_id: 1, quantity: 10,
  allocated_quantity: 0, status: 'CREATED', version: 1,
  customer_request_date: '2030-01-01T00:00:00Z', agreed_delivery_date: '2030-01-01T00:00:00Z'
});

describe('Live mode', () => {
  afterEach(() => { globalThis.fetch = originalFetch; });

  it('approval sends the field the API expects and survives a reload', async () => {
    const sent = mockApi({ code: 200, body: {} }, newOrder());
    const adapter = new LiveApiPlannerAdapter('http://api.test');
    await adapter.approveRecovery('7', 'CAND-7-SWAP', 1);
    assert.deepEqual(sent, [{ to_status: 'CONFIRMED', reason: 'Planner approved recovery CAND-7-SWAP' }]);
    assert.equal((await adapter.getOrder('7')).approvedCandidateId, 'CAND-7-SWAP');
  });

  it('approval reports a rejected status change instead of claiming success', async () => {
    mockApi({ code: 409, body: { detail: 'Invalid transition' } }, newOrder());
    await assert.rejects(new LiveApiPlannerAdapter('http://api.test').approveRecovery('7', 'CAND-7-SWAP', 1));
  });

  it('default arrival date is scripted for the demo and in the future for live orders', () => {
    assert.equal(defaultArrivalDate('fixture'), '2026-11-27');
    assert.equal(defaultArrivalDate('live', new Date(2026, 11, 30)), '2027-01-04');
  });
});
