import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { api, ApiError } from '../api/client';
import { EditableTable, type TwoColumnRow } from '../components/ui/EditableTable';
import { PlusIcon } from '../components/ui/Icons';
import { PageHeader, type SaveState } from '../components/ui/PageHeader';
import { SurfaceCard } from '../components/ui/SurfaceCard';
import { useAutoSave } from '../hooks/useAutoSave';
import type {
  AppSettings,
  AuthUser,
  ClientAccount,
  ClientPermissions,
  ProjectDetail,
  ProjectSummary,
} from '../types';
import './ProjectsPage.css';

interface ProjectsPageProps {
  user: AuthUser;
  settings: AppSettings;
  onSettingsChange: (next: AppSettings) => void;
}

type ProjectSectionTab = 'strategy' | 'plan' | 'script';

const PERMISSION_LABELS: { key: keyof ClientPermissions; label: string }[] = [
  { key: 'can_view_strategy', label: 'Контент-стратегияны көру' },
  { key: 'can_edit_strategy', label: 'Контент-стратегияны өңдеу' },
  { key: 'can_add_topics', label: 'Контент-планға тақырып қосу' },
  { key: 'can_edit_content_plan', label: 'Контент-планды өңдеу' },
  { key: 'can_edit_scripts', label: 'Рилс сценарийін өңдеу' },
  { key: 'can_comment', label: 'Пікір қалдыру' },
];

export function ProjectsPage({ user, settings, onSettingsChange }: ProjectsPageProps) {
  const isAdmin = user.role === 'ADMIN';
  const canCreateProject = isAdmin || !user.is_managed;

  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [activeSection, setActiveSection] = useState<ProjectSectionTab>('strategy');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Create new project state (Admin)
  const [showNewProject, setShowNewProject] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');

  // Local editable project section fields
  const [strategyText, setStrategyText] = useState('');
  const [planRows, setPlanRows] = useState<TwoColumnRow[]>([]);
  const [lockedPlanCount, setLockedPlanCount] = useState(0);
  const [scriptTitle, setScriptTitle] = useState('');
  const [scriptBody, setScriptBody] = useState('');

  // Comments
  const [commentBody, setCommentBody] = useState('');
  const [commentBusy, setCommentBusy] = useState(false);

  // Admin client management state
  const [showAdminPanel, setShowAdminPanel] = useState(false);
  const [clients, setClients] = useState<ClientAccount[]>([]);
  const [newClientLogin, setNewClientLogin] = useState('');
  const [newClientName, setNewClientName] = useState('');
  const [newClientPassword, setNewClientPassword] = useState('');
  const [newClientProject, setNewClientProject] = useState('');
  const [whatsappInput, setWhatsappInput] = useState(settings.whatsapp_phone);
  const [adminMsg, setAdminMsg] = useState<string | null>(null);

  const loadProjects = useCallback(async (keepSelectedId?: number) => {
    const res = await api.projects.list();
    setProjects(res.projects);
    if (res.projects.length > 0) {
      const target =
        keepSelectedId && res.projects.some((p) => p.id === keepSelectedId)
          ? keepSelectedId
          : res.projects[0].id;
      setSelectedId(target);
    } else {
      setSelectedId(null);
      setDetail(null);
    }
  }, []);

  const loadClients = useCallback(async () => {
    if (!isAdmin) return;
    const res = await api.adminClients.list();
    setClients(res.clients);
  }, [isAdmin]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([loadProjects(), isAdmin ? loadClients() : Promise.resolve()])
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Жобаларды жүктеу қатесі.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isAdmin, loadClients, loadProjects]);

  useEffect(() => {
    if (selectedId === null) return;
    let active = true;
    api.projects
      .get(selectedId)
      .then((proj) => {
        if (!active) return;
        setDetail(proj);
        setStrategyText(proj.strategy_text);
        const mapped = proj.plan_rows.map((r) => ({ first: r.topic, second: r.reference_url }));
        setPlanRows(mapped);
        setLockedPlanCount(mapped.length);
        setScriptTitle(proj.script_title);
        setScriptBody(proj.script_body);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Жобаны ашу қатесі.');
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const saveStrategyFn = useCallback(
    async (payload: { projectId: number; text: string }) => {
      const updated = await api.projects.saveStrategy(payload.projectId, payload.text);
      setDetail(updated);
    },
    [],
  );
  const strategyAuto = useAutoSave(saveStrategyFn, 450);

  const savePlanFn = useCallback(
    async (payload: { projectId: number; rows: TwoColumnRow[] }) => {
      const updated = await api.projects.savePlan(
        payload.projectId,
        payload.rows.map((r) => ({ topic: r.first, reference_url: r.second })),
      );
      setDetail(updated);
    },
    [],
  );
  const planAuto = useAutoSave(savePlanFn, 450);

  const saveScriptFn = useCallback(
    async (payload: { projectId: number; title: string; body: string }) => {
      const updated = await api.projects.saveScript(payload.projectId, {
        script_title: payload.title,
        script_body: payload.body,
      });
      setDetail(updated);
    },
    [],
  );
  const scriptAuto = useAutoSave(saveScriptFn, 450);

  const activeSaveState: SaveState =
    activeSection === 'strategy'
      ? strategyAuto.saveState
      : activeSection === 'plan'
        ? planAuto.saveState
        : scriptAuto.saveState;

  const handleCreateProject = async (e: FormEvent) => {
    e.preventDefault();
    if (!newProjectName.trim()) return;
    setError(null);
    try {
      const created = await api.projects.create({ name: newProjectName.trim() });
      setNewProjectName('');
      setShowNewProject(false);
      await loadProjects(created.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Жоба құру қатесі.');
    }
  };

  const handleAddComment = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail || !commentBody.trim()) return;
    setCommentBusy(true);
    setError(null);
    try {
      const updated = await api.projects.addComment(detail.id, commentBody.trim());
      setDetail(updated);
      setCommentBody('');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Пікір жіберу қатесі.');
    } finally {
      setCommentBusy(false);
    }
  };

  const handleCreateClient = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setAdminMsg(null);
    try {
      await api.adminClients.create({
        login: newClientLogin.trim(),
        display_name: newClientName.trim() || newClientLogin.trim(),
        password: newClientPassword,
        project_name: newClientProject.trim() || newClientName.trim() || newClientLogin.trim(),
      });
      setNewClientLogin('');
      setNewClientName('');
      setNewClientPassword('');
      setNewClientProject('');
      setAdminMsg('Клиент аккаунты мен жеке жобасы сәтті құрылды.');
      await Promise.all([loadClients(), loadProjects()]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Клиент құру қатесі.');
    }
  };

  const handleTogglePermission = async (
    client: ClientAccount,
    key: keyof ClientPermissions,
    nextVal: boolean,
  ) => {
    setError(null);
    try {
      await api.adminClients.update(client.id, {
        permissions: { [key]: nextVal },
      });
      await loadClients();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Рұқсатты жаңарту қатесі.');
    }
  };

  const handleSaveWhatsapp = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setAdminMsg(null);
    try {
      const updated = await api.settings.update({ whatsapp_phone: whatsappInput });
      onSettingsChange(updated);
      setAdminMsg('WhatsApp нөмірі сақталды.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Баптауды сақтау қатесі.');
    }
  };

  const canEditStrategy = isAdmin || user.permissions.can_edit_strategy;
  const canEditPlan = isAdmin || user.permissions.can_edit_content_plan;
  const canAddPlanTopic = isAdmin || user.permissions.can_add_topics || canEditPlan;
  const canEditScripts = isAdmin || user.permissions.can_edit_scripts;
  const canComment = isAdmin || user.permissions.can_comment;

  return (
    <div className="projects-layout">
      <PageHeader title="Проекты" saveState={activeSaveState} />

      {error && <div className="cp-error-banner">{error}</div>}
      {(strategyAuto.saveError || planAuto.saveError || scriptAuto.saveError) && (
        <div className="cp-error-banner">
          {strategyAuto.saveError || planAuto.saveError || scriptAuto.saveError}
        </div>
      )}

      <div className="projects-top-bar">
        <div className="projects-pills">
          {projects.map((proj) => (
            <button
              key={proj.id}
              type="button"
              className={`project-pill ${selectedId === proj.id ? 'project-pill--active' : ''}`}
              onClick={() => setSelectedId(proj.id)}
            >
              {proj.name}
            </button>
          ))}

          {canCreateProject && (
            <button
              type="button"
              className="project-add-btn"
              onClick={() => setShowNewProject((v) => !v)}
            >
              <PlusIcon width={15} height={15} />
              <span>Жаңа жоба</span>
            </button>
          )}
        </div>

        {isAdmin && (
          <button
            type="button"
            className="cp-btn cp-btn--secondary"
            onClick={() => setShowAdminPanel((v) => !v)}
          >
            {showAdminPanel ? 'Клиенттер басқаруын жасыру' : 'Клиенттер және рұқсаттар'}
          </button>
        )}
      </div>

      {canCreateProject && showNewProject && (
        <SurfaceCard>
          <form className="project-create-box" onSubmit={handleCreateProject}>
            <div style={{ flex: 1, minWidth: '220px' }}>
              <label className="cp-label" htmlFor="new-project-name">
                Жаңа жоба атауы
              </label>
              <input
                id="new-project-name"
                type="text"
                className="cp-input"
                value={newProjectName}
                onChange={(e) => setNewProjectName(e.target.value)}
                placeholder="Мысалы: Мақпал немесе Клиент 2"
                required
              />
            </div>
            <button type="submit" className="cp-btn cp-btn--primary">
              Құру
            </button>
          </form>
        </SurfaceCard>
      )}

      {isAdmin && showAdminPanel && (
        <SurfaceCard accented>
          <h2 style={{ fontSize: 'var(--text-lg)', fontWeight: 700, marginBottom: '0.75rem' }}>
            Клиент аккаунттары және рұқсаттар
          </h2>
          {adminMsg && (
            <p style={{ color: '#166534', fontWeight: 600, fontSize: 'var(--text-sm)', marginBottom: '0.75rem' }}>
              {adminMsg}
            </p>
          )}

          <form className="admin-panel-grid" onSubmit={handleCreateClient}>
            <div>
              <label className="cp-label" htmlFor="client-login">
                Клиент логині
              </label>
              <input
                id="client-login"
                type="text"
                className="cp-input"
                value={newClientLogin}
                onChange={(e) => setNewClientLogin(e.target.value)}
                placeholder="client_makpal"
                required
              />
            </div>
            <div>
              <label className="cp-label" htmlFor="client-name">
                Клиент аты
              </label>
              <input
                id="client-name"
                type="text"
                className="cp-input"
                value={newClientName}
                onChange={(e) => setNewClientName(e.target.value)}
                placeholder="Мақпал"
              />
            </div>
            <div>
              <label className="cp-label" htmlFor="client-pass">
                Құпия сөз
              </label>
              <input
                id="client-pass"
                type="password"
                className="cp-input"
                value={newClientPassword}
                onChange={(e) => setNewClientPassword(e.target.value)}
                placeholder="Кемінде 4 таңба"
                required
              />
            </div>
            <div>
              <label className="cp-label" htmlFor="client-proj">
                Жеке жоба атауы
              </label>
              <input
                id="client-proj"
                type="text"
                className="cp-input"
                value={newClientProject}
                onChange={(e) => setNewClientProject(e.target.value)}
                placeholder="Мысалы: Мақпал"
              />
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <button type="submit" className="cp-btn cp-btn--burgundy">
                Клиент аккаунтын құру
              </button>
            </div>
          </form>

          {clients.map((c) => (
            <div key={c.id} className="client-row-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                <div>
                  <strong>{c.display_name}</strong>{' '}
                  <span style={{ color: 'var(--color-text-muted)', fontSize: 'var(--text-sm)' }}>
                    (@{c.login})
                  </span>
                </div>
                <span style={{ fontSize: 'var(--text-xs)', color: 'var(--color-burgundy)', fontWeight: 600 }}>
                  Жоба: {c.projects.map((p) => p.name).join(', ') || 'Бекітілмеген'}
                </span>
              </div>

              <div className="perm-grid">
                {PERMISSION_LABELS.map(({ key, label }) => (
                  <label key={key} className="perm-toggle">
                    <input
                      type="checkbox"
                      checked={c.permissions[key]}
                      onChange={(e) => handleTogglePermission(c, key, e.target.checked)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>
          ))}

          <form
            onSubmit={handleSaveWhatsapp}
            style={{
              marginTop: '1.25rem',
              paddingTop: '1rem',
              borderTop: '1px solid var(--color-border)',
              display: 'flex',
              flexWrap: 'wrap',
              gap: '0.75rem',
              alignItems: 'flex-end',
            }}
          >
            <div style={{ flex: 1, minWidth: '220px' }}>
              <label className="cp-label" htmlFor="wa-phone">
                WhatsApp нөмірі («Сатып алу» батырмасы үшін)
              </label>
              <input
                id="wa-phone"
                type="text"
                className="cp-input"
                value={whatsappInput}
                onChange={(e) => setWhatsappInput(e.target.value)}
                placeholder="77001234567"
              />
            </div>
            <button type="submit" className="cp-btn cp-btn--secondary">
              Нөмірді сақтау
            </button>
          </form>
        </SurfaceCard>
      )}

      {loading ? (
        <SurfaceCard>
          <p style={{ color: 'var(--color-text-secondary)' }}>Жүктелуде...</p>
        </SurfaceCard>
      ) : !detail ? (
        <SurfaceCard>
          <p style={{ color: 'var(--color-text-secondary)' }}>
            Сізге бекітілген жоба әлі жоқ. Әкімшіге хабарласыңыз.
          </p>
        </SurfaceCard>
      ) : (
        <>
          <SurfaceCard accented>
            <div
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '0.5rem',
                marginBottom: '1rem',
              }}
            >
              <h2 style={{ fontSize: 'var(--text-xl)', fontWeight: 700 }}>{detail.name}</h2>
              {detail.client_display_name && (
                <span className="cp-status-pill">Клиент: {detail.client_display_name}</span>
              )}
            </div>

            <div className="project-sections-tabs" role="tablist" aria-label="Жоба бөлімдері">
              <button
                type="button"
                role="tab"
                aria-selected={activeSection === 'strategy'}
                className={`project-section-tab ${activeSection === 'strategy' ? 'project-section-tab--active' : ''}`}
                onClick={() => setActiveSection('strategy')}
              >
                Контент-стратегия
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeSection === 'plan'}
                className={`project-section-tab ${activeSection === 'plan' ? 'project-section-tab--active' : ''}`}
                onClick={() => setActiveSection('plan')}
              >
                Контент-план
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeSection === 'script'}
                className={`project-section-tab ${activeSection === 'script' ? 'project-section-tab--active' : ''}`}
                onClick={() => setActiveSection('script')}
              >
                Сценарий
              </button>
            </div>

            {activeSection === 'strategy' && (
              <div>
                {detail.can_view_strategy ? (
                  <div>
                    <label className="cp-label" htmlFor="project-strategy">
                      Контент-стратегия
                    </label>
                    <textarea
                      id="project-strategy"
                      className="cp-textarea"
                      style={{ minHeight: '240px' }}
                      value={strategyText}
                      disabled={!canEditStrategy}
                      onChange={(e) => {
                        const val = e.target.value;
                        setStrategyText(val);
                        strategyAuto.triggerSave({ projectId: detail.id, text: val });
                      }}
                      placeholder="Жобаның контент-стратегиясын осында жазыңыз..."
                    />
                  </div>
                ) : (
                  <p style={{ color: 'var(--color-text-secondary)' }}>
                    Контент-стратегияны көру рұқсаты әкімші тарапынан шектелген.
                  </p>
                )}
              </div>
            )}

            {activeSection === 'plan' && (
              <EditableTable
                firstColumnTitle="Рилс тақырыбы"
                secondColumnTitle="Референс"
                firstPlaceholder="Рилс тақырыбын жазыңыз..."
                secondPlaceholder="Сілтеме немесе референс..."
                rows={planRows}
                onChangeRows={(nextRows) => {
                  setPlanRows(nextRows);
                  planAuto.triggerSave({ projectId: detail.id, rows: nextRows });
                }}
                canEditExisting={canEditPlan}
                canAddRows={canAddPlanTopic}
                lockedRowCount={lockedPlanCount}
              />
            )}

            {activeSection === 'script' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div>
                  <label className="cp-label" htmlFor="project-script-title">
                    Заголовок
                  </label>
                  <input
                    id="project-script-title"
                    type="text"
                    className="cp-input"
                    value={scriptTitle}
                    disabled={!canEditScripts}
                    onChange={(e) => {
                      const val = e.target.value;
                      setScriptTitle(val);
                      scriptAuto.triggerSave({
                        projectId: detail.id,
                        title: val,
                        body: scriptBody,
                      });
                    }}
                    placeholder="Сценарий тақырыбы..."
                  />
                </div>
                <div>
                  <label className="cp-label" htmlFor="project-script-body">
                    Сценарий
                  </label>
                  <textarea
                    id="project-script-body"
                    className="cp-textarea"
                    style={{ minHeight: '240px' }}
                    value={scriptBody}
                    disabled={!canEditScripts}
                    onChange={(e) => {
                      const val = e.target.value;
                      setScriptBody(val);
                      scriptAuto.triggerSave({
                        projectId: detail.id,
                        title: scriptTitle,
                        body: val,
                      });
                    }}
                    placeholder="Сценарий мәтіні..."
                  />
                </div>
              </div>
            )}
          </SurfaceCard>

          <SurfaceCard>
            <h3 style={{ fontSize: 'var(--text-base)', fontWeight: 700, marginBottom: '0.85rem' }}>
              Пікірлер мен кері байланыс
            </h3>

            {detail.comments.length > 0 && (
              <div className="project-comments-list">
                {detail.comments.map((c) => (
                  <div key={c.id} className="project-comment-item">
                    <div className="project-comment-meta">
                      <span className="project-comment-author">
                        {c.author_name} ({c.author_role === 'ADMIN' ? 'Әкімші' : 'Клиент'})
                      </span>
                      <span>{new Date(c.created_at).toLocaleString('kk-KZ')}</span>
                    </div>
                    <p style={{ fontSize: 'var(--text-sm)' }}>{c.body}</p>
                  </div>
                ))}
              </div>
            )}

            {canComment && (
              <form onSubmit={handleAddComment} style={{ display: 'flex', gap: '0.65rem', flexWrap: 'wrap' }}>
                <input
                  type="text"
                  className="cp-input"
                  style={{ flex: 1, minWidth: '220px' }}
                  value={commentBody}
                  onChange={(e) => setCommentBody(e.target.value)}
                  placeholder="Пікір немесе ұсыныс қалдырыңыз..."
                />
                <button
                  type="submit"
                  className="cp-btn cp-btn--burgundy"
                  disabled={commentBusy || !commentBody.trim()}
                >
                  {commentBusy ? 'Жіберілуде...' : 'Жіберу'}
                </button>
              </form>
            )}
          </SurfaceCard>
        </>
      )}
    </div>
  );
}
