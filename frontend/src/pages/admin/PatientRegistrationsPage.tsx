import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, RefreshCw, Search, UserPlus, Users } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface PatientReg {
  id: string
  reference_code: string
  full_name: string
  dob_iso: string | null
  age: number
  gender: string
  mobile_number: string
  shared_phone_count: number
  email: string | null
  address: string
  city_or_village: string
  district: string
  state: string
  pin_code: string
  preferred_hospital_id: string | null
  preferred_hospital_name: string | null
  emergency_contact_name: string | null
  emergency_contact_number: string | null
  registration_purpose: string
  brief_health_concern: string | null
  status: string
  review_notes: string | null
  rejection_reason: string | null
  converted_patient_id: string | null
  version: number
  created_at_utc: string
}

interface HistEntry {
  id: string
  from_status: string | null
  to_status: string
  notes: string
  actor_admin_id: string
  created_at_utc: string
}

export function PatientRegistrationsPage() {
  const navigate = useNavigate()
  const [items, setItems] = useState<PatientReg[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState<PatientReg | null>(null)
  const [history, setHistory] = useState<HistEntry[]>([])
  const [notes, setNotes] = useState('')
  const [clinicianName, setClinicianName] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (statusFilter !== 'ALL') params.set('status', statusFilter)
      if (q.trim()) params.set('q', q.trim())
      const res = await apiRequest<{ items: PatientReg[] }>(`/api/v1/registrations/patients?${params}`)
      setItems(res.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load patient registrations.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, q])

  useEffect(() => {
    void load()
  }, [load])

  const openDetail = async (row: PatientReg) => {
    setSelected(row)
    setNotes('')
    setErr(null)
    setMsg(null)
    try {
      const res = await apiRequest<{ registration: PatientReg; history: HistEntry[] }>(
        `/api/v1/registrations/patients/${row.id}`,
      )
      setSelected(res.registration)
      setHistory(res.history ?? [])
    } catch {
      setHistory([])
    }
  }

  const submitReview = async (decision: string) => {
    if (!selected) return
    setBusy(true)
    setErr(null)
    setMsg(null)
    try {
      const res = await apiRequest<{ registration: PatientReg }>(
        `/api/v1/registrations/patients/${selected.id}/review`,
        {
          method: 'POST',
          body: JSON.stringify({
            decision,
            notes,
            rejection_reason: ['REJECTED', 'ADDITIONAL_INFO_REQUIRED'].includes(decision) ? notes : null,
            version: selected.version,
            on_behalf_of_clinician: clinicianName.trim() || null,
          }),
        },
      )
      setSelected(res.registration)
      setMsg(`Registration ${res.registration.reference_code} updated to ${decision}.`)
      setNotes('')
      await load()
      await openDetail(res.registration)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Review action failed.')
    } finally {
      setBusy(false)
    }
  }

  const convertToPatient = async () => {
    if (!selected) return
    setBusy(true)
    setErr(null)
    setMsg(null)
    try {
      const res = await apiRequest<{ patient_id: string; mrn: string; already_converted: boolean }>(
        `/api/v1/registrations/patients/${selected.id}/convert-to-patient`,
        { method: 'POST', body: JSON.stringify({}) },
      )
      setMsg(
        res.already_converted
          ? `Already linked to active patient record (${res.mrn}).`
          : `Converted to active patient record (${res.mrn}).`,
      )
      await load()
      navigate(`/admin/patients/${res.patient_id}`)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Could not convert registration.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <UserPlus className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Patient Registrations
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Review public patient submissions and convert approved records into active patient charts without duplicating data.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#14243A] hover:bg-[#F5F8FC]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh
        </button>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      <div className="flex flex-wrap gap-3 items-center rounded-xl border border-[#E2E8F0] bg-white p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search name, reference code, mobile, city..."
            className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-xs focus:bg-white focus:border-[#1463DF]"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter registration status"
          className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs text-[#14243A]"
        >
          <option value="ALL">All Statuses</option>
          <option value="PENDING_REVIEW">Pending Review</option>
          <option value="UNDER_REVIEW">Under Review</option>
          <option value="ADDITIONAL_INFO_REQUIRED">Additional Info Required</option>
          <option value="APPROVED">Approved</option>
          <option value="REJECTED">Rejected</option>
        </select>
      </div>

      <div className="grid lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-7 rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
              <tr>
                <th className="px-4 py-3 font-semibold">Ref / Applicant</th>
                <th className="px-4 py-3 font-semibold">Contact &amp; City</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {loading ? (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">Loading registrations...</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">No patient registrations match your filter.</td></tr>
              ) : (
                items.map((r) => (
                  <tr key={r.id} className={selected?.id === r.id ? 'bg-[#EAF3FF]/50' : 'hover:bg-[#F5F8FC]'}>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-[#14243A]">{r.full_name}</div>
                      <div className="text-[11px] text-[#64748B] tabular-nums">{r.reference_code} • {r.age}y / {r.gender}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="tabular-nums text-[#14243A]">{r.mobile_number}</div>
                      <div className="text-[11px] text-[#64748B] flex items-center gap-1.5">
                        <span>{r.city_or_village}</span>
                        {r.shared_phone_count > 1 && (
                          <span className="inline-flex items-center gap-0.5 rounded bg-[#EAF3FF] px-1.5 py-0.5 text-[10px] font-medium text-[#123B75]">
                            <Users className="h-2.5 w-2.5" /> Family ({r.shared_phone_count})
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3"><StatusChip status={r.status} /></td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => void openDetail(r)}
                        className="text-[#1463DF] font-semibold hover:underline"
                      >
                        Review
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="lg:col-span-5 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          {!selected ? (
            <div className="text-center py-10 text-xs text-[#64748B]">
              Select a patient registration to inspect details, record review decisions, or convert to an active patient chart.
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                <div>
                  <div className="font-bold text-sm text-[#14243A]">{selected.full_name}</div>
                  <div className="text-[11px] text-[#64748B] tabular-nums">{selected.reference_code}</div>
                </div>
                <StatusChip status={selected.status} />
              </div>

              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                <div><dt className="text-[#64748B]">Age / Gender</dt><dd className="font-medium">{selected.age} yrs / {selected.gender}</dd></div>
                <div><dt className="text-[#64748B]">Mobile</dt><dd className="font-medium tabular-nums">{selected.mobile_number}</dd></div>
                <div><dt className="text-[#64748B]">Purpose</dt><dd className="font-medium">{selected.registration_purpose}</dd></div>
                <div><dt className="text-[#64748B]">Preferred Hospital</dt><dd className="font-medium">{selected.preferred_hospital_name ?? 'Any'}</dd></div>
                <div className="col-span-2"><dt className="text-[#64748B]">Address</dt><dd className="font-medium">{selected.address}, {selected.city_or_village}, {selected.district}, {selected.state} — {selected.pin_code}</dd></div>
                {selected.brief_health_concern && (
                  <div className="col-span-2"><dt className="text-[#64748B]">Reported Concern</dt><dd className="font-medium">{selected.brief_health_concern}</dd></div>
                )}
              </dl>

              {selected.status === 'APPROVED' && (
                <div className="rounded-lg border border-blue-200 bg-[#EAF3FF] p-3 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-medium text-[#123B75]">
                    {selected.converted_patient_id
                      ? 'Already converted to an active patient record.'
                      : 'Approved — ready to create linked active patient record.'}
                  </span>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      selected.converted_patient_id
                        ? navigate(`/admin/patients/${selected.converted_patient_id}`)
                        : void convertToPatient()
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#104EB5]"
                  >
                    <span>{selected.converted_patient_id ? 'Open Patient Chart' : 'Convert to Patient'}</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {selected.status !== 'APPROVED' && (
                <div className="space-y-3 border-t border-[#E2E8F0] pt-3">
                  <div>
                    <label htmlFor="preg-clin" className="block text-[11px] font-semibold text-[#334155] mb-1">
                      On behalf of clinician (optional audit note)
                    </label>
                    <input id="preg-clin" value={clinicianName} onChange={(e) => setClinicianName(e.target.value)} placeholder="e.g., Dr. Kavya Rao" className="w-full rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs" />
                  </div>
                  <div>
                    <label htmlFor="preg-note" className="block text-[11px] font-semibold text-[#334155] mb-1">
                      Review notes / rejection reason
                    </label>
                    <textarea id="preg-note" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded-lg border border-[#E2E8F0] px-3 py-1.5 text-xs" />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={busy} onClick={() => void submitReview('UNDER_REVIEW')} className="rounded-lg border border-blue-200 bg-[#EAF3FF] px-3 py-1.5 text-xs font-semibold text-[#123B75]">Under Review</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('APPROVED')} className="rounded-lg bg-[#16A34A] px-3 py-1.5 text-xs font-semibold text-white">Approve</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('ADDITIONAL_INFO_REQUIRED')} className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900">Need Info</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('REJECTED')} className="rounded-lg border border-red-200 bg-[#FEF2F2] px-3 py-1.5 text-xs font-semibold text-[#DC2626]">Reject</button>
                  </div>
                </div>
              )}

              <div className="border-t border-[#E2E8F0] pt-3 space-y-2">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">Verification History</div>
                {history.length === 0 ? (
                  <div className="text-[11px] text-[#64748B]">No review transitions recorded yet.</div>
                ) : (
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {history.map((h) => (
                      <div key={h.id} className="rounded-lg bg-[#F5F8FC] px-3 py-2 text-[11px]">
                        <div className="font-semibold text-[#14243A]">{h.from_status ?? 'NEW'} → {h.to_status}</div>
                        <div className="text-[#64748B]">{h.notes}</div>
                        <div className="text-[10px] text-[#94A3B8]">{new Date(h.created_at_utc).toLocaleString()}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
