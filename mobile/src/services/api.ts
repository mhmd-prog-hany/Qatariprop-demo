/**
 * QatariProp Mobile — API Service
 * يتصل بـ FastAPI backend عبر /api/v1/*
 */
import axios, { AxiosInstance, AxiosError } from 'axios';
import * as SecureStore from 'expo-secure-store';

//  Config 
// غيّر هذا إلى IP/domain سيرفر الـ backend
export const BASE_URL = 'http://localhost:8000';
const TOKEN_KEY = 'qp_access_token';
const REFRESH_KEY = 'qp_refresh_token';

//  Axios instance 
const api: AxiosInstance = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
  timeout: 15000,
  headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
});

//  Token helpers 
export const saveTokens = async (access: string, refresh: string) => {
  await SecureStore.setItemAsync(TOKEN_KEY, access);
  await SecureStore.setItemAsync(REFRESH_KEY, refresh);
};

export const getAccessToken = () => SecureStore.getItemAsync(TOKEN_KEY);
export const getRefreshToken = () => SecureStore.getItemAsync(REFRESH_KEY);

export const clearTokens = async () => {
  await SecureStore.deleteItemAsync(TOKEN_KEY);
  await SecureStore.deleteItemAsync(REFRESH_KEY);
};

//  Request interceptor: attach Bearer 
api.interceptors.request.use(async (config) => {
  const token = await getAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

//  Response interceptor: auto refresh 
let isRefreshing = false;
let failedQueue: any[] = [];

const processQueue = (error: any, token: string | null = null) => {
  failedQueue.forEach((prom) => {
    if (error) prom.reject(error);
    else prom.resolve(token);
  });
  failedQueue = [];
};

api.interceptors.response.use(
  (res) => res,
  async (error: AxiosError) => {
    const original = error.config as any;
    if (error.response?.status === 401 && !original._retry) {
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          failedQueue.push({ resolve, reject });
        }).then((token) => {
          original.headers.Authorization = `Bearer ${token}`;
          return api(original);
        });
      }
      original._retry = true;
      isRefreshing = true;
      try {
        const refresh = await getRefreshToken();
        const { data } = await axios.post(`${BASE_URL}/api/v1/auth/refresh`, {
          refresh_token: refresh,
        });
        await saveTokens(data.access_token, data.refresh_token);
        processQueue(null, data.access_token);
        original.headers.Authorization = `Bearer ${data.access_token}`;
        return api(original);
      } catch (err) {
        processQueue(err, null);
        await clearTokens();
        return Promise.reject(err);
      } finally {
        isRefreshing = false;
      }
    }
    return Promise.reject(error);
  },
);

//  Auth 
export const authApi = {
  login: (username: string, password: string) =>
    api.post('/auth/login', { username, password }).then((r) => r.data),
  me: () => api.get('/auth/me').then((r) => r.data),
  logout: () => api.post('/auth/logout').then((r) => r.data),
};

//  Dashboard 
export const dashboardApi = {
  summary: () => api.get('/dashboard/summary').then((r) => r.data),
};

//  Analytics 
export const analyticsApi = {
  kpis: () => api.get('/analytics/kpis').then((r) => r.data),
  revenue: (period = 'monthly') =>
    api.get('/analytics/revenue', { params: { period } }).then((r) => r.data),
  occupancy: (months = 12) =>
    api.get('/analytics/occupancy', { params: { months } }).then((r) => r.data),
};

//  Properties 
export const propertiesApi = {
  list: (params?: {
    page?: number; page_size?: number;
    status?: string; type?: string; city?: string; q?: string;
  }) => api.get('/properties', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/properties/${id}`).then((r) => r.data),
};

//  Tenants 
export const tenantsApi = {
  list: (params?: { page?: number; page_size?: number; q?: string }) =>
    api.get('/tenants', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/tenants/${id}`).then((r) => r.data),
};

//  Contracts 
export const contractsApi = {
  list: (params?: {
    page?: number; page_size?: number;
    status?: string; property_id?: number; tenant_id?: number;
  }) => api.get('/contracts', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/contracts/${id}`).then((r) => r.data),
};

//  Payments 
export const paymentsApi = {
  list: (params?: {
    page?: number; page_size?: number;
    status?: string; contract_id?: number; tenant_id?: number;
  }) => api.get('/payments', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/payments/${id}`).then((r) => r.data),
};

//  Maintenance 
export const maintenanceApi = {
  list: (params?: {
    page?: number; page_size?: number;
    status?: string; priority?: string; property_id?: number;
  }) => api.get('/maintenance', { params }).then((r) => r.data),
  get: (id: number) => api.get(`/maintenance/${id}`).then((r) => r.data),
  create: (body: {
    property_id: number; title: string; description: string;
    category: string; priority: string;
  }) => api.post('/maintenance', body).then((r) => r.data),
};

//  Tenant Portal (بوابة المستأجر الذاتية) 
export const tenantPortalApi = {
  summary: () => api.get('/tenant-portal/summary').then((r) => r.data),
  lease: (params?: { page?: number; page_size?: number }) =>
    api.get('/tenant-portal/lease', { params }).then((r) => r.data),
  payments: (params?: { page?: number; page_size?: number; status?: string }) =>
    api.get('/tenant-portal/payments', { params }).then((r) => r.data),
  getPayment: (id: number) => api.get(`/tenant-portal/payments/${id}`).then((r) => r.data),
  payInvoice: (id: number, gateway?: string) =>
    api.post(`/tenant-portal/payments/${id}/pay`, { gateway }).then((r) => r.data),
  maintenance: (params?: { page?: number; page_size?: number; status?: string }) =>
    api.get('/tenant-portal/maintenance', { params }).then((r) => r.data),
  getMaintenance: (id: number) => api.get(`/tenant-portal/maintenance/${id}`).then((r) => r.data),
  createMaintenance: (body: {
    title: string; description: string; category: string; priority: string;
  }) => api.post('/tenant-portal/maintenance', body).then((r) => r.data),
  profile: () => api.get('/tenant-portal/profile').then((r) => r.data),
  updateProfile: (body: { phone?: string; email?: string }) =>
    api.patch('/tenant-portal/profile', body).then((r) => r.data),
};

export default api;
