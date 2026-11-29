import { useCallback, useEffect, useRef, useState } from 'react';
import type { SaveState } from '../components/ui/PageHeader';

export function useAutoSave<T>(
  saveFn: (value: T) => Promise<void>,
  delayMs = 500,
) {
  const [saveState, setSaveState] = useState<SaveState>('idle');
  const [saveError, setSaveError] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);
  const saveFnRef = useRef(saveFn);
  saveFnRef.current = saveFn;

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const triggerSave = useCallback(
    (value: T) => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
      setSaveState('saving');
      setSaveError(null);

      timerRef.current = window.setTimeout(async () => {
        try {
          await saveFnRef.current(value);
          setSaveState('saved');
        } catch (err) {
          setSaveState('error');
          setSaveError(err instanceof Error ? err.message : 'Сақтау кезінде қате шықты.');
        }
      }, delayMs);
    },
    [delayMs],
  );

  const flushSaveNow = useCallback(async (value: T) => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setSaveState('saving');
    setSaveError(null);
    try {
      await saveFnRef.current(value);
      setSaveState('saved');
    } catch (err) {
      setSaveState('error');
      setSaveError(err instanceof Error ? err.message : 'Сақтау кезінде қате шықты.');
    }
  }, []);

  return { saveState, saveError, triggerSave, flushSaveNow, setSaveState };
}
