import type {
  AppSettings,
  AuthUser,
  ClientAccount,
  ClientPermissions,
  ContentPlanPeriod,
  ContentPlanRow,
  IdeaRow,
  InstagramStatus,
  ProjectDetail,
  ProjectSummary,
  ReelsNote,
  StoriesPlan,
} from '../types';

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

  const text = await response.text();
  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { error: text };
    }
  }

  if (!response.ok) {
    const errMsg =
      typeof data === 'object' && data !== null && 'error' in data
        ? String((data as { error: unknown }).error)
        : 'Серверлік қате орын алды.';
    throw new ApiError(errMsg, response.status);
  }

  return data as T;
}

export const api = {
  auth: {
    me: () =>
      request<{ needs_setup: boolean; admin_login: string | null; user: AuthUser | null }>(
        '/api/auth/me',
      ),
    setup: (payload: { login: string; display_name: string; password: string }) =>
      request<{ user: AuthUser }>('/api/auth/setup', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    register: (payload: { login: string; display_name: string; password: string }) =>
      request<{ user: AuthUser }>('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    login: (payload: { login: string; password: string }) =>
      request<{ user: AuthUser }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    logout: () =>
      request<{ ok: boolean }>('/api/auth/logout', {
        method: 'POST',
        body: JSON.stringify({}),
      }),
  },

  settings: {
    get: () => request<AppSettings>('/api/settings'),
    update: (payload: Partial<AppSettings>) =>
      request<AppSettings>('/api/settings', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
  },

  contentPlan: {
    get: (period: ContentPlanPeriod) =>
      request<{ period: ContentPlanPeriod; rows: ContentPlanRow[] }>(
        `/api/content-plan?period=${encodeURIComponent(period)}`,
      ),
    save: (period: ContentPlanPeriod, rows: ContentPlanRow[]) =>
      request<{ period: ContentPlanPeriod; rows: ContentPlanRow[] }>('/api/content-plan', {
        method: 'PUT',
        body: JSON.stringify({ period, rows }),
      }),
  },

  reels: {
    get: () => request<ReelsNote>('/api/reels'),
    save: (payload: { title: string; script: string }) =>
      request<ReelsNote>('/api/reels', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
  },

  stories: {
    get: () => request<StoriesPlan>('/api/stories'),
    save: (payload: { content: string }) =>
      request<StoriesPlan>('/api/stories', {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
  },

  ideas: {
    get: () => request<{ rows: IdeaRow[] }>('/api/ideas'),
    save: (rows: IdeaRow[]) =>
      request<{ rows: IdeaRow[] }>('/api/ideas', {
        method: 'PUT',
        body: JSON.stringify({ rows }),
      }),
  },

  projects: {
    list: () => request<{ projects: ProjectSummary[] }>('/api/projects'),
    get: (id: number) => request<ProjectDetail>(`/api/projects/${id}`),
    create: (payload: { name: string; client_user_id?: number | null }) =>
      request<ProjectDetail>('/api/projects', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    updateMeta: (id: number, payload: { name?: string; client_user_id?: number | null }) =>
      request<ProjectDetail>(`/api/projects/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
    remove: (id: number) =>
      request<{ ok: boolean }>(`/api/projects/${id}`, {
        method: 'DELETE',
      }),
    saveStrategy: (id: number, strategy_text: string) =>
      request<ProjectDetail>(`/api/projects/${id}/strategy`, {
        method: 'PUT',
        body: JSON.stringify({ strategy_text }),
      }),
    savePlan: (id: number, rows: ContentPlanRow[]) =>
      request<ProjectDetail>(`/api/projects/${id}/plan`, {
        method: 'PUT',
        body: JSON.stringify({ rows }),
      }),
    saveScript: (id: number, payload: { script_title: string; script_body: string }) =>
      request<ProjectDetail>(`/api/projects/${id}/script`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
    addComment: (id: number, body: string) =>
      request<ProjectDetail>(`/api/projects/${id}/comments`, {
        method: 'POST',
        body: JSON.stringify({ body }),
      }),
  },

  adminClients: {
    list: () => request<{ clients: ClientAccount[] }>('/api/admin/clients'),
    create: (payload: {
      login: string;
      password: string;
      display_name: string;
      project_name?: string;
      project_id?: number | null;
      permissions?: Partial<ClientPermissions>;
    }) =>
      request<{ id: number; login: string; display_name: string }>('/api/admin/clients', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    update: (
      id: number,
      payload: {
        login?: string;
        display_name?: string;
        password?: string;
        permissions?: Partial<ClientPermissions>;
      },
    ) =>
      request<{ ok: boolean }>(`/api/admin/clients/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }),
  },

  instagram: {
    status: () => request<InstagramStatus>('/api/instagram/status'),
    connect: (payload: { ig_account_id: string; access_token: string }) =>
      request<InstagramStatus>('/api/instagram/connect', {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    refresh: () =>
      request<InstagramStatus>('/api/instagram/refresh', {
        method: 'POST',
        body: JSON.stringify({}),
      }),
    disconnect: () =>
      request<{ connected: boolean; metrics: null }>('/api/instagram/disconnect', {
        method: 'DELETE',
      }),
  },
};
