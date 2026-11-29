export type UserRole = 'ADMIN' | 'CLIENT';

export interface ClientPermissions {
  can_view_strategy: boolean;
  can_edit_strategy: boolean;
  can_add_topics: boolean;
  can_edit_content_plan: boolean;
  can_edit_scripts: boolean;
  can_comment: boolean;
}

export interface AuthUser {
  id: number;
  login: string;
  display_name: string;
  role: UserRole;
  is_managed: boolean;
  permissions: ClientPermissions;
}

export interface AppSettings {
  reels_turnkey_price: string;
  whatsapp_phone: string;
  user_settings?: Record<string, string>;
}

export type ContentPlanPeriod = 'week' | 'month' | 'year';

export interface ContentPlanRow {
  id?: number;
  sort_order?: number;
  topic: string;
  reference_url: string;
}

export interface ReelsNote {
  title: string;
  script: string;
  updated_at?: string;
}

export interface StoriesPlan {
  content: string;
  updated_at?: string;
}

export interface IdeaRow {
  id?: number;
  sort_order?: number;
  title: string;
  reference_url: string;
}

export interface ProjectSummary {
  id: number;
  name: string;
  is_default: boolean;
  client_user_id: number | null;
  client_login: string | null;
  client_display_name: string | null;
  updated_at: string;
}

export interface ProjectComment {
  id: number;
  body: string;
  created_at: string;
  author_id: number;
  author_name: string;
  author_role: UserRole;
}

export interface ProjectDetail extends ProjectSummary {
  strategy_text: string;
  can_view_strategy: boolean;
  script_title: string;
  script_body: string;
  plan_rows: ContentPlanRow[];
  comments: ProjectComment[];
}

export interface ClientAccount {
  id: number;
  login: string;
  display_name: string;
  created_at: string;
  permissions: ClientPermissions;
  projects: { id: number; name: string }[];
}

export interface InstagramMetrics {
  followers: number | null;
  reach: number | null;
  views: number | null;
  likes: number | null;
  comments: number | null;
  saves: number | null;
  shares: number | null;
  audience_growth: number | null;
}

export interface InstagramStatus {
  connected: boolean;
  ig_account_id: string | null;
  ig_username: string | null;
  last_synced_at: string | null;
  metrics: InstagramMetrics | null;
  oauth: {
    configured: boolean;
    oauth_url: string | null;
  };
}

export type BottomNavTab = 'home' | 'projects' | 'ideas' | 'statistics';

export type AppRoute =
  | { name: 'home' }
  | { name: 'projects' }
  | { name: 'ideas' }
  | { name: 'statistics' }
  | { name: 'content-plan' }
  | { name: 'reels' }
  | { name: 'stories' }
  | { name: 'service'; serviceId: 'reels-script' | 'editing' | 'strategy' | 'reels-30' | 'reels-turnkey' }
  | { name: 'my-editing' }
  | { name: 'ideas-channel' };
