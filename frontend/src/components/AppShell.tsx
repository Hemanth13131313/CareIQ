import { ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import {
  Activity,
  Ambulance,
  BarChart3,
  BedDouble,
  Bell,
  Bot,
  Building2,
  ChevronDown,
  ClipboardCheck,
  Cpu,
  Database,
  FileSearch,
  FileStack,
  FlaskConical,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  Search,
  Send,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Siren,
  Sparkles,
  Stethoscope,
  UserCheck,
  UserPlus,
  Users,
  WifiOff,
  X,
} from 'lucide-react'
import { apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { ProvenanceBadge } from './StatusChip'

interface NavItem {
  to: string
  label: string
  icon: typeof LayoutDashboard
  end?: boolean
  emergency?: boolean
  badgeKey?: 'emergency' | 'notifications' | 'patientRegs' | 'doctorRegs'
}

interface NavGroup {
  title: string
  items: NavItem[]
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: 'Overview',
    items: [{ to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true }],
  },
  {
    title: 'Registrations & Directory',
    items: [
      {
        to: '/admin/registrations/patients',
        label: 'Patient Registrations',
        icon: UserPlus,
        badgeKey: 'patientRegs',
      },
      {
        to: '/admin/registrations/doctors',
        label: 'Doctor Registrations',
        icon: UserCheck,
        badgeKey: 'doctorRegs',
      },
      { to: '/admin/patients', label: 'Patients', icon: Users },
      { to: '/admin/doctors', label: 'Doctors', icon: Stethoscope },
      { to: '/admin/hospitals', label: 'Hospitals', icon: Building2 },
    ],
  },
  {
    title: 'Emergency & Transport',
    items: [
      {
        to: '/admin/emergency',
        label: 'Emergency Cases',
        icon: Siren,
        emergency: true,
        badgeKey: 'emergency',
      },
      { to: '/admin/ambulances', label: 'Ambulance Directory', icon: Ambulance },
    ],
  },
  {
    title: 'Clinical Operations',
    items: [
      { to: '/admin/referrals', label: 'Patient Referrals', icon: Send },
      { to: '/admin/beds', label: 'Bed Allocation', icon: BedDouble },
      { to: '/admin/medical-records', label: 'Medical Records', icon: FileStack },
      { to: '/admin/record-review', label: 'Report Discrepancies', icon: FileSearch },
      { to: '/admin/discharge', label: 'Discharge Readiness', icon: ClipboardCheck },
      { to: '/admin/infection', label: 'Infection Surveillance', icon: Activity },
    ],
  },
  {
    title: 'AI & Evaluation',
    items: [
      { to: '/admin/ai-lab', label: 'AI Intelligence Lab', icon: FlaskConical },
      { to: '/admin/agents', label: 'Agent Activity Center', icon: Bot },
      { to: '/admin/datasets', label: 'Dataset Registry', icon: Database },
      { to: '/admin/models', label: 'Model Registry', icon: Cpu },
      { to: '/admin/evaluations', label: 'Evaluation Center', icon: BarChart3 },
      { to: '/admin/demo-center', label: 'Demo Center', icon: Sparkles },
    ],
  },
  {
    title: 'Governance & System',
    items: [
      { to: '/admin/reports', label: 'Analytics and Reports', icon: BarChart3 },
      {
        to: '/admin/notifications',
        label: 'Notifications',
        icon: Bell,
        badgeKey: 'notifications',
      },
      { to: '/admin/audit-logs', label: 'Audit Logs', icon: ShieldCheck },
      { to: '/admin/system-health', label: 'System Health', icon: HeartPulse },
      { to: '/admin/settings', label: 'Settings', icon: Settings },
    ],
  },
]

interface QuickCounts {
  emergency: number
  notifications: number
  patientRegs: number
  doctorRegs: number
}

interface SearchResults {
  patients: { id: string; label: string; url: string }[]
  patient_registrations: { id: string; label: string; url: string }[]
  doctors: { id: string; label: string; url: string }[]
  ambulances: { id: string; label: string; url: string }[]
  emergencies: { id: string; label: string; url: string }[]
  referrals: { id: string; label: string; url: string }[]
}

interface NotificationItem {
  id: string
  category: string
  severity: string
  title: string
  message: string
  action_url: string | null
  is_read: boolean
  created_at_utc: string
}

export function AppShell({ children }: { children: ReactNode }) {
  const { auth, aiStatus, backendReachable, browserOnline, pendingOfflineDraftCount, logout } =
    useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [counts, setCounts] = useState<QuickCounts>({
    emergency: 0,
    notifications: 0,
    patientRegs: 0,
    doctorRegs: 0,
  })
  const [nowText, setNowText] = useState(() =>
    new Date().toLocaleString(undefined, {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    }),
  )
  const [quickOpen, setQuickOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [notifs, setNotifs] = useState<NotificationItem[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<SearchResults | null>(null)
  const [searchOpen, setSearchOpen] = useState(false)

  const navigate = useNavigate()
  const searchWrapRef = useRef<HTMLDivElement>(null)
  const quickWrapRef = useRef<HTMLDivElement>(null)
  const notifWrapRef = useRef<HTMLDivElement>(null)
  const profileWrapRef = useRef<HTMLDivElement>(null)

  const loadShellCounts = useCallback(async () => {
    try {
      const data = await apiRequest('/api/v1/dashboard/overview')
      setCounts({
        emergency: data.kpis?.active_emergency_cases ?? 0,
        notifications: data.kpis?.unread_notifications ?? 0,
        patientRegs: data.kpis?.pending_patient_registrations ?? 0,
        doctorRegs: data.kpis?.pending_doctor_verifications ?? 0,
      })
    } catch {
      // Ignore transient poll failure
    }
  }, [])

  const loadNotifications = useCallback(async () => {
    try {
      const data = await apiRequest('/api/v1/notifications?limit=6')
      setNotifs(data.items ?? [])
      setCounts((prev) => ({ ...prev, notifications: data.unread_count ?? prev.notifications }))
    } catch {
      // Ignore
    }
  }, [])

  useEffect(() => {
    void loadShellCounts()
    const timer = window.setInterval(() => {
      void loadShellCounts()
    }, 30000)
    const clock = window.setInterval(() => {
      setNowText(
        new Date().toLocaleString(undefined, {
          weekday: 'short',
          day: '2-digit',
          month: 'short',
          year: 'numeric',
          hour: '2-digit',
          minute: '2-digit',
        }),
      )
    }, 30000)
    return () => {
      window.clearInterval(timer)
      window.clearInterval(clock)
    }
  }, [loadShellCounts])

  // Debounced global search
  useEffect(() => {
    const trimmed = searchQuery.trim()
    if (trimmed.length < 2) {
      setSearchResults(null)
      return
    }
    const handle = window.setTimeout(async () => {
      try {
        const res = await apiRequest<SearchResults>(
          `/api/v1/dashboard/search?q=${encodeURIComponent(trimmed)}`,
        )
        setSearchResults(res)
        setSearchOpen(true)
      } catch {
        setSearchResults(null)
      }
    }, 260)
    return () => window.clearTimeout(handle)
  }, [searchQuery])

  // Close popovers on outside click
  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      const target = e.target as Node
      if (searchWrapRef.current && !searchWrapRef.current.contains(target)) setSearchOpen(false)
      if (quickWrapRef.current && !quickWrapRef.current.contains(target)) setQuickOpen(false)
      if (notifWrapRef.current && !notifWrapRef.current.contains(target)) setNotifOpen(false)
      if (profileWrapRef.current && !profileWrapRef.current.contains(target)) setProfileOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  const handleLogout = async () => {
    await logout()
    navigate('/admin/login')
  }

  const markNotifRead = async (id: string, url: string | null) => {
    try {
      await apiRequest(`/api/v1/notifications/${id}/read`, { method: 'POST' })
      await loadNotifications()
    } catch {
      // Ignore
    }
    setNotifOpen(false)
    if (url) navigate(url)
  }

  const renderSidebarNav = (onNavigate?: () => void) => (
    <nav aria-label="Primary administration navigation" className="flex-1 px-3 py-3 space-y-4 overflow-y-auto">
      {NAV_GROUPS.map((group) => (
        <div key={group.title}>
          <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
            {group.title}
          </div>
          <div className="space-y-0.5">
            {group.items.map((item) => {
              const Icon = item.icon
              const badgeVal = item.badgeKey ? counts[item.badgeKey] : 0
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={onNavigate}
                  className={({ isActive }) => {
                    if (item.emergency) {
                      return `flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                        isActive
                          ? 'bg-[#DC2626] text-white shadow-xs'
                          : 'text-[#DC2626] bg-[#FEF2F2]/70 hover:bg-[#FEF2F2] border border-red-100'
                      }`
                    }
                    return `flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-[#EAF3FF] text-[#1463DF] border border-blue-200/70'
                        : 'text-[#334155] hover:bg-[#F5F8FC] hover:text-[#14243A]'
                    }`
                  }}
                >
                  {({ isActive }) => (
                    <>
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon
                          className={`h-4 w-4 shrink-0 ${
                            item.emergency
                              ? isActive
                                ? 'text-white'
                                : 'text-[#DC2626]'
                              : isActive
                                ? 'text-[#1463DF]'
                                : 'text-[#64748B]'
                          }`}
                          aria-hidden="true"
                        />
                        <span className="truncate">{item.label}</span>
                      </span>
                      {badgeVal > 0 && (
                        <span
                          className={`inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular-nums ${
                            item.emergency
                              ? isActive
                                ? 'bg-white text-[#DC2626]'
                                : 'bg-[#DC2626] text-white'
                              : 'bg-[#1463DF] text-white'
                          }`}
                        >
                          {badgeVal}
                        </span>
                      )}
                    </>
                  )}
                </NavLink>
              )
            })}
          </div>
        </div>
      ))}
    </nav>
  )

  const searchTotal = searchResults
    ? searchResults.patients.length +
      searchResults.patient_registrations.length +
      searchResults.doctors.length +
      searchResults.ambulances.length +
      searchResults.emergencies.length +
      searchResults.referrals.length
    : 0

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F8FC] text-[#14243A]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-[#1463DF] focus:px-3 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      {/* Academic prototype banner */}
      <div className="no-print bg-[#123B75] text-white text-xs px-4 py-1.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-medium">
          <ShieldAlert className="h-3.5 w-3.5 text-[#93C5FD] shrink-0" aria-hidden="true" />
          <span>
            CareIQ Academic Prototype — Synthetic data only • Admin-operated clinical workflows • Not for real patient care.
          </span>
        </div>
        <div className="flex items-center gap-3 text-[11px] text-blue-100">
          <Link to="/" className="underline hover:text-white">
            Public Portal
          </Link>
          {auth?.demo_reference_date && (
            <span className="tabular-nums">Ref date: {auth.demo_reference_date}</span>
          )}
        </div>
      </div>

      {/* Connectivity banner */}
      {(!backendReachable || !browserOnline || pendingOfflineDraftCount > 0) && (
        <div
          role="status"
          className="no-print bg-amber-50 border-b border-amber-200 px-4 py-2 text-xs text-amber-900 flex flex-wrap items-center justify-between gap-2"
        >
          <div className="flex items-center gap-2">
            <WifiOff className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {!backendReachable
                ? 'Local CareIQ backend unreachable — synthetic referral drafts stay queued in IndexedDB until reconnect.'
                : !browserOnline
                  ? 'Internet offline — local CareIQ ERP continues operating; GenAI uses labelled MANUAL / TEMPLATE mode.'
                  : `${pendingOfflineDraftCount} offline synthetic referral draft(s) queued for sync.`}
            </span>
          </div>
          {pendingOfflineDraftCount > 0 && (
            <Link to="/admin/referrals/new" className="font-semibold underline hover:text-amber-950">
              Review Draft Queue
            </Link>
          )}
        </div>
      )}

      <div className="flex flex-1 min-h-0">
        {/* Desktop White ERP Sidebar */}
        <aside className="no-print hidden lg:flex lg:w-64 lg:flex-col bg-white border-r border-[#E2E8F0] shrink-0">
          <div className="px-4 py-4 border-b border-[#E2E8F0]">
            <Link to="/admin" className="flex items-center gap-2.5">
              <div className="h-9 w-9 rounded-lg bg-[#1463DF] flex items-center justify-center font-bold text-white shadow-xs">
                CIQ
              </div>
              <div className="min-w-0">
                <div className="text-base font-bold tracking-tight text-[#123B75]">CareIQ</div>
                <div className="text-[11px] font-medium text-[#64748B] truncate">
                  Healthcare ERP Console
                </div>
              </div>
            </Link>
          </div>

          {renderSidebarNav()}

          <div className="p-3 border-t border-[#E2E8F0]">
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center justify-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] px-3 py-2 text-xs font-semibold text-[#14243A] hover:bg-red-50 hover:text-[#DC2626] hover:border-red-200 transition-colors"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Logout</span>
            </button>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <div
              className="fixed inset-0 bg-[#14243A]/40"
              aria-hidden="true"
              onClick={() => setMobileOpen(false)}
            />
            <aside className="relative z-50 flex w-72 max-w-[85vw] flex-col bg-white border-r border-[#E2E8F0] shadow-xl">
              <div className="flex items-center justify-between px-4 py-3.5 border-b border-[#E2E8F0]">
                <span className="font-bold text-[#123B75]">CareIQ ERP Menu</span>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                  className="p-1.5 rounded-lg text-[#64748B] hover:bg-[#F5F8FC]"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              {renderSidebarNav(() => setMobileOpen(false))}
              <div className="p-3 border-t border-[#E2E8F0]">
                <button
                  type="button"
                  onClick={handleLogout}
                  className="w-full flex items-center justify-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] px-3 py-2 text-xs font-semibold text-[#14243A]"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Logout</span>
                </button>
              </div>
            </aside>
          </div>
        )}

        {/* Right Area: Top Bar + Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="no-print sticky top-0 z-30 bg-white border-b border-[#E2E8F0] px-4 lg:px-6 py-2.5 flex items-center justify-between gap-3">
            {/* Left: mobile menu + Global search */}
            <div className="flex items-center gap-3 flex-1 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="lg:hidden rounded-lg p-1.5 text-[#334155] hover:bg-[#F5F8FC]"
              >
                <Menu className="h-5 w-5" />
              </button>

              <div ref={searchWrapRef} className="relative flex-1 max-w-md">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={searchQuery}
                  onFocus={() => searchResults && setSearchOpen(true)}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search patients, registrations, doctors, ambulances, emergencies..."
                  aria-label="Global admin search"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-sm text-[#14243A] placeholder:text-[#64748B] focus:bg-white focus:border-[#1463DF]"
                />
                {searchOpen && searchResults && (
                  <div className="absolute left-0 right-0 mt-1.5 rounded-xl border border-[#E2E8F0] bg-white shadow-lg max-h-80 overflow-y-auto z-50 divide-y divide-[#E2E8F0]">
                    {searchTotal === 0 ? (
                      <div className="px-4 py-3 text-xs text-[#64748B]">
                        No matching records found for “{searchQuery}”.
                      </div>
                    ) : (
                      (
                        [
                          ['Patients', searchResults.patients],
                          ['Patient Registrations', searchResults.patient_registrations],
                          ['Doctors', searchResults.doctors],
                          ['Ambulances', searchResults.ambulances],
                          ['Emergency Cases', searchResults.emergencies],
                          ['Referrals', searchResults.referrals],
                        ] as const
                      ).map(
                        ([label, items]) =>
                          items.length > 0 && (
                            <div key={label} className="py-1.5">
                              <div className="px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                                {label}
                              </div>
                              {items.map((it) => (
                                <button
                                  key={it.id}
                                  type="button"
                                  onClick={() => {
                                    setSearchOpen(false)
                                    setSearchQuery('')
                                    navigate(it.url)
                                  }}
                                  className="w-full text-left px-3 py-1.5 text-xs text-[#14243A] hover:bg-[#EAF3FF] hover:text-[#1463DF]"
                                >
                                  {it.label}
                                </button>
                              ))}
                            </div>
                          ),
                      )
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* Right controls */}
            <div className="flex items-center gap-2 shrink-0">
              <div className="hidden xl:block text-xs text-[#64748B] tabular-nums pr-1">
                {nowText}
              </div>

              {aiStatus && (
                <div className="hidden md:block">
                  <ProvenanceBadge mode={aiStatus.active_mode} modelId={aiStatus.model_id} />
                </div>
              )}

              {/* Quick Actions Menu */}
              <div ref={quickWrapRef} className="relative hidden sm:block">
                <button
                  type="button"
                  onClick={() => setQuickOpen((o) => !o)}
                  aria-haspopup="menu"
                  aria-expanded={quickOpen}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#104EB5] transition-colors"
                >
                  <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Quick Action</span>
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                {quickOpen && (
                  <div className="absolute right-0 mt-1.5 w-56 rounded-xl border border-[#E2E8F0] bg-white shadow-lg py-1.5 z-50 text-xs">
                    {[
                      ['Register Patient (Public Form)', '/register/patient'],
                      ['Add Doctor to Directory', '/admin/doctors'],
                      ['Create Emergency Case', '/admin/emergency'],
                      ['View Ambulance Contacts', '/admin/ambulances'],
                      ['Create Referral (PS-001)', '/admin/referrals/new'],
                      ['Check Bed Availability', '/admin/beds'],
                      ['Analyze Medical Reports', '/admin/medical-records'],
                      ['Review Discharge Readiness', '/admin/discharge'],
                    ].map(([label, dest]) => (
                      <button
                        key={dest}
                        type="button"
                        onClick={() => {
                          setQuickOpen(false)
                          navigate(dest)
                        }}
                        className="w-full text-left px-3.5 py-2 text-[#14243A] hover:bg-[#EAF3FF] hover:text-[#1463DF] font-medium"
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Emergency Shortcut */}
              <Link
                to="/admin/emergency"
                aria-label={`Emergency cases (${counts.emergency} unresolved)`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-[#FEF2F2] px-2.5 py-1.5 text-xs font-semibold text-[#DC2626] hover:bg-red-100 transition-colors"
              >
                <Siren className="h-4 w-4" aria-hidden="true" />
                <span className="hidden md:inline">Emergency</span>
                {counts.emergency > 0 && (
                  <span className="rounded-full bg-[#DC2626] px-1.5 py-0.5 text-[10px] text-white tabular-nums">
                    {counts.emergency}
                  </span>
                )}
              </Link>

              {/* Notifications Bell */}
              <div ref={notifWrapRef} className="relative">
                <button
                  type="button"
                  onClick={() => {
                    const next = !notifOpen
                    setNotifOpen(next)
                    if (next) void loadNotifications()
                  }}
                  aria-label={`Notifications (${counts.notifications} unread)`}
                  className="relative rounded-lg border border-[#E2E8F0] bg-white p-1.5 text-[#334155] hover:bg-[#F5F8FC]"
                >
                  <Bell className="h-4 w-4" aria-hidden="true" />
                  {counts.notifications > 0 && (
                    <span className="absolute -top-1 -right-1 inline-flex min-w-[16px] h-4 items-center justify-center rounded-full bg-[#1463DF] px-1 text-[10px] font-bold text-white tabular-nums">
                      {counts.notifications > 9 ? '9+' : counts.notifications}
                    </span>
                  )}
                </button>
                {notifOpen && (
                  <div className="absolute right-0 mt-1.5 w-80 rounded-xl border border-[#E2E8F0] bg-white shadow-lg z-50 overflow-hidden">
                    <div className="px-3.5 py-2.5 border-b border-[#E2E8F0] flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#14243A]">Notifications</span>
                      <Link
                        to="/admin/notifications"
                        onClick={() => setNotifOpen(false)}
                        className="text-[11px] font-semibold text-[#1463DF] hover:underline"
                      >
                        View all
                      </Link>
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-[#E2E8F0]">
                      {notifs.length === 0 ? (
                        <div className="px-4 py-6 text-center text-xs text-[#64748B]">
                          No notifications yet.
                        </div>
                      ) : (
                        notifs.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={() => void markNotifRead(n.id, n.action_url)}
                            className={`w-full text-left px-3.5 py-2.5 hover:bg-[#F5F8FC] ${
                              n.is_read ? 'opacity-75' : 'bg-[#EAF3FF]/40'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span
                                className={`text-[11px] font-semibold ${
                                  n.severity === 'CRITICAL' ? 'text-[#DC2626]' : 'text-[#1463DF]'
                                }`}
                              >
                                {n.category.replace(/_/g, ' ')}
                              </span>
                              {!n.is_read && (
                                <span className="h-2 w-2 rounded-full bg-[#1463DF]" aria-hidden="true" />
                              )}
                            </div>
                            <div className="text-xs font-semibold text-[#14243A] mt-0.5 truncate">
                              {n.title}
                            </div>
                            <div className="text-[11px] text-[#64748B] line-clamp-2 mt-0.5">
                              {n.message}
                            </div>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Admin Profile Dropdown */}
              <div ref={profileWrapRef} className="relative">
                <button
                  type="button"
                  onClick={() => setProfileOpen((o) => !o)}
                  aria-label="Administrator profile menu"
                  className="inline-flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#14243A] hover:bg-[#F5F8FC]"
                >
                  <span className="h-6 w-6 rounded-full bg-[#1463DF] text-white inline-flex items-center justify-center text-[11px] font-bold">
                    A
                  </span>
                  <span className="hidden md:inline max-w-[120px] truncate font-semibold">
                    {auth?.user.display_name ?? 'Administrator'}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 text-[#64748B]" aria-hidden="true" />
                </button>
                {profileOpen && (
                  <div className="absolute right-0 mt-1.5 w-60 rounded-xl border border-[#E2E8F0] bg-white shadow-lg p-2 z-50 text-xs space-y-1">
                    <div className="px-2.5 py-2 border-b border-[#E2E8F0]">
                      <div className="font-semibold text-[#14243A]">{auth?.user.display_name}</div>
                      <div className="text-[#64748B]">{auth?.user.email}</div>
                      <div className="mt-1 inline-flex rounded bg-[#EAF3FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#123B75]">
                        Administrator (Admin-Only Console)
                      </div>
                    </div>
                    <Link
                      to="/admin/settings"
                      onClick={() => setProfileOpen(false)}
                      className="block rounded-lg px-2.5 py-2 text-[#14243A] hover:bg-[#F5F8FC]"
                    >
                      System Settings
                    </Link>
                    <Link
                      to="/admin/audit-logs"
                      onClick={() => setProfileOpen(false)}
                      className="block rounded-lg px-2.5 py-2 text-[#14243A] hover:bg-[#F5F8FC]"
                    >
                      Audit Logs
                    </Link>
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full text-left rounded-lg px-2.5 py-2 text-[#DC2626] font-semibold hover:bg-[#FEF2F2]"
                    >
                      Logout
                    </button>
                  </div>
                )}
              </div>
            </div>
          </header>

          <main id="main-content" className="flex-1 p-4 sm:p-6 lg:p-7 max-w-[1480px] w-full mx-auto">
            {children}
          </main>
        </div>
      </div>
    </div>
  )
}
