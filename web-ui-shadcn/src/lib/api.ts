/**
 * api.ts – Axios instance wired to the QatariProp FastAPI backend.
 */
import axios from 'axios';

const BASE_URL = (import.meta as any).env?.VITE_API_URL ?? '';

export const api = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
  timeout: 15_000,
});

api.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  r => r,
  err => {
    if (
      (err.response?.status === 401 || err.response?.status === 403) &&
      window.location.pathname !== '/app/login'
    ) {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      window.location.href = '/app/login';
    }
    return Promise.reject(err);
  }
);

//  Types 

export interface DashboardStats {
  total_properties: number;
  occupied_properties: number;
  total_tenants: number;
  active_contracts: number;
  monthly_revenue: number;
  overdue_payments: number;
  pending_maintenance: number;
  occupancy_rate: number;
}

export interface Property {
  id: number;
  name: string;
  property_type: string;
  status: string;
  district?: string;
  city?: string;
  monthly_rent?: number;
  area_sqm?: number;
}

export interface Tenant {
  id: number;
  full_name: string;
  phone?: string;
  email?: string;
  is_active: boolean;
  is_blacklisted: boolean;
}

export interface Payment {
  id: number;
  amount: number;
  status: string;
  due_date: string;
  paid_date?: string;
  payment_type: string;
}

export interface MaintenanceRequest {
  id: number;
  title: string;
  status: string;
  priority: string;
  created_at: string;
  property_id?: number;
}

export interface Notification {
  id: number;
  title: string;
  body: string;
  title_ar?: string;
  body_ar?: string;
  icon: string;
  priority: string;
  is_read: boolean;
  created_at: string;
  action_url?: string;
}

export interface Contract {
  id: number;
  tenant_name?: string;
  property_name?: string;
  start_date: string;
  end_date: string;
  monthly_rent: number;
  status: string;
  contract_type?: string;
}

export interface Expense {
  id: number;
  title: string;
  amount: number;
  category: string;
  date: string;
  property_name?: string;
  status?: string;
}

export interface Commission {
  id: number;
  agent_name?: string;
  property_name?: string;
  amount: number;
  rate: number;
  status: string;
  created_at: string;
}

//  Fetchers 

export const fetchDashboardStats = () =>
  api.get<DashboardStats>('/api/v1/dashboard/stats').then(r => r.data);

export const fetchProperties = (page = 1, pageSize = 20) =>
  api.get<{ items: Property[]; total: number }>('/api/v1/properties', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchTenants = (page = 1, pageSize = 20) =>
  api.get<{ items: Tenant[]; total: number }>('/api/v1/tenants', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchPayments = (page = 1, pageSize = 20) =>
  api.get<{ items: Payment[]; total: number }>('/api/v1/payments', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchMaintenance = (page = 1, pageSize = 20) =>
  api.get<{ items: MaintenanceRequest[]; total: number }>('/api/v1/maintenance', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchNotifications = (page = 1, pageSize = 20) =>
  api.get<{ items: Notification[]; total: number; unread_count: number }>(
    '/enterprise/notifications/inbox',
    { params: { page, page_size: pageSize } }
  ).then(r => r.data);

export const fetchContracts = (page = 1, pageSize = 20) =>
  api.get<{ items: Contract[]; total: number }>('/api/v1/contracts', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchExpenses = (page = 1, pageSize = 20) =>
  api.get<{ items: Expense[]; total: number }>('/api/v1/expenses', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const fetchCommissions = (page = 1, pageSize = 20) =>
  api.get<{ items: Commission[]; total: number }>('/api/v1/commissions', {
    params: { page, page_size: pageSize },
  }).then(r => r.data);

export const markNotificationRead = (id: number) =>
  api.post(`/enterprise/notifications/${id}/read`).then(r => r.data);

//  Settings Types 

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  first_name?: string;
  last_name?: string;
  preferred_language: string;
  role: string;
}

export interface NotificationPrefs {
  email_enabled: boolean;
  whatsapp_enabled: boolean;
  browser_enabled: boolean;
  maintenance_alerts: boolean;
  payment_reminders: boolean;
  contract_expiry: boolean;
}

export interface CompanySettings {
  name?: string;
  name_ar?: string;
  email?: string;
  phone?: string;
  address?: string;
  logo_url?: string;
  primary_color?: string;
  default_language?: string;
  default_currency?: string;
  late_fee_percentage?: number;
  grace_period_days?: number;
  contract_expiry_reminder_days?: number;
  rent_reminder_days?: number;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

//  Settings Fetchers 

export const fetchUserProfile = () =>
  api.get<UserProfile>('/api/v1/auth/me').then(r => r.data);

export const updateUserProfile = (data: Partial<UserProfile>) =>
  api.patch<UserProfile>('/api/v1/auth/me', data).then(r => r.data);

export const changePassword = (data: ChangePasswordRequest) =>
  api.post('/api/v1/auth/change-password', data).then(r => r.data);

export const fetchNotificationPrefs = () =>
  api.get<NotificationPrefs>('/api/v1/auth/notification-prefs').then(r => r.data);

export const updateNotificationPrefs = (data: Partial<NotificationPrefs>) =>
  api.put<NotificationPrefs>('/api/v1/auth/notification-prefs', data).then(r => r.data);

export const fetchCompanySettings = (companyId: number) =>
  api.get<CompanySettings>(`/enterprise/companies/${companyId}/settings`).then(r => r.data);

export const updateCompanySettings = (companyId: number, data: Partial<CompanySettings>) =>
  api.put<CompanySettings>(`/enterprise/companies/${companyId}/settings`, data).then(r => r.data);
