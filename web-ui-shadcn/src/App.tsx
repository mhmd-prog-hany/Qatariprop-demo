/**
 * App.tsx – QatariProp full UI with all pages, real dark mode, and complete sidebar
 */
import { Routes, Route, NavLink, Navigate, useLocation } from 'react-router-dom'
import {
  LayoutDashboard, Bell, BarChart2, Building2, Users, FileText, Wallet,
  Wrench, DollarSign, Percent, Settings, Sun, Moon, ChevronLeft,
  ChevronRight, Menu, UserCircle, LogOut, Bot, Palette, FolderOpen, Calculator, ShieldCheck,
  Briefcase, UserCheck, MessageCircle, ArrowUpFromLine, Crown, Cpu,
} from 'lucide-react'
import { useState } from 'react'
import { Toaster } from '@/components/ui/toaster'
import { useTheme } from '@/context/ThemeContext'

//  Pages 
import Dashboard from '@/pages/Dashboard'
import Reports from '@/pages/Reports'
import Notifications from '@/pages/Notifications'
import Properties from '@/pages/Properties'
import Tenants from '@/pages/Tenants'
import Contracts from '@/pages/Contracts'
import Payments from '@/pages/Payments'
import Maintenance from '@/pages/Maintenance'
import Expenses from '@/pages/Expenses'
import Commissions from '@/pages/Commissions'
import SettingsPage from '@/pages/SettingsPage'
import Login from '@/pages/Login'
import AIAssistant from '@/pages/AIAssistant'
import WhiteLabel from '@/pages/WhiteLabel'
import Documents from '@/pages/Documents'
import Valuation from '@/pages/Valuation'
import Audit from '@/pages/Audit'
import CRM from '@/pages/CRM'
import Visitors from '@/pages/Visitors'
import WhatsApp from '@/pages/WhatsApp'
import ImportExport from '@/pages/ImportExport'
import OwnerPortal from '@/pages/OwnerPortal'
import TenantPortal from '@/pages/TenantPortal'
import IoT from '@/pages/IoT'

//  Nav config 
const NAV_GROUPS = [
  {
    label: 'الرئيسية',
    items: [
      { to: '/dashboard',      icon: LayoutDashboard, label: 'لوحة التحكم' },
      { to: '/reports',        icon: BarChart2,        label: 'التقارير' },
      { to: '/notifications',  icon: Bell,             label: 'الإشعارات' },
    ],
  },
  {
    label: 'إدارة العقارات',
    items: [
      { to: '/properties',     icon: Building2,        label: 'العقارات' },
      { to: '/tenants',        icon: Users,            label: 'المستأجرون' },
      { to: '/contracts',      icon: FileText,         label: 'العقود' },
    ],
  },
  {
    label: 'المالية',
    items: [
      { to: '/payments',       icon: Wallet,           label: 'المدفوعات' },
      { to: '/expenses',       icon: DollarSign,       label: 'المصروفات' },
      { to: '/commissions',    icon: Percent,          label: 'العمولات' },
    ],
  },
  {
    label: 'الصيانة',
    items: [
      { to: '/maintenance',    icon: Wrench,           label: 'الصيانة' },
    ],
  },
  {
    label: 'أدوات متقدمة',
    items: [
      { to: '/ai-assistant',   icon: Bot,              label: 'المساعد الذكي' },
      { to: '/documents',      icon: FolderOpen,       label: 'المستندات' },
      { to: '/white-label',    icon: Palette,          label: 'العلامة التجارية' },
      { to: '/valuation',      icon: Calculator,       label: 'تقييم العقارات' },
      { to: '/audit',          icon: ShieldCheck,      label: 'سجل التدقيق' },
      { to: '/crm',            icon: Briefcase,        label: 'العملاء (CRM)' },
      { to: '/visitors',       icon: UserCheck,        label: 'إدارة الزوار' },
      { to: '/whatsapp',       icon: MessageCircle,    label: 'واتساب' },
      { to: '/import-export',  icon: ArrowUpFromLine,  label: 'استيراد/تصدير' },
      { to: '/owner-portal',   icon: Crown,            label: 'بوابة المالك' },
      { to: '/tenant-portal-staff', icon: Users,       label: 'بوابة المستأجرين' },
      { to: '/iot',            icon: Cpu,              label: 'إنترنت الأشياء' },
    ],
  },
]

//  Sidebar 
function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const { theme, toggleTheme } = useTheme()

  return (
    <aside
      dir="rtl"
      className={`
        relative flex flex-col shrink-0 min-h-screen border-l
        bg-card text-card-foreground
        transition-all duration-300 ease-in-out
        ${collapsed ? 'w-16' : 'w-60'}
      `}
    >
      {/* Logo */}
      <div className={`flex items-center border-b px-4 h-16 gap-3 ${collapsed ? 'justify-center px-2' : ''}`}>
        <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary text-primary-foreground font-bold text-sm shrink-0">
          QP
        </div>
        {!collapsed && (
          <div>
            <span className="text-sm font-bold text-primary">QatariProp</span>
            <p className="text-[10px] text-muted-foreground leading-none">نظام إدارة العقارات</p>
          </div>
        )}
      </div>

      {/* Collapse toggle */}
      <button
        onClick={onToggle}
        className="absolute -left-3 top-[72px] z-10 flex items-center justify-center w-6 h-6 rounded-full border bg-background shadow-sm hover:bg-muted transition-colors"
      >
        {collapsed ? <ChevronLeft className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
      </button>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto py-4 space-y-4 px-2">
        {NAV_GROUPS.map(group => (
          <div key={group.label}>
            {!collapsed && (
              <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-widest px-3 mb-1">
                {group.label}
              </p>
            )}
            <div className="space-y-0.5">
              {group.items.map(({ to, icon: Icon, label }) => (
                <NavLink
                  key={to}
                  to={to}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-150
                     ${isActive
                       ? 'bg-primary text-primary-foreground shadow-sm'
                       : 'text-muted-foreground hover:bg-muted hover:text-foreground'
                     }
                     ${collapsed ? 'justify-center' : ''}
                    `
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {!collapsed && <span>{label}</span>}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Bottom controls */}
      <div className={`border-t p-3 space-y-1 ${collapsed ? 'flex flex-col items-center' : ''}`}>
        {/* Dark mode toggle */}
        <button
          onClick={toggleTheme}
          title={theme === 'dark' ? 'الوضع الفاتح' : 'الوضع الداكن'}
          className={`flex items-center gap-3 w-full px-3 py-2 rounded-lg text-sm text-muted-foreground hover:bg-muted hover:text-foreground transition-colors ${collapsed ? 'justify-center' : ''}`}
        >
          {theme === 'dark'
            ? <Sun className="h-4 w-4 shrink-0" />
            : <Moon className="h-4 w-4 shrink-0" />
          }
          {!collapsed && <span>{theme === 'dark' ? 'الوضع الفاتح' : 'الوضع الداكن'}</span>}
        </button>

        {/* Settings */}
        <NavLink
          to="/settings"
          className={({ isActive }) =>
            `flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors
             ${isActive ? 'bg-primary text-primary-foreground' : 'text-muted-foreground hover:bg-muted hover:text-foreground'}
             ${collapsed ? 'justify-center' : ''}
            `
          }
        >
          <Settings className="h-4 w-4 shrink-0" />
          {!collapsed && <span>الإعدادات</span>}
        </NavLink>

        {/* Old system link */}
        {!collapsed && (
          <a
            href="/dashboard"
            className="flex items-center gap-3 px-3 py-2 rounded-lg text-xs text-muted-foreground hover:bg-muted transition-colors"
          >
            <LogOut className="h-3 w-3 shrink-0" />
            <span>النظام القديم</span>
          </a>
        )}
      </div>
    </aside>
  )
}

//  Topbar 
function Topbar({ onMenuClick }: { onMenuClick: () => void }) {
  const location = useLocation()
  const title = [
    ...NAV_GROUPS.flatMap(g => g.items),
    { to: '/settings', label: 'الإعدادات' },
  ].find(n => n.to === location.pathname)?.label ?? 'QatariProp'

  return (
    <header className="flex items-center justify-between h-16 px-6 border-b bg-background/80 backdrop-blur-sm sticky top-0 z-10">
      <div className="flex items-center gap-3">
        <button onClick={onMenuClick} className="md:hidden p-1.5 rounded-lg hover:bg-muted">
          <Menu className="h-5 w-5" />
        </button>
        <h2 className="text-base font-semibold">{title}</h2>
      </div>
      <div className="flex items-center gap-2">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <UserCircle className="h-5 w-5" />
          <span className="hidden sm:inline">مدير النظام</span>
        </div>
      </div>
    </header>
  )
}

//  Layout 
function Layout({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  return (
    <div className="flex min-h-screen bg-background text-foreground" dir="rtl">
      {/* Mobile overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 bg-black/40 md:hidden" onClick={() => setMobileOpen(false)} />
      )}

      {/* Sidebar - desktop */}
      <div className="hidden md:flex">
        <Sidebar collapsed={collapsed} onToggle={() => setCollapsed(c => !c)} />
      </div>

      {/* Sidebar - mobile */}
      <div className={`fixed inset-y-0 right-0 z-50 md:hidden transition-transform duration-300 ${mobileOpen ? 'translate-x-0' : 'translate-x-full'}`}>
        <Sidebar collapsed={false} onToggle={() => setMobileOpen(false)} />
      </div>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <Topbar onMenuClick={() => setMobileOpen(o => !o)} />
        <main className="flex-1 overflow-auto">
          {children}
        </main>
      </div>
    </div>
  )
}

//  App 
export default function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/*" element={
          <Layout>
            <Routes>
              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="/dashboard"     element={<Dashboard />} />
              <Route path="/reports"       element={<Reports />} />
              <Route path="/notifications" element={<Notifications />} />
              <Route path="/properties"    element={<Properties />} />
              <Route path="/tenants"       element={<Tenants />} />
              <Route path="/contracts"     element={<Contracts />} />
              <Route path="/payments"      element={<Payments />} />
              <Route path="/expenses"      element={<Expenses />} />
              <Route path="/commissions"   element={<Commissions />} />
              <Route path="/maintenance"   element={<Maintenance />} />
              <Route path="/ai-assistant"  element={<AIAssistant />} />
              <Route path="/documents"     element={<Documents />} />
              <Route path="/white-label"   element={<WhiteLabel />} />
              <Route path="/valuation"     element={<Valuation />} />
              <Route path="/audit"         element={<Audit />} />
              <Route path="/crm"           element={<CRM />} />
              <Route path="/visitors"      element={<Visitors />} />
              <Route path="/whatsapp"      element={<WhatsApp />} />
              <Route path="/import-export" element={<ImportExport />} />
              <Route path="/owner-portal"  element={<OwnerPortal />} />
              <Route path="/tenant-portal-staff" element={<TenantPortal />} />
              <Route path="/iot"           element={<IoT />} />
              <Route path="/settings"      element={<SettingsPage />} />
            </Routes>
          </Layout>
        } />
      </Routes>
      <Toaster />
    </>
  )
}
