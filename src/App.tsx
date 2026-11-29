import { useCallback, useEffect, useState } from 'react';
import { api } from './api/client';
import { AuthScreen } from './components/auth/AuthScreen';
import { AppShell } from './components/layout/AppShell';
import { SurfaceCard } from './components/ui/SurfaceCard';
import { ContentPlanPage } from './pages/ContentPlanPage';
import { HomePage } from './pages/HomePage';
import { IdeasChannelPage } from './pages/IdeasChannelPage';
import { IdeasPage } from './pages/IdeasPage';
import { MyEditingPage } from './pages/MyEditingPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { ReelsPage } from './pages/ReelsPage';
import { ServicePage } from './pages/ServicePage';
import { StatisticsPage } from './pages/StatisticsPage';
import { StoriesPage } from './pages/StoriesPage';
import type { AppRoute, AppSettings, AuthUser, BottomNavTab } from './types';

function routeToBottomTab(route: AppRoute): BottomNavTab {
  if (route.name === 'projects') return 'projects';
  if (route.name === 'ideas') return 'ideas';
  if (route.name === 'statistics') return 'statistics';
  return 'home';
}

export function App() {
  const [booting, setBooting] = useState(true);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [adminLoginHint, setAdminLoginHint] = useState<string | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [settings, setSettings] = useState<AppSettings>({
    reels_turnkey_price: '',
    whatsapp_phone: '',
  });
  const [route, setRoute] = useState<AppRoute>({ name: 'home' });

  const loadSettings = useCallback(async () => {
    try {
      const s = await api.settings.get();
      setSettings(s);
    } catch {
      // Settings load errors are non-fatal on initial boot.
    }
  }, []);

  useEffect(() => {
    let active = true;
    api.auth
      .me()
      .then((res) => {
        if (!active) return;
        setNeedsSetup(res.needs_setup);
        setAdminLoginHint(res.admin_login);
        setUser(res.user);
        if (res.user) {
          void loadSettings();
        }
      })
      .finally(() => {
        if (active) setBooting(false);
      });
    return () => {
      active = false;
    };
  }, [loadSettings]);

  const handleAuthenticated = (authedUser: AuthUser) => {
    setNeedsSetup(false);
    setUser(authedUser);
    setRoute({ name: 'home' });
    void loadSettings();
  };

  const handleLogout = async () => {
    await api.auth.logout();
    setUser(null);
    setRoute({ name: 'home' });
  };

  const handleNavigateTab = (tab: BottomNavTab) => {
    setRoute({ name: tab });
  };

  if (booting) {
    return (
      <AppShell
        user={null}
        activeTab="home"
        onNavigateTab={handleNavigateTab}
        onLogout={handleLogout}
      >
        <SurfaceCard>
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        </SurfaceCard>
      </AppShell>
    );
  }

  if (!user) {
    return (
      <AppShell
        user={null}
        activeTab="home"
        onNavigateTab={handleNavigateTab}
        onLogout={handleLogout}
      >
        <AuthScreen
          needsSetup={needsSetup}
          adminLoginHint={adminLoginHint}
          onAuthenticated={handleAuthenticated}
        />
      </AppShell>
    );
  }

  const activeTab = routeToBottomTab(route);
  const goHome = () => setRoute({ name: 'home' });

  return (
    <AppShell
      user={user}
      activeTab={activeTab}
      onNavigateTab={handleNavigateTab}
      onLogout={handleLogout}
    >
      {route.name === 'home' && <HomePage onNavigate={setRoute} />}
      {route.name === 'content-plan' && <ContentPlanPage user={user} onBack={goHome} />}
      {route.name === 'reels' && <ReelsPage user={user} onBack={goHome} />}
      {route.name === 'stories' && <StoriesPage onBack={goHome} />}
      {route.name === 'service' && (
        <ServicePage
          serviceId={route.serviceId}
          settings={settings}
          onBack={goHome}
        />
      )}
      {route.name === 'my-editing' && <MyEditingPage settings={settings} onBack={goHome} />}
      {route.name === 'ideas-channel' && <IdeasChannelPage settings={settings} onBack={goHome} />}
      {route.name === 'projects' && (
        <ProjectsPage user={user} settings={settings} onSettingsChange={setSettings} />
      )}
      {route.name === 'ideas' && <IdeasPage />}
      {route.name === 'statistics' && <StatisticsPage />}
    </AppShell>
  );
}

export default App;
