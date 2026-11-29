import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import { EditableTable, type TwoColumnRow } from '../components/ui/EditableTable';
import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import { useAutoSave } from '../hooks/useAutoSave';
import type { AuthUser, ContentPlanPeriod, ContentPlanRow } from '../types';
import './ContentPlanPage.css';

interface ContentPlanPageProps {
  user: AuthUser;
  onBack: () => void;
}

const PERIOD_TABS: { id: ContentPlanPeriod; label: string }[] = [
  { id: 'week', label: 'Апта' },
  { id: 'month', label: 'Ай' },
  { id: 'year', label: 'Жыл' },
];

export function ContentPlanPage({ user, onBack }: ContentPlanPageProps) {
  const [period, setPeriod] = useState<ContentPlanPeriod>('week');
  const [rows, setRows] = useState<TwoColumnRow[]>([]);
  const [initialCount, setInitialCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const saveFn = useCallback(
    async (payload: { targetPeriod: ContentPlanPeriod; items: TwoColumnRow[] }) => {
      const apiRows: ContentPlanRow[] = payload.items.map((item) => ({
        topic: item.first,
        reference_url: item.second,
      }));
      await api.contentPlan.save(payload.targetPeriod, apiRows);
    },
    [],
  );

  const { saveState, saveError, triggerSave, setSaveState } = useAutoSave(saveFn, 450);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError(null);
    setSaveState('idle');

    api.contentPlan
      .get(period)
      .then((res) => {
        if (!active) return;
        const mapped = res.rows.map((r) => ({ first: r.topic, second: r.reference_url }));
        setRows(mapped);
        setInitialCount(mapped.length);
      })
      .catch((err) => {
        if (!active) return;
        setLoadError(err instanceof Error ? err.message : 'Деректерді жүктеу мүмкін болмады.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [period, setSaveState]);

  const handleRowsChange = (nextRows: TwoColumnRow[]) => {
    setRows(nextRows);
    triggerSave({ targetPeriod: period, items: nextRows });
  };

  const canEditExisting = user.role === 'ADMIN' || user.permissions.can_edit_content_plan;
  const canAddRows = user.role === 'ADMIN' || user.permissions.can_add_topics || canEditExisting;

  return (
    <div>
      <PageHeader title="Контент-план" onBack={onBack} saveState={saveState} />

      <div className="period-tabs" role="tablist" aria-label="Контент-жоспар кезеңдері">
        {PERIOD_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={period === tab.id}
            className={`period-tab ${period === tab.id ? 'period-tab--active' : ''}`}
            onClick={() => setPeriod(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {(loadError || saveError) && (
        <div className="cp-error-banner" style={{ marginBottom: '1rem' }}>
          {loadError || saveError}
        </div>
      )}

      <SurfaceCard accented>
        {loading ? (
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        ) : (
          <EditableTable
            firstColumnTitle="Рилс тақырыбы"
            secondColumnTitle="Референс"
            firstPlaceholder="Тақырыпты жазыңыз..."
            secondPlaceholder="Сілтеме немесе референс..."
            rows={rows}
            onChangeRows={handleRowsChange}
            canEditExisting={canEditExisting}
            canAddRows={canAddRows}
            lockedRowCount={initialCount}
          />
        )}
      </SurfaceCard>
    </div>
  );
}
