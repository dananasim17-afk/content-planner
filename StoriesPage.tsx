import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import { useAutoSave } from '../hooks/useAutoSave';

interface StoriesPageProps {
  onBack: () => void;
}

export function StoriesPage({ onBack }: StoriesPageProps) {
  const [content, setContent] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const saveFn = useCallback(async (val: string) => {
    await api.stories.save({ content: val });
  }, []);

  const { saveState, saveError, triggerSave } = useAutoSave(saveFn, 450);

  useEffect(() => {
    let active = true;
    api.stories
      .get()
      .then((res) => {
        if (!active) return;
        setContent(res.content);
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

  const handleChange = (val: string) => {
    setContent(val);
    triggerSave(val);
  };

  return (
    <div>
      <PageHeader title="Сторис" onBack={onBack} saveState={saveState} />

      {(loadError || saveError) && (
        <div className="cp-error-banner" style={{ marginBottom: '1rem' }}>
          {loadError || saveError}
        </div>
      )}

      <SurfaceCard accented>
        {loading ? (
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        ) : (
          <div>
            <label className="cp-label" htmlFor="stories-plan">
              Сторис контент-жоспары
            </label>
            <textarea
              id="stories-plan"
              className="cp-textarea"
              style={{ minHeight: '320px' }}
              value={content}
              onChange={(e) => handleChange(e.target.value)}
              placeholder="Сторис желісін, негізгі ойларды және прогрев жоспарын жазыңыз..."
            />
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}
