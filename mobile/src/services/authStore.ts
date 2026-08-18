/**
 * Auth store — Zustand
 * يخزن حالة المستخدم الحالي في الذاكرة
 */
import { create } from 'zustand';
import { authApi, saveTokens, clearTokens } from './api';

interface User {
  id: number;
  username: string;
  email: string;
  role: string;
  first_name?: string;
  last_name?: string;
  preferred_language: string;
  is_active: boolean;
}

interface AuthState {
  user: User | null;
  isLoading: boolean;
  error: string | null;
  isAuthenticated: boolean;

  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  loadMe: () => Promise<void>;
  clearError: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isLoading: false,
  error: null,
  isAuthenticated: false,

  login: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const data = await authApi.login(username, password);
      await saveTokens(data.access_token, data.refresh_token);
      set({ user: data.user, isAuthenticated: true, isLoading: false });
    } catch (err: any) {
      const msg =
        err?.response?.data?.detail ||
        'فشل تسجيل الدخول. تحقق من بيانات الدخول.';
      set({ error: msg, isLoading: false });
    }
  },

  logout: async () => {
    try {
      await authApi.logout();
    } catch (_) {}
    await clearTokens();
    set({ user: null, isAuthenticated: false, error: null });
  },

  loadMe: async () => {
    set({ isLoading: true });
    try {
      const user = await authApi.me();
      set({ user, isAuthenticated: true, isLoading: false });
    } catch (_) {
      await clearTokens();
      set({ user: null, isAuthenticated: false, isLoading: false });
    }
  },

  clearError: () => set({ error: null }),
}));
