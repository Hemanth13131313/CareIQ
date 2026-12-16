import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Ambulance, Phone, Plus, RefreshCw, Search } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface AmbulanceItem {
  id: string
  driver_code: string
  driver_name: string
  primary_phone: string
  alt_phone: string | null
  vehicle_reg_no: string
  service_provider: string
  hospital_id: string | null
  hospital_name: string | null
  service_area: string
  city_or_district: string
  ambulance_type: string
  availability_status: string
  is_publicly_listed: boolean
  is_active: boolean
  is_synthetic_demo: boolean
  admin_notes: string | null
  last_availability_update_utc: string
  active_assignment: {
    id: string
    status: string
    emergency_case_id: string | null
    referral_id: string | null
    dispatch_confirmed: boolean
  } | null
}

interface AssignmentRow {
  id: string
  driver_code: string
  emergency_case_id: string | null
  referral_id: string | null
  status: string
  dispatch_confirmed: boolean
  notes: string | null
  assigned_at_utc: string
  closed_at_utc: string | null
}

export function AmbulancesPage() {
  const [items, setItems] = useState<AmbulanceItem[]>([])
  const [history, setHistory] = useState<AssignmentRow[]>([])
  const [tab, setTab] = useState<'directory' | 'history'>('directory')
  const [q, setQ] = useState('')
  const [typeFilter, setTypeFilter] = useState('ALL')
  const [availFilter, setAvailFilter] = useState('ALL')
  const [areaFilter, setAreaFilter] = useState('')
  const [showAdd, setShowAdd] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const [form, setForm] = useState({
    driver_code: '',
    driver_name: '',
    primary_phone: '+91-00000-00199',
    vehicle_reg_no: '',
    service_provider: 'CareIQ Demo Fleet',
    service_area: '',
    city_or_district: 'Nalgonda',
    ambulance_type: 'BLS',
    availability_status: 'AVAILABLE',
    is_publicly_listed: false,
    is_synthetic_demo: true,
    admin_notes: 'Fictional demonstration entry',
  })

  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams()
      if (q.trim()) p.set('q', q.trim())
      if (typeFilter !== 'ALL') p.set('ambulance_type', typeFilter)
      if (availFilter !== 'ALL') p.set('availability_status', availFilter)
      if (areaFilter.trim()) p.set('service_area', areaFilter.trim())
      const [res, hres] = await Promise.all([
        apiRequest<{ items: AmbulanceItem[] }>(`/api/v1/ambulances?${p}`),
        apiRequest<{ items: AssignmentRow[] }>('/api/v1/ambulances/assignments/history'),
      ])
      setItems(res.items ?? [])
      setHistory(hres.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load ambulance directory.')
    }
  }, [q, typeFilter, availFilter, areaFilter])

  useEffect(() => {
    void load()
  }, [load])

  const createAmb = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    setMsg(null)
    try {
      await apiRequest('/api/v1/ambulances', { method: 'POST', body: JSON.stringify(form) })
      setMsg('Ambulance record created (fictional demo directory).')
      setShowAdd(false)
      setForm({ ...form, driver_code: '', driver_name: '', vehicle_reg_no: '', service_area: '' })
      await load()
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Unable to add ambulance.')
    }
  }

  const updateStatus = async (id: string, availability_status: string) => {
    setErr(null)
    try {
      await apiRequest(`/api/v1/ambulances/${id}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ availability_status }),
      })
      setMsg(`Ambulance status updated to ${availability_status}.`)
      await load()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Could not update status.')
    }
  }

  const updateTrip = async (assignmentId: string, status: string) => {
    setErr(null)
    try {
      await apiRequest(`/api/v1/ambulances/assignments/${assignmentId}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status, dispatch_confirmed: status === 'ON_TRIP' ? true : undefined }),
      })
      setMsg(`Trip assignment marked ${status}.`)
      await load()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Trip update failed.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <Ambulance className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Ambulance Driver Directory
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Manually maintained demonstration records with non-dialable placeholder numbers. One active trip per ambulance enforced by the database.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button type="button" onClick={() => setShowAdd((s) => !s)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#104EB5]">
            <Plus className="h-3.5 w-3.5" /> Add Ambulance
          </button>
        </div>
      </div>

      <div className="flex gap-2 border-b border-[#E2E8F0]">
        <button type="button" onClick={() => setTab('directory')} className={`px-4 py-2 text-xs font-semibold border-b-2 ${tab === 'directory' ? 'border-[#1463DF] text-[#1463DF]' : 'border-transparent text-[#64748B]'}`}>
          Directory ({items.length})
        </button>
        <button type="button" onClick={() => setTab('history')} className={`px-4 py-2 text-xs font-semibold border-b-2 ${tab === 'history' ? 'border-[#1463DF] text-[#1463DF]' : 'border-transparent text-[#64748B]'}`}>
          Assignment History ({history.length})
        </button>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      {showAdd && (
        <form onSubmit={createAmb} className="rounded-xl border border-blue-200 bg-white p-5 grid sm:grid-cols-3 gap-3 text-xs">
          <input required placeholder="Driver ID (e.g. AMB-DRV-106) *" value={form.driver_code} onChange={(e) => setForm({ ...form, driver_code: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Driver Full Name *" value={form.driver_name} onChange={(e) => setForm({ ...form, driver_name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Primary Phone *" value={form.primary_phone} onChange={(e) => setForm({ ...form, primary_phone: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Vehicle Reg No *" value={form.vehicle_reg_no} onChange={(e) => setForm({ ...form, vehicle_reg_no: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Service Area *" value={form.service_area} onChange={(e) => setForm({ ...form, service_area: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <select value={form.ambulance_type} onChange={(e) => setForm({ ...form, ambulance_type: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2">
            <option value="BLS">Basic Life Support (BLS)</option>
            <option value="ALS">Advanced Life Support (ALS)</option>
            <option value="CRITICAL_CARE">Critical Care Transport</option>
            <option value="PATIENT_TRANSPORT">Patient Transport</option>
            <option value="OTHER">Other</option>
          </select>
          <label className="sm:col-span-2 inline-flex items-center gap-2 text-[#334155]">
            <input type="checkbox" checked={form.is_publicly_listed} onChange={(e) => setForm({ ...form, is_publicly_listed: e.target.checked })} />
            Authorized for public emergency page listing
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-semibold">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#1463DF] px-4 py-1.5 font-semibold text-white">Save</button>
          </div>
        </form>
      )}

      {tab === 'directory' ? (
        <>
          <div className="flex flex-wrap gap-3 items-center rounded-xl border border-[#E2E8F0] bg-white p-3">
            <div className="relative flex-1 min-w-[180px]">
              <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search driver name, ID, phone, vehicle..." className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-xs" />
            </div>
            <input placeholder="Filter area..." value={areaFilter} onChange={(e) => setAreaFilter(e.target.value)} className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs w-40" />
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label="Filter ambulance type" className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs">
              <option value="ALL">All Types</option>
              <option value="BLS">BLS</option>
              <option value="ALS">ALS</option>
              <option value="CRITICAL_CARE">Critical Care</option>
              <option value="PATIENT_TRANSPORT">Patient Transport</option>
              <option value="OTHER">Other</option>
            </select>
            <select value={availFilter} onChange={(e) => setAvailFilter(e.target.value)} aria-label="Filter availability" className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs">
              <option value="ALL">All Availability</option>
              <option value="AVAILABLE">Available</option>
              <option value="ASSIGNED">Assigned</option>
              <option value="ON_TRIP">On Trip</option>
              <option value="UNAVAILABLE">Unavailable</option>
              <option value="UNDER_MAINTENANCE">Under Maintenance</option>
              <option value="UNKNOWN">Unknown</option>
            </select>
          </div>

          <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
            {items.map((a) => (
              <div key={a.id} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-bold text-sm text-[#14243A]">{a.driver_name}</div>
                    <div className="text-[11px] text-[#64748B] tabular-nums">{a.driver_code} • {a.vehicle_reg_no}</div>
                  </div>
                  <StatusChip status={a.availability_status} />
                </div>

                <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
                  <span className="rounded bg-[#EAF3FF] px-2 py-0.5 text-[#123B75]">{a.ambulance_type.replace(/_/g, ' ')}</span>
                  <span className={`rounded px-2 py-0.5 ${a.is_publicly_listed ? 'bg-emerald-50 text-emerald-800 border border-emerald-200' : 'bg-slate-100 text-slate-600'}`}>
                    {a.is_publicly_listed ? 'Publicly Listed' : 'Admin Only'}
                  </span>
                  {a.is_synthetic_demo && <span className="rounded bg-amber-50 border border-amber-200 px-2 py-0.5 text-amber-900">Fictional Demo</span>}
                </div>

                <div className="text-xs text-[#334155] space-y-1">
                  <div><span className="text-[#64748B]">Area:</span> {a.service_area} ({a.city_or_district})</div>
                  <div><span className="text-[#64748B]">Provider:</span> {a.service_provider}</div>
                  <div className="flex items-center gap-2 pt-1">
                    <a href={`tel:${a.primary_phone.replace(/\s+/g, '')}`} className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-[#EAF3FF] px-2.5 py-1 text-xs font-semibold text-[#1463DF] hover:bg-blue-100 tabular-nums">
                      <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                      {a.primary_phone}
                    </a>
                    <span className="text-[10px] text-[#64748B]">Opens dialer (not auto-connected)</span>
                  </div>
                </div>

                {a.active_assignment && (
                  <div className="rounded-lg border border-blue-200 bg-[#EAF3FF]/60 p-2.5 text-[11px] space-y-2">
                    <div className="font-semibold text-[#123B75]">
                      Active Assignment ({a.active_assignment.status}) • Dispatch confirmed: {a.active_assignment.dispatch_confirmed ? 'Yes' : 'No'}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {a.active_assignment.status === 'ACTIVE' && (
                        <button type="button" onClick={() => void updateTrip(a.active_assignment!.id, 'ON_TRIP')} className="rounded bg-[#1463DF] px-2 py-1 text-white font-semibold">Start Trip</button>
                      )}
                      <button type="button" onClick={() => void updateTrip(a.active_assignment!.id, 'COMPLETED')} className="rounded bg-[#16A34A] px-2 py-1 text-white font-semibold">Complete</button>
                      <button type="button" onClick={() => void updateTrip(a.active_assignment!.id, 'CANCELLED')} className="rounded border border-red-200 bg-white px-2 py-1 text-[#DC2626] font-semibold">Cancel</button>
                    </div>
                  </div>
                )}

                <div className="flex items-center justify-between gap-2 pt-2 border-t border-[#E2E8F0]">
                  <select
                    aria-label={`Update availability for ${a.driver_code}`}
                    value={a.availability_status}
                    disabled={Boolean(a.active_assignment)}
                    onChange={(e) => void updateStatus(a.id, e.target.value)}
                    className="rounded border border-[#E2E8F0] px-2 py-1 text-[11px] disabled:opacity-50"
                  >
                    <option value="AVAILABLE">Available</option>
                    <option value="UNAVAILABLE">Unavailable</option>
                    <option value="UNDER_MAINTENANCE">Maintenance</option>
                    <option value="UNKNOWN">Unknown</option>
                    <option value="ASSIGNED">Assigned</option>
                    <option value="ON_TRIP">On Trip</option>
                  </select>
                  <span className="text-[10px] text-[#64748B] tabular-nums">
                    Upd: {new Date(a.last_availability_update_utc).toLocaleTimeString()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
              <tr>
                <th className="px-4 py-3 font-semibold">Ambulance</th>
                <th className="px-4 py-3 font-semibold">Linked Case / Referral</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Dispatch Confirmed</th>
                <th className="px-4 py-3 font-semibold">Assigned At</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {history.length === 0 ? (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-[#64748B]">No ambulance assignments recorded yet.</td></tr>
              ) : (
                history.map((h) => (
                  <tr key={h.id}>
                    <td className="px-4 py-3 font-semibold tabular-nums">{h.driver_code}</td>
                    <td className="px-4 py-3 text-[11px]">{h.emergency_case_id ?? h.referral_id ?? '—'}</td>
                    <td className="px-4 py-3"><StatusChip status={h.status} /></td>
                    <td className="px-4 py-3">{h.dispatch_confirmed ? 'Yes' : 'Not yet'}</td>
                    <td className="px-4 py-3 text-[11px] tabular-nums">{new Date(h.assigned_at_utc).toLocaleString()}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
