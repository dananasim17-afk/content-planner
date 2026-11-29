import type { ReactNode } from 'react';
import type { AuthUser, BottomNavTab } from '../../types';
import { BulbIcon, ChartIcon, FolderIcon, HomeIcon } from '../ui/Icons';
import './AppShell.css';

interface AppShellProps {
  user: AuthUser | null;
  activeTab: BottomNavTab;
  onNavigateTab: (tab: BottomNavTab) => void;
  onLogout: () => void;
  children: ReactNode;
}

const NAV_ITEMS: { id: BottomNavTab; label: string; Icon: typeof HomeIcon }[] = [
  { id: 'home', label: 'Басты бет', Icon: HomeIcon },
  { id: 'projects', label: 'Проекты', Icon: FolderIcon },
  { id: 'ideas', label: 'Идеи', Icon: BulbIcon },
  { id: 'statistics', label: 'Статистика', Icon: ChartIcon },
];

export function AppShell({
  user,
  activeTab,
  onNavigateTab,
  onLogout,
  children,
}: AppShellProps) {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header-accent" aria-hidden="true" />
        <div className="app-header-inner">
          <button
            type="button"
            className="app-brand"
            onClick={() => onNavigateTab('home')}
          >
            <span className="app-brand-mark" aria-hidden="true">
              <span className="app-brand-mark-inner" />
            </span>
            <div className="app-brand-text">
              <span className="app-brand-title">Контент жоспарлаушы</span>
              <span className="app-brand-subtitle">Контент басқару жүйесі</span>
            </div>
          </button>

          {user && (
            <div className="app-header-user">
              <span className="app-user-badge">
                <span className="app-user-role">
                  {user.role === 'ADMIN' ? 'Әкімші' : 'Клиент'}
                </span>
                <span className="app-user-name">{user.display_name}</span>
              </span>
              <button
                type="button"
                className="cp-btn cp-btn--secondary"
                onClick={onLogout}
              >
                Шығу
              </button>
            </div>
          )}
        </div>
      </header>

      <main className="app-main">{children}</main>

      {user && (
        <nav className="bottom-nav" aria-label="Негізгі мәзір">
          <div className="bottom-nav-inner">
            {NAV_ITEMS.map(({ id, label, Icon }) => {
              const isActive = activeTab === id;
              return (
                <button
                  key={id}
                  type="button"
                  className={`bottom-nav-item ${isActive ? 'bottom-nav-item--active' : ''}`}
                  onClick={() => onNavigateTab(id)}
                  aria-current={isActive ? 'page' : undefined}
                >
                  <Icon className="bottom-nav-icon" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        </nav>
      )}
    </div>
  );
}
