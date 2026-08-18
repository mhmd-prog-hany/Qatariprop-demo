/**
 * useQueries.ts – React Query hooks wired to the backend API.
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  fetchDashboardStats,
  fetchProperties,
  fetchTenants,
  fetchPayments,
  fetchMaintenance,
  fetchNotifications,
  fetchContracts,
  fetchExpenses,
  fetchCommissions,
  markNotificationRead,
} from '@/lib/api';

export const useDashboardStats = () =>
  useQuery({ queryKey: ['dashboard-stats'], queryFn: fetchDashboardStats, refetchInterval: 30_000 });

export const useProperties = (page = 1) =>
  useQuery({ queryKey: ['properties', page], queryFn: () => fetchProperties(page) });

export const useTenants = (page = 1) =>
  useQuery({ queryKey: ['tenants', page], queryFn: () => fetchTenants(page) });

export const usePayments = (page = 1) =>
  useQuery({ queryKey: ['payments', page], queryFn: () => fetchPayments(page) });

export const useMaintenance = (page = 1) =>
  useQuery({ queryKey: ['maintenance', page], queryFn: () => fetchMaintenance(page) });

export const useNotifications = (page = 1) =>
  useQuery({ queryKey: ['notifications', page], queryFn: () => fetchNotifications(page), refetchInterval: 60_000 });

export const useContracts = (page = 1) =>
  useQuery({ queryKey: ['contracts', page], queryFn: () => fetchContracts(page) });

export const useExpenses = (page = 1) =>
  useQuery({ queryKey: ['expenses', page], queryFn: () => fetchExpenses(page) });

export const useCommissions = (page = 1) =>
  useQuery({ queryKey: ['commissions', page], queryFn: () => fetchCommissions(page) });

export const useMarkRead = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  });
};

import {
  fetchUserProfile,
  updateUserProfile,
  changePassword,
  fetchNotificationPrefs,
  updateNotificationPrefs,
  fetchCompanySettings,
  updateCompanySettings,
  type ChangePasswordRequest,
  type NotificationPrefs,
  type CompanySettings,
  type UserProfile,
} from '@/lib/api';

export const useUserProfile = () =>
  useQuery({ queryKey: ['user-profile'], queryFn: fetchUserProfile });

export const useNotificationPrefs = () =>
  useQuery({ queryKey: ['notification-prefs'], queryFn: fetchNotificationPrefs });

export const useCompanySettings = (companyId: number) =>
  useQuery({
    queryKey: ['company-settings', companyId],
    queryFn: () => fetchCompanySettings(companyId),
    enabled: companyId > 0,
  });

export const useUpdateProfile = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<UserProfile>) => updateUserProfile(data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['user-profile'] }),
  });
};

export const useUpdateNotificationPrefs = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<NotificationPrefs>) => updateNotificationPrefs(data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notification-prefs'] }),
  });
};

export const useUpdateCompanySettings = (companyId: number) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: Partial<CompanySettings>) => updateCompanySettings(companyId, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['company-settings', companyId] }),
  });
};

export const useChangePassword = () =>
  useMutation({ mutationFn: (data: ChangePasswordRequest) => changePassword(data) });
