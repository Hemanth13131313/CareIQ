import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Plus, RefreshCw, Search, Stethoscope } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface Doctor {
  id: string
  full_name: string
  mobile_number: string
  email: string
  qualification: string
  specialization: string
  medical_registration_number: string
  registration_council: string
  hospital_or_clinic_name: string
  department: string
  years_experience: number
  city: string
  state: string
  availability_status: string
  last_availability_update_utc: string
  is_active: boolean
  verification_status: string
}

export function DoctorsDirectoryPage() {
  const [items, setItems] = useState<Doctor[]>([])
  const [q, setQ] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const [showAdd, setShowAdd] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const [form, setForm] = useState({
    full_name: '',
    mobile_number: '+91-00000-00399',
    email: '',
    qualification: 'MBBS, MD',
    specialization: 'General Medicine',
    medical_registration_number: '',
    registration_council: 'Academic Demo Council',
    hospital_or_clinic_name: 'Regional Cardiac & Specialist Hospital B (Demo)',
    department: 'GENERAL',
    years_experience: 5,
    professional_address: 'Demo Medical Avenue',
    city: 'Nalgonda',
    state: 'Telangana',
    availability_status: 'AVAILABLE',
  })

  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams()
      if (q.trim()) p.set('q', q.trim())
      if (includeInactive) p.set('include_inactive', 'true')
      const res = await apiRequest<{ items: Doctor[] }>(`/api/v1/doctors?${p}`)
      setItems(res.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load doctor directory.')
    }
  }, [q, includeInactive])

  useEffect(() => {
    void load()
  }, [load])

  const createDoctor = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    setMsg(null)
    try {
      await apiRequest('/api/v1/doctors', { method: 'POST', body: JSON.stringify(form) })
      setMsg('Doctor added to academic directory.')
      setShowAdd(false)
      await load()
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Unable to add doctor.')
    }
  }

  const changeAvailability = async (id: string, status: string) => {
    try {
      await apiRequest(`/api/v1/doctors/${id}/availability`, {
        method: 'PATCH',
        body: JSON.stringify({ availability_status: status }),
      })
      setMsg('Availability updated.')
      await load()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to update availability.')
    }
  }

  const toggleActive = async (id: string) => {
    try {
      await apiRequest(`/api/v1/doctors/${id}/toggle-active`, { method: 'PATCH' })
      await load()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to update active status.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <Stethoscope className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Doctors Directory
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Administratively reviewed academic doctor directory (no doctor login accounts created).
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button type="button" onClick={() => setShowAdd((s) => !s)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#104EB5]">
            <Plus className="h-3.5 w-3.5" /> Add Doctor
          </button>
        </div>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      {showAdd && (
        <form onSubmit={createDoctor} className="rounded-xl border border-blue-200 bg-white p-5 grid sm:grid-cols-3 gap-3 text-xs">
          <input required placeholder="Full name *" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Reg number *" value={form.medical_registration_number} onChange={(e) => setForm({ ...form, medical_registration_number: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Email *" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Mobile *" value={form.mobile_number} onChange={(e) => setForm({ ...form, mobile_number: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Specialization *" value={form.specialization} onChange={(e) => setForm({ ...form, specialization: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Hospital *" value={form.hospital_or_clinic_name} onChange={(e) => setForm({ ...form, hospital_or_clinic_name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <div className="sm:col-span-3 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-semibold">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#1463DF] px-4 py-1.5 font-semibold text-white">Save Doctor</button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search doctor name, specialization, reg number..."
            className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-xs focus:bg-white focus:border-[#1463DF]"
          />
        </div>
        <label className="inline-flex items-center gap-1.5 text-xs text-[#334155]">
          <input type="checkbox" checked={includeInactive} onChange={(e) => setIncludeInactive(e.target.checked)} />
          Show inactive
        </label>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
            <tr>
              <th className="px-4 py-3 font-semibold">Doctor</th>
              <th className="px-4 py-3 font-semibold">Specialization &amp; Reg</th>
              <th className="px-4 py-3 font-semibold">Facility</th>
              <th className="px-4 py-3 font-semibold">Availability</th>
              <th className="px-4 py-3 font-semibold">Status</th>
              <th className="px-4 py-3 font-semibold">Manage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {items.map((d) => (
              <tr key={d.id} className={!d.is_active ? 'opacity-60 bg-slate-50' : 'hover:bg-[#F5F8FC]'}>
                <td className="px-4 py-3">
                  <div className="font-semibold text-[#14243A]">{d.full_name}</div>
                  <div className="text-[11px] text-[#64748B]">{d.qualification}</div>
                </td>
                <td className="px-4 py-3">
                  <div className="font-medium">{d.specialization}</div>
                  <div className="text-[11px] text-[#64748B] tabular-nums">{d.medical_registration_number}</div>
                </td>
                <td className="px-4 py-3">
                  <div>{d.hospital_or_clinic_name}</div>
                  <div className="text-[11px] text-[#64748B]">{d.city}, {d.state}</div>
                </td>
                <td className="px-4 py-3">
                  <select
                    value={d.availability_status}
                    aria-label={`Availability for ${d.full_name}`}
                    onChange={(e) => void changeAvailability(d.id, e.target.value)}
                    className="rounded border border-[#E2E8F0] bg-white px-2 py-1 text-[11px]"
                  >
                    <option value="AVAILABLE">Available</option>
                    <option value="ON_CALL">On Call</option>
                    <option value="BUSY">Busy</option>
                    <option value="ON_LEAVE">On Leave</option>
                    <option value="UNKNOWN">Unknown</option>
                  </select>
                </td>
                <td className="px-4 py-3">
                  <StatusChip status={d.verification_status} />
                </td>
                <td className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => void toggleActive(d.id)}
                    className="text-xs font-semibold text-[#1463DF] hover:underline"
                  >
                    {d.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
