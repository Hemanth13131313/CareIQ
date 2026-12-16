import { useCallback, useEffect, useState } from 'react'
import { Download, RefreshCw, Search, ShieldAlert, UserCheck } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface DoctorReg {
  id: string
  reference_code: string
  full_name: string
  mobile_number: string
  email: string
  city: string
  state: string
  qualification: string
  specialization: string
  medical_registration_number: string
  registration_council: string
  hospital_or_clinic_name: string
  department: string
  years_experience: number
  professional_address: string
  availability_notes: string | null
  has_proof_document: boolean
  proof_filename: string | null
  status: string
  verification_notes: string | null
  rejection_reason: string | null
  directory_doctor_id: string | null
  version: number
  created_at_utc: string
}

export function DoctorRegistrationsPage() {
  const [items, setItems] = useState<DoctorReg[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState<DoctorReg | null>(null)
  const [notes, setNotes] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (statusFilter !== 'ALL') params.set('status', statusFilter)
      if (q.trim()) params.set('q', q.trim())
      const res = await apiRequest<{ items: DoctorReg[] }>(`/api/v1/registrations/doctors?${params}`)
      setItems(res.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load doctor registrations.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, q])

  useEffect(() => {
    void load()
  }, [load])

  const submitReview = async (decision: string) => {
    if (!selected) return
    setBusy(true)
    setErr(null)
    setMsg(null)
    try {
      const res = await apiRequest<{ registration: DoctorReg; directory_doctor_id: string | null }>(
        `/api/v1/registrations/doctors/${selected.id}/review`,
        {
          method: 'POST',
          body: JSON.stringify({
            decision,
            notes,
            rejection_reason: ['REJECTED', 'ADDITIONAL_INFO_REQUIRED'].includes(decision) ? notes : null,
            version: selected.version,
          }),
        },
      )
      setSelected(res.registration)
      setMsg(
        decision === 'APPROVED'
          ? `Doctor approved (academic administrative review) and added to directory.`
          : `Doctor registration updated to ${decision}.`,
      )
      setNotes('')
      await load()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Review failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <UserCheck className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Doctor Registrations &amp; Verification
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Administrative review of submitted doctor credentials. Does not create login accounts or query official medical council APIs.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[#F5F8FC]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Refresh
        </button>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900 flex items-center gap-2">
        <ShieldAlert className="h-4 w-4 text-[#D97706] shrink-0" aria-hidden="true" />
        Approval records an academic administrative review only — never represent credentials as verified against an external medical council registry.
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
            placeholder="Search name, reg number, specialization..."
            className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-xs focus:bg-white focus:border-[#1463DF]"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter doctor verification status"
          className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs"
        >
          <option value="ALL">All Statuses</option>
          <option value="PENDING_VERIFICATION">Pending Verification</option>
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
                <th className="px-4 py-3 font-semibold">Doctor / Ref</th>
                <th className="px-4 py-3 font-semibold">Credentials</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {loading ? (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">Loading...</td></tr>
              ) : items.length === 0 ? (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">No doctor registrations found.</td></tr>
              ) : (
                items.map((r) => (
                  <tr key={r.id} className={selected?.id === r.id ? 'bg-[#EAF3FF]/50' : 'hover:bg-[#F5F8FC]'}>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-[#14243A]">{r.full_name}</div>
                      <div className="text-[11px] text-[#64748B] tabular-nums">{r.reference_code}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-[#14243A]">{r.specialization}</div>
                      <div className="text-[11px] text-[#64748B]">{r.medical_registration_number} • {r.years_experience}y</div>
                    </td>
                    <td className="px-4 py-3"><StatusChip status={r.status} /></td>
                    <td className="px-4 py-3">
                      <button type="button" onClick={() => { setSelected(r); setNotes(''); setMsg(null); setErr(null) }} className="text-[#1463DF] font-semibold hover:underline">Review</button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="lg:col-span-5 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          {!selected ? (
            <div className="text-center py-10 text-xs text-[#64748B]">Select a doctor registration to review credentials.</div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                <div>
                  <div className="font-bold text-sm text-[#14243A]">{selected.full_name}</div>
                  <div className="text-[11px] text-[#64748B]">{selected.qualification} • {selected.specialization}</div>
                </div>
                <StatusChip status={selected.status} />
              </div>

              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                <div><dt className="text-[#64748B]">Reg. Number</dt><dd className="font-medium tabular-nums">{selected.medical_registration_number}</dd></div>
                <div><dt className="text-[#64748B]">Council</dt><dd className="font-medium">{selected.registration_council}</dd></div>
                <div><dt className="text-[#64748B]">Hospital / Clinic</dt><dd className="font-medium">{selected.hospital_or_clinic_name}</dd></div>
                <div><dt className="text-[#64748B]">Department</dt><dd className="font-medium">{selected.department}</dd></div>
                <div><dt className="text-[#64748B]">Phone</dt><dd className="font-medium tabular-nums">{selected.mobile_number}</dd></div>
                <div><dt className="text-[#64748B]">Email</dt><dd className="font-medium truncate">{selected.email}</dd></div>
                <div className="col-span-2"><dt className="text-[#64748B]">Address</dt><dd className="font-medium">{selected.professional_address} ({selected.city}, {selected.state})</dd></div>
              </dl>

              {selected.has_proof_document && (
                <a
                  href={`/api/v1/registrations/doctors/${selected.id}/proof/download`}
                  className="inline-flex items-center gap-2 rounded-lg border border-blue-200 bg-[#EAF3FF] px-3 py-2 text-xs font-semibold text-[#123B75] hover:bg-blue-100"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Download Private Proof ({selected.proof_filename})</span>
                </a>
              )}

              {selected.status !== 'APPROVED' && (
                <div className="space-y-3 border-t border-[#E2E8F0] pt-3">
                  <textarea
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Verification notes or rejection reason..."
                    className="w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-xs"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button type="button" disabled={busy} onClick={() => void submitReview('UNDER_REVIEW')} className="rounded-lg border border-blue-200 bg-[#EAF3FF] px-3 py-1.5 text-xs font-semibold text-[#123B75]">Under Review</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('APPROVED')} className="rounded-lg bg-[#16A34A] px-3 py-1.5 text-xs font-semibold text-white">Approve to Directory</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('ADDITIONAL_INFO_REQUIRED')} className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900">Need Info</button>
                    <button type="button" disabled={busy} onClick={() => void submitReview('REJECTED')} className="rounded-lg border border-red-200 bg-[#FEF2F2] px-3 py-1.5 text-xs font-semibold text-[#DC2626]">Reject</button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
