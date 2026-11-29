import { useState, type FormEvent } from 'react';
import { api, ApiError } from '../../api/client';
import type { AuthUser } from '../../types';
import { SurfaceCard } from '../ui/SurfaceCard';
import './AuthScreen.css';

interface AuthScreenProps {
  needsSetup: boolean;
  adminLoginHint?: string | null;
  onAuthenticated: (user: AuthUser) => void;
}

type AuthMode = 'login' | 'register' | 'setup';

export function AuthScreen({
  needsSetup,
  adminLoginHint,
  onAuthenticated,
}: AuthScreenProps) {
  const [mode, setMode] = useState<AuthMode>('login');
  const [login, setLogin] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const switchMode = (nextMode: AuthMode) => {
    setMode(nextMode);
    setError(null);
    if (nextMode === 'setup' && adminLoginHint && !login) {
      setLogin(adminLoginHint);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const result =
        mode === 'setup'
          ? await api.auth.setup({ login, display_name: displayName || login, password })
          : mode === 'register'
            ? await api.auth.register({ login, display_name: displayName || login, password })
            : await api.auth.login({ login, password });
      onAuthenticated(result.user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Қате орын алды.');
    } finally {
      setLoading(false);
    }
  };

  const showDisplayName = mode === 'register' || mode === 'setup';

  return (
    <div className="auth-container">
      <SurfaceCard accented className="auth-card">
        <div className="auth-tabs" role="tablist" aria-label="Кіру тәсілі">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            className={`auth-tab ${mode === 'login' ? 'auth-tab--active' : ''}`}
            onClick={() => switchMode('login')}
          >
            Кіру
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            className={`auth-tab ${mode === 'register' ? 'auth-tab--active' : ''}`}
            onClick={() => switchMode('register')}
          >
            Тіркелу
          </button>
          {needsSetup && (
            <button
              type="button"
              role="tab"
              aria-selected={mode === 'setup'}
              className={`auth-tab ${mode === 'setup' ? 'auth-tab--active' : ''}`}
              onClick={() => switchMode('setup')}
            >
              Әкімші
            </button>
          )}
        </div>

        <p className="auth-eyebrow">
          {mode === 'setup'
            ? 'Алғашқы баптау'
            : mode === 'register'
              ? 'Жаңа аккаунт'
              : 'Жеке кабинет'}
        </p>
        <h1 className="auth-title">
          {mode === 'setup'
            ? 'Әкімші аккаунтын құру'
            : mode === 'register'
              ? 'Аккаунт ашу'
              : 'Жүйеге кіру'}
        </h1>
        <p className="auth-subtitle">
          {mode === 'setup'
            ? `Тек жүйе әкімшісі (${adminLoginHint || 'Aidana'}) үшін бастапқы құпия сөзді орнату.`
            : mode === 'register'
              ? 'Жеке контент-жоспарыңыз бен жобаларыңызды сақтау үшін тіркеліңіз. Барлық дерегіңіз тек өзіңізге көрінеді.'
              : 'Жобаларыңыз бен контент-жоспарыңызға өту үшін логин мен құпия сөзді енгізіңіз.'}
        </p>

        {error && <div className="cp-error-banner">{error}</div>}

        <form className="auth-form" onSubmit={handleSubmit}>
          <div>
            <label className="cp-label" htmlFor="auth-login">
              Логин
            </label>
            <input
              id="auth-login"
              type="text"
              className="cp-input"
              value={login}
              onChange={(e) => setLogin(e.target.value)}
              placeholder={mode === 'setup' ? adminLoginHint || 'Aidana' : 'Мысалы: aigerim'}
              autoComplete="username"
              required
            />
          </div>

          {showDisplayName && (
            <div>
              <label className="cp-label" htmlFor="auth-display-name">
                Аты-жөні
              </label>
              <input
                id="auth-display-name"
                type="text"
                className="cp-input"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Атыңыз"
              />
            </div>
          )}

          <div>
            <label className="cp-label" htmlFor="auth-password">
              Құпия сөз
            </label>
            <input
              id="auth-password"
              type="password"
              className="cp-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Кемінде 4 таңба"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              required
            />
          </div>

          <button type="submit" className="cp-btn cp-btn--primary auth-submit" disabled={loading}>
            {loading
              ? 'Күтіңіз...'
              : mode === 'setup'
                ? 'Әкімші аккаунтын құру'
                : mode === 'register'
                  ? 'Тіркелу және кіру'
                  : 'Кіру'}
          </button>
        </form>
      </SurfaceCard>
    </div>
  );
}
