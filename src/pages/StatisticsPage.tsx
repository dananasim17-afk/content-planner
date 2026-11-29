import { useEffect, useState, type FormEvent } from 'react';
import { api, ApiError } from '../api/client';
import { PageHeader } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import type { InstagramMetrics, InstagramStatus } from '../types';
import './StatisticsPage.css';

const METRIC_ITEMS: { key: keyof InstagramMetrics; label: string }[] = [
  { key: 'followers', label: 'Подписчики' },
  { key: 'reach', label: 'Охват' },
  { key: 'views', label: 'Просмотры' },
  { key: 'likes', label: 'Лайки' },
  { key: 'comments', label: 'Комментарии' },
  { key: 'saves', label: 'Сохранения' },
  { key: 'shares', label: 'Репосты' },
  { key: 'audience_growth', label: 'Рост аудитории' },
];

function formatMetric(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat('kk-KZ').format(value);
}

export function StatisticsPage() {
  const [status, setStatus] = useState<InstagramStatus | null>(null);
  const [igAccountId, setIgAccountId] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.instagram
      .status()
      .then((res) => {
        if (active) setStatus(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Жүктеу қатесі.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleConnect = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const next = await api.instagram.connect({
        ig_account_id: igAccountId.trim(),
        access_token: accessToken.trim(),
      });
      setStatus((prev) => ({
        ...next,
        oauth: prev?.oauth ?? { configured: false, oauth_url: null },
      }));
      setAccessToken('');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Қосылу қатесі.');
    } finally {
      setBusy(false);
    }
  };

  const handleRefresh = async () => {
    setError(null);
    setBusy(true);
    try {
      const next = await api.instagram.refresh();
      setStatus((prev) => ({
        ...next,
        oauth: prev?.oauth ?? { configured: false, oauth_url: null },
      }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Жаңарту қатесі.');
    } finally {
      setBusy(false);
    }
  };

  const handleDisconnect = async () => {
    setError(null);
    setBusy(true);
    try {
      await api.instagram.disconnect();
      setStatus((prev) => ({
        connected: false,
        ig_account_id: null,
        ig_username: null,
        last_synced_at: null,
        metrics: null,
        oauth: prev?.oauth ?? { configured: false, oauth_url: null },
      }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Ажырату қатесі.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="stats-stack">
      <PageHeader title="Статистика" />

      {error && <div className="cp-error-banner">{error}</div>}

      <SurfaceCard accented>
        {loading ? (
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        ) : status?.connected ? (
          <div className="stats-connected-meta">
            <div>
              <h2 className="stats-connect-title">
                Қосылған аккаунт: @{status.ig_username || status.ig_account_id}
              </h2>
              <p className="stats-connect-desc" style={{ marginBottom: 0 }}>
                Соңғы жаңарту:{' '}
                {status.last_synced_at
                  ? new Date(status.last_synced_at).toLocaleString('kk-KZ')
                  : '—'}
              </p>
            </div>
            <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="cp-btn cp-btn--burgundy"
                onClick={handleRefresh}
                disabled={busy}
              >
                {busy ? 'Жаңартылуда...' : 'Деректерді жаңарту'}
              </button>
              <button
                type="button"
                className="cp-btn cp-btn--secondary"
                onClick={handleDisconnect}
                disabled={busy}
              >
                Ажырату
              </button>
            </div>
          </div>
        ) : (
          <div>
            <div className="stats-connect-header">
              <h2 className="stats-connect-title">Meta API арқылы Instagram қосу</h2>
              <span className="cp-status-pill">Қосылмаған</span>
            </div>
            <p className="stats-connect-desc">
              Нақты статистика тек кәсіби Instagram аккаунты ресми Meta Graph API
              арқылы сәтті қосылғаннан кейін ғана көрсетіледі.
            </p>

            {status?.oauth.configured && status.oauth.oauth_url && (
              <div style={{ marginBottom: '1rem' }}>
                <a
                  href={status.oauth.oauth_url}
                  className="cp-btn cp-btn--burgundy"
                >
                  Meta OAuth арқылы кіру
                </a>
              </div>
            )}

            <form className="stats-connect-form" onSubmit={handleConnect}>
              <div>
                <label className="cp-label" htmlFor="ig-account-id">
                  Instagram Business Account ID
                </label>
                <input
                  id="ig-account-id"
                  type="text"
                  className="cp-input"
                  value={igAccountId}
                  onChange={(e) => setIgAccountId(e.target.value)}
                  placeholder="Мысалы: 17841400000000000"
                  required
                />
              </div>

              <div>
                <label className="cp-label" htmlFor="ig-access-token">
                  Meta Graph API Access Token
                </label>
                <input
                  id="ig-access-token"
                  type="password"
                  className="cp-input"
                  value={accessToken}
                  onChange={(e) => setAccessToken(e.target.value)}
                  placeholder="EAA..."
                  required
                />
              </div>

              <div className="stats-connect-actions">
                <button type="submit" className="cp-btn cp-btn--primary" disabled={busy}>
                  {busy ? 'Тексерілуде...' : 'Instagram аккаунтын қосу'}
                </button>
              </div>
            </form>
          </div>
        )}
      </SurfaceCard>

      <div className="stats-grid">
        {METRIC_ITEMS.map(({ key, label }) => {
          const val = status?.connected && status.metrics ? status.metrics[key] : null;
          const isEmpty = val === null || val === undefined;
          return (
            <div key={key} className="stats-metric-card">
              <span className="stats-metric-label">{label}</span>
              <span
                className={`stats-metric-value ${isEmpty ? 'stats-metric-value--empty' : ''}`}
              >
                {formatMetric(val)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
