import React, { useState, useEffect, useCallback } from 'react';
import {
  getPlannerAdapter,
  getPlannerConfig,
  setPlannerConfig,
  resetPlannerFixtures
} from '../adapters/plannerAdapter.ts';
import {
  CutoffPreviewResult,
  PlannerIntakeRequest,
  PlannerOrder,
  TelemetrySnapshot
} from '../types/planner.ts';
import { OrderQueuePanel } from '../components/OrderQueuePanel.tsx';
import { TelemetryStrip } from '../components/TelemetryStrip.tsx';
import { PlannerOffersPanel } from '../components/PlannerOffersPanel.tsx';
import { GodownRouteMap } from '../components/GodownRouteMap.tsx';
import { CutoffChallengePanel } from '../components/CutoffChallengePanel.tsx';
import { OptionComparisonTable } from '../components/OptionComparisonTable.tsx';
import { RecoveryApprovalPanel } from '../components/RecoveryApprovalPanel.tsx';
import { HistoricalCasePanel } from '../components/HistoricalCasePanel.tsx';
import { PurchasingReviewPanel } from '../components/PurchasingReviewPanel.tsx';
import { AlertIcon, RotateCcwIcon } from '../../shared/icons.tsx';

interface PlannerWorkspacePageProps {
  orderId?: string;
  onNavigate: (route: string) => void;
}

const DEMO_ORDER_ID = 'ORD-2026-MANIPAL-50';

export const PlannerWorkspacePage: React.FC<PlannerWorkspacePageProps> = ({
  orderId = 'ORD-2026-MANIPAL-50',
  onNavigate
}) => {
  const [orders, setOrders] = useState<PlannerOrder[]>([]);
  const [activeOrder, setActiveOrder] = useState<PlannerOrder | null>(null);
  const [liveTelemetry, setLiveTelemetry] = useState<TelemetrySnapshot | null>(null);
  const [cutoffPreview, setCutoffPreview] = useState<CutoffPreviewResult | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState(getPlannerConfig());

  const loadWorkspace = useCallback(async () => {
    setError(null);
    try {
      const adapter = getPlannerAdapter();
      const isLive = getPlannerConfig().mode === 'live';
      // Demo order IDs do not exist in the live database, and numeric live IDs do not exist in the demo.
      if (isLive && orderId === DEMO_ORDER_ID) {
        const live = await adapter.listOrders();
        if (live.length > 0) {
          onNavigate(`/planner/orders/${live[0].orderId}`);
          return;
        }
        setOrders([]);
        setActiveOrder(null);
        setError('There are no live orders yet. Create one below to start planning.');
        return;
      }
      if (!isLive && /^\d+$/.test(orderId)) {
        onNavigate(`/planner/orders/${DEMO_ORDER_ID}`);
        return;
      }
      const [list, current] = await Promise.all([
        adapter.listOrders(),
        adapter.getOrder(orderId)
      ]);
      setOrders(list);
      setActiveOrder(current);
      setLiveTelemetry(current.telemetry);
      setCutoffPreview(null);
    } catch (err: any) {
      setError(err.message || 'Failed to load planner workspace.');
    }
  }, [orderId, onNavigate]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    setStreamError(null);
    const adapter = getPlannerAdapter();
    const unsubscribe = adapter.subscribeTelemetryStream(
      orderId,
      snapshot => setLiveTelemetry(snapshot),
      msg => setStreamError(msg)
    );
    return unsubscribe;
  }, [orderId, config.mode]);

  const toggleMode = (mode: 'fixture' | 'live') => {
    setPlannerConfig({ mode });
    setConfig(getPlannerConfig());
    loadWorkspace();
  };

  const handleReset = () => {
    resetPlannerFixtures();
    onNavigate('/planner/orders/ORD-2026-MANIPAL-50');
    loadWorkspace();
  };

  const handleCreateOrder = async (req: PlannerIntakeRequest) => {
    setError(null);
    try {
      const created = await getPlannerAdapter().createPlannerOrder(req);
      await loadWorkspace();
      onNavigate(`/planner/orders/${created.orderId}`);
    } catch (err: any) {
      setError(err.message || 'Failed to create planner order.');
    }
  };

  const handleSelectCandidate = async (candidateId: string) => {
    if (!activeOrder) return;
    setError(null);
    try {
      const updated = await getPlannerAdapter().selectCandidate(activeOrder.orderId, candidateId);
      setActiveOrder(updated);
      setCutoffPreview(null);
    } catch (err: any) {
      setError(err.message || 'Failed to select recovery candidate.');
    }
  };

  const handlePreviewCutoff = async (cutoffTime: string) => {
    if (!activeOrder) return;
    setIsPreviewing(true);
    setError(null);
    try {
      const preview = await getPlannerAdapter().previewCutoffImpact(
        activeOrder.orderId,
        activeOrder.selectedCandidateId,
        cutoffTime
      );
      setCutoffPreview(preview);
    } catch (err: any) {
      setError(err.message || 'Failed to simulate cutoff impact.');
    } finally {
      setIsPreviewing(false);
    }
  };

  return (
    <div className="planner-workspace">
      {activeOrder && <GodownRouteMap order={activeOrder} orders={orders} onSelectOrder={id => onNavigate(`/planner/orders/${id}`)} onSelectCandidate={handleSelectCandidate}>
          <CutoffChallengePanel
            order={activeOrder}
            preview={cutoffPreview}
            onPreviewCutoff={handlePreviewCutoff}
            isPreviewing={isPreviewing}
          />
      </GodownRouteMap>}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', borderBottom: '1px solid var(--rule)', paddingBottom: '1.25rem', marginBottom: '1.5rem' }}>
        <div>
          <p style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--ink-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            PLANNER CONTROL TOWER · RECOVERY &amp; ALLOCATION
          </p>
          <h1 style={{ fontFamily: 'var(--font-display)', fontSize: '2.4rem', fontWeight: 700, textTransform: 'uppercase', lineHeight: 1.1 }}>
            {activeOrder ? `${activeOrder.orderId} · ${activeOrder.quantity} ${activeOrder.unitLabel}` : 'Planner Workspace'}
          </h1>
          {activeOrder && (
            <p style={{ color: 'var(--ink-secondary)', marginTop: '0.35rem' }}>
              {activeOrder.itemName} ({activeOrder.itemSku}) → {activeOrder.destination}
            </p>
          )}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', border: '1px solid var(--rule)', background: 'var(--surface)', padding: '0.25rem', fontSize: '0.75rem', fontFamily: 'var(--font-mono)' }}>
            <span style={{ padding: '0.2rem 0.5rem', color: 'var(--ink-muted)' }}>MODE:</span>
            <button
              type="button"
              onClick={() => toggleMode('fixture')}
              style={{
                padding: '0.25rem 0.6rem',
                background: config.mode === 'fixture' ? 'var(--ink)' : 'transparent',
                color: config.mode === 'fixture' ? 'var(--surface)' : 'var(--ink)',
                fontWeight: config.mode === 'fixture' ? 600 : 400
              }}
            >
              FIXTURE
            </button>
            <button
              type="button"
              onClick={() => toggleMode('live')}
              style={{
                padding: '0.25rem 0.6rem',
                background: config.mode === 'live' ? 'var(--oxide-red)' : 'transparent',
                color: config.mode === 'live' ? 'var(--surface)' : 'var(--ink)',
                fontWeight: config.mode === 'live' ? 600 : 400
              }}
            >
              LIVE API
            </button>
          </div>

          <button type="button" className="btn-secondary" onClick={handleReset} style={{ padding: '0.4rem 0.75rem', fontSize: '0.8rem' }}>
            <RotateCcwIcon size={14} />
            <span>Reset Fixtures</span>
          </button>
        </div>
      </div>

      {error && (
        <div style={{ padding: '1rem', background: 'var(--oxide-red-subtle)', border: '1px solid var(--oxide-red)', color: 'var(--oxide-red)', marginBottom: '1.5rem', display: 'flex', gap: '0.75rem', alignItems: 'center' }}>
          <AlertIcon size={18} color="var(--oxide-red)" />
          <span>{error}</span>
        </div>
      )}

      <OrderQueuePanel
        key={config.mode}
        orders={orders}
        activeOrderId={orderId}
        onSelectOrder={id => onNavigate(`/planner/orders/${id}`)}
        onCreateOrder={handleCreateOrder}
        error={error}
      />

      {activeOrder && (
        <>
          <TelemetryStrip
            order={activeOrder}
            telemetry={liveTelemetry || activeOrder.telemetry}
            streamError={streamError}
          />
          <PlannerOffersPanel order={activeOrder} />
          <OptionComparisonTable
            order={activeOrder}
            onSelectCandidate={handleSelectCandidate}
          />
          <RecoveryApprovalPanel
            order={activeOrder}
            cutoffPreview={cutoffPreview}
            onActionComplete={loadWorkspace}
            onError={msg => setError(msg)}
          />
          <HistoricalCasePanel order={activeOrder} />
          <PurchasingReviewPanel
            order={activeOrder}
            onActionComplete={loadWorkspace}
            onError={msg => setError(msg)}
          />
        </>
      )}
    </div>
  );
};
