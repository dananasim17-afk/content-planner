import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import { EditableTable, type TwoColumnRow } from '../components/ui/EditableTable';
import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import { useAutoSave } from '../hooks/useAutoSave';
import type { IdeaRow } from '../types';

export function IdeasPage() {
  const [rows, setRows] = useState<TwoColumnRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const saveFn = useCallback(async (items: TwoColumnRow[]) => {
    const payload: IdeaRow[] = items.map((item) => ({
      title: item.first,
      reference_url: item.second,
    }));
    await api.ideas.save(payload);
  }, []);

  const { saveState, saveError, triggerSave } = useAutoSave(saveFn, 450);

  useEffect(() => {
    let active = true;
    api.ideas
      .get()
      .then((res) => {
        if (!active) return;
        const mapped = res.rows.map((r) => ({ first: r.title, second: r.reference_url }));
        setRows(mapped.length > 0 ? mapped : [{ first: '', second: '' }]);
      })
      .catch((err) => {
        if (!active) return;
        setLoadError(err instanceof Error ? err.message : 'Жүктеу қатесі.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleChange = (nextRows: TwoColumnRow[]) => {
    setRows(nextRows);
    triggerSave(nextRows);
  };

  return (
    <div>
      <PageHeader title="Идеи" saveState={saveState} />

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
            firstColumnTitle="Заголовок / Не туралы?"
            secondColumnTitle="Референс"
            firstPlaceholder="Идея тақырыбын немесе мазмұнын жазыңыз..."
            secondPlaceholder="Сілтеме немесе референс..."
            rows={rows}
            onChangeRows={handleChange}
            allowDeleteRows
          />
        )}
      </SurfaceCard>
    </div>
  );
}
