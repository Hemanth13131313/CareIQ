import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  Ambulance,
  ArrowRight,
  BedDouble,
  ClipboardCheck,
  FileSearch,
  FileStack,
  RefreshCw,
  Send,
  Siren,
  Stethoscope,
  UserCheck,
  UserPlus,
  Users,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ApiError, apiRequest } from '../api/client'
import { StatusChip } from '../components/StatusChip'
import { useAuth } from '../context/AuthContext'

interface OverviewData {
  primary_hospital_id: string
  kpis: {
    total_patients: number
    pending_patient_registrations: number
    registered_doctors: number
    pending_doctor_verifications: number
    active_emergency_cases: number
    available_ambulances: number
    total_ambulances: number
    active_referrals: number
    emergency_referrals: number
    beds_total: number
    beds_available: number
    beds_occupied: number
    bed_occupancy_pct: number
    beds_cleaning: number
    open_discrepancies: number
    inpatients_discharge_scope: number
    open_infection_clusters: number
    unread_notifications: number
  }
  bed_occupancy_chart: {
    bed_type: string
    total: number
    available: number
    occupied: number
    reserved: number
    cleaning: number
  }[]
  referral_summary: { state: string; count: number }[]
  urgent_cases: {
    id: string
    case_code: string
    requester_name: string
    location_text: string
    reported_urgency: string
    clinician_reviewed_priority: string | null
    status: string
    created_at_utc: string
  }[]
  recent_activity: {
    id: string
    event_type: string
    entity_type: string
    entity_id: string
    on_behalf_of_clinician: string | null
    reason: string | null
    created_at_utc: string
  }[]
  source_note: string
}

const QUICK_ACTIONS = [
  { label: 'Register Patient', to: '/register/patient', icon: UserPlus },
  { label: 'Add Doctor', to: '/admin/doctors', icon: Stethoscope },
  { label: 'Create Emergency Case', to: '/admin/emergency', icon: Siren, emergency: true },
  { label: 'View Ambulance Contacts', to: '/admin/ambulances', icon: Ambulance },
  { label: 'Create Referral', to: '/admin/referrals/new', icon: Send },
  { label: 'Check Bed Availability', to: '/admin/beds', icon: BedDouble },
  { label: 'Analyze Medical Reports', to: '/admin/medical-records', icon: FileStack },
  { label: 'Review Discharge Readiness', to: '/admin/discharge', icon: ClipboardCheck },
]

export function OverviewPage() {
  const { auth } = useAuth()
  const [data, setData] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await apiRequest<OverviewData>('/api/v1/dashboard/overview')
      setData(res)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load dashboard metrics.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const k = data?.kpis

  const kpiCards = k
    ? [
        { label: 'Total Registered Patients', value: k.total_patients, to: '/admin/patients', icon: Users },
        { label: 'Pending Patient Registrations', value: k.pending_patient_registrations, to: '/admin/registrations/patients', icon: UserPlus, warn: k.pending_patient_registrations > 0 },
        { label: 'Registered Doctors', value: k.registered_doctors, to: '/admin/doctors', icon: Stethoscope },
        { label: 'Pending Doctor Verifications', value: k.pending_doctor_verifications, to: '/admin/registrations/doctors', icon: UserCheck, warn: k.pending_doctor_verifications > 0 },
        { label: 'Active Emergency Cases', value: k.active_emergency_cases, to: '/admin/emergency', icon: Siren, emergency: k.active_emergency_cases > 0 },
        { label: 'Available Ambulances', value: `${k.available_ambulances} / ${k.total_ambulances}`, to: '/admin/ambulances', icon: Ambulance },
        { label: 'Active Referrals', value: k.active_referrals, to: '/admin/referrals', icon: Send },
        { label: 'Available Hospital Beds', value: `${k.beds_available} / ${k.beds_total}`, to: '/admin/beds', icon: BedDouble },
        { label: 'Bed Occupancy', value: `${k.bed_occupancy_pct}%`, to: '/admin/beds', icon: BedDouble, warn: k.bed_occupancy_pct >= 85 },
        { label: 'Pending Discrepancies', value: k.open_discrepancies, to: '/admin/record-review', icon: FileSearch, warn: k.open_discrepancies > 0 },
        { label: 'Pending Discharges', value: k.inpatients_discharge_scope, to: '/admin/discharge', icon: ClipboardCheck },
        { label: 'Active Infection Alerts', value: k.open_infection_clusters, to: '/admin/infection', icon: Activity, warn: k.open_infection_clusters > 0 },
      ]
    : []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#14243A]">
            Hospital Operations Dashboard
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Signed in as <strong>{auth?.user.display_name}</strong> • Live database-driven metrics (synthetic academic dataset).
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-semibold text-[#14243A] hover:bg-[#F5F8FC]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh Metrics
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#DC2626]">
          {error}
        </div>
      )}

      {/* 8 Quick Actions */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="text-xs font-bold uppercase tracking-wider text-[#64748B]">Quick Actions</div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
          {QUICK_ACTIONS.map((qa) => {
            const Icon = qa.icon
            return (
              <Link
                key={qa.to}
                to={qa.to}
                className={`rounded-xl border px-3 py-2.5 flex flex-col items-start gap-2 text-xs font-semibold transition-colors ${
                  qa.emergency
                    ? 'border-red-200 bg-[#FEF2F2] text-[#DC2626] hover:bg-red-100'
                    : 'border-[#E2E8F0] bg-[#F5F8FC] text-[#14243A] hover:border-[#1463DF] hover:bg-[#EAF3FF] hover:text-[#1463DF]'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="leading-snug">{qa.label}</span>
              </Link>
            )
          })}
        </div>
      </div>

      {/* 12 Live DB KPI Cards */}
      {loading && !data ? (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-10 text-center text-sm text-[#64748B]">
          Loading live dashboard counts...
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {kpiCards.map((c) => {
            const Icon = c.icon
            return (
              <Link
                key={c.label}
                to={c.to}
                className={`rounded-xl border p-4 transition-colors hover:shadow-xs ${
                  c.emergency
                    ? 'border-red-200 bg-[#FEF2F2]'
                    : 'border-[#E2E8F0] bg-white hover:border-[#1463DF]'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="text-xs font-medium text-[#64748B] leading-snug">{c.label}</div>
                  <div
                    className={`h-8 w-8 rounded-lg inline-flex items-center justify-center shrink-0 ${
                      c.emergency
                        ? 'bg-red-100 text-[#DC2626]'
                        : c.warn
                          ? 'bg-amber-50 text-[#D97706]'
                          : 'bg-[#EAF3FF] text-[#1463DF]'
                    }`}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </div>
                </div>
                <div
                  className={`text-2xl font-bold tabular-nums mt-2 ${
                    c.emergency ? 'text-[#DC2626]' : 'text-[#14243A]'
                  }`}
                >
                  {c.value}
                </div>
              </Link>
            )
          })}
        </div>
      )}

      {/* Charts & Operational Lists */}
      <div className="grid lg:grid-cols-12 gap-5">
        {/* Bed Occupancy Chart */}
        <div className="lg:col-span-7 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-[#14243A]">Bed Occupancy by Type</h2>
              <p className="text-[11px] text-[#64748B]">Primary facility ({data?.primary_hospital_id}) live status snapshot</p>
            </div>
            <Link to="/admin/beds/forecast" className="inline-flex items-center gap-1 text-xs font-semibold text-[#1463DF] hover:underline">
              7-day forecast <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.bed_occupancy_chart ?? []} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="bed_type" tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="occupied" stackId="a" fill="#123B75" name="Occupied" />
                <Bar dataKey="reserved" stackId="a" fill="#3B82F6" name="Reserved" />
                <Bar dataKey="cleaning" stackId="a" fill="#D97706" name="Cleaning" />
                <Bar dataKey="available" stackId="a" fill="#16A34A" name="Available" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Urgent Emergency Cases */}
        <div className="lg:col-span-5 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#DC2626] flex items-center gap-1.5">
              <Siren className="h-4 w-4" aria-hidden="true" />
              Urgent Emergency Cases
            </h2>
            <Link to="/admin/emergency" className="text-xs font-semibold text-[#1463DF] hover:underline">
              Open queue
            </Link>
          </div>
          {!data?.urgent_cases.length ? (
            <div className="py-10 text-center text-xs text-[#64748B]">No unresolved emergency cases.</div>
          ) : (
            <div className="space-y-2.5">
              {data.urgent_cases.map((c) => (
                <Link
                  key={c.id}
                  to="/admin/emergency"
                  className="block rounded-lg border border-red-100 bg-[#FEF2F2]/50 p-3 hover:border-red-300"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-[#14243A] tabular-nums">{c.case_code}</span>
                    <StatusChip status={c.status} />
                  </div>
                  <div className="text-xs text-[#334155] mt-1">{c.requester_name} • {c.location_text}</div>
                  <div className="text-[10px] text-[#DC2626] font-semibold mt-0.5">
                    Reported: {c.reported_urgency} • Reviewed: {c.clinician_reviewed_priority ?? 'Pending human review'}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Referral Summary */}
        <div className="lg:col-span-5 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#14243A]">Referral Status Summary (PS-001)</h2>
            <Link to="/admin/referrals" className="text-xs font-semibold text-[#1463DF] hover:underline">View all</Link>
          </div>
          {!data?.referral_summary.length ? (
            <div className="py-8 text-center text-xs text-[#64748B]">No referrals recorded yet.</div>
          ) : (
            <div className="divide-y divide-[#E2E8F0]">
              {data.referral_summary.map((r) => (
                <div key={r.state} className="py-2 flex items-center justify-between text-xs">
                  <StatusChip status={r.state} />
                  <span className="font-bold text-[#14243A] tabular-nums">{r.count}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent Activity */}
        <div className="lg:col-span-7 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-[#14243A]">Recent Activity (Audit Trail)</h2>
            <Link to="/admin/audit-logs" className="text-xs font-semibold text-[#1463DF] hover:underline">Full audit log</Link>
          </div>
          {!data?.recent_activity.length ? (
            <div className="py-8 text-center text-xs text-[#64748B]">No activity recorded yet.</div>
          ) : (
            <div className="divide-y divide-[#E2E8F0]">
              {data.recent_activity.map((ev) => (
                <div key={ev.id} className="py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <span className="font-semibold text-[#123B75]">{ev.event_type}</span>{' '}
                    <span className="text-[#64748B]">({ev.entity_type})</span>
                    {ev.on_behalf_of_clinician && (
                      <span className="ml-2 text-[10px] rounded bg-[#EAF3FF] px-1.5 py-0.5 text-[#123B75]">
                        on behalf of {ev.on_behalf_of_clinician}
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-[#64748B] tabular-nums">
                    {new Date(ev.created_at_utc).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {data?.source_note && (
        <p className="text-[11px] text-[#64748B] text-right">{data.source_note}</p>
      )}
    </div>
  )
}
