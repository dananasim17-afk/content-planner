import { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client';
import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import { useAutoSave } from '../hooks/useAutoSave';
import type { AuthUser } from '../types';

interface ReelsPageProps {
  user: AuthUser;
  onBack: () => void;
}

export function ReelsPage({ user, onBack }: ReelsPageProps) {
  const [title, setTitle] = useState('');
  const [script, setScript] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const saveFn = useCallback(async (payload: { title: string; script: string }) => {
    await api.reels.save(payload);
  }, []);

  const { saveState, saveError, triggerSave } = useAutoSave(saveFn, 450);

  useEffect(() => {
    let active = true;
    api.reels
      .get()
      .then((res) => {
        if (!active) return;
        setTitle(res.title);
        setScript(res.script);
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

  const canEdit = user.role === 'ADMIN' || user.permissions.can_edit_scripts;

  const handleTitleChange = (val: string) => {
    setTitle(val);
    triggerSave({ title: val, script });
  };

  const handleScriptChange = (val: string) => {
    setScript(val);
    triggerSave({ title, script: val });
  };

  return (
    <div>
      <PageHeader title="Рилс" onBack={onBack} saveState={saveState} />

      {(loadError || saveError) && (
        <div className="cp-error-banner" style={{ marginBottom: '1rem' }}>
          {loadError || saveError}
        </div>
      )}

      <SurfaceCard accented>
        {loading ? (
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div>
              <label className="cp-label" htmlFor="reels-title">
                Заголовок
              </label>
              <input
                id="reels-title"
                type="text"
                className="cp-input"
                value={title}
                disabled={!canEdit}
                onChange={(e) => handleTitleChange(e.target.value)}
                placeholder="Рилс тақырыбын жазыңыз..."
              />
            </div>

            <div>
              <label className="cp-label" htmlFor="reels-script">
                Сценарий
              </label>
              <textarea
                id="reels-script"
                className="cp-textarea"
                style={{ minHeight: '260px' }}
                value={script}
                disabled={!canEdit}
                onChange={(e) => handleScriptChange(e.target.value)}
                placeholder="Рилс сценарийін осында жазыңыз..."
              />
            </div>
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}
