import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertOctagon,
  Ambulance,
  Building2,
  Clock,
  Plus,
  RefreshCw,
  Search,
  Siren,
} from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface EmergencySummary {
  new_requests: number
  awaiting_review: number
  ambulance_assigned: number
  awaiting_hospital_acceptance: number
  in_transfer: number
  resolved_or_closed: number
  unresolved_total: number
}

interface EmergencyCaseItem {
  id: string
  case_code: string
  source_type: string
  patient_id: string | null
  patient_name: string | null
  patient_mrn: string | null
  requester_name: string
  contact_number: string
  preferred_contact_method: string
  location_text: string
  reported_concern: string
  reported_urgency: string
  system_suggested_priority: string | null
  clinician_reviewed_priority: string | null
  responsible_clinician_name: string | null
  assigned_ambulance_id: string | null
  assigned_ambulance: {
    id: string
    driver_code: string
    driver_name: string
    ambulance_type: string
    availability_status: string
    primary_phone: string
  } | null
  destination_hospital_id: string | null
  destination_hospital_name: string | null
  referral_id: string | null
  referral_state: string | null
  status: string
  allowed_transitions: string[]
  last_note: string | null
  elapsed_minutes: number
  is_unresolved: boolean
  version: number
  created_at_utc: string
}

interface EmergencyHist {
  id: string
  from_status: string | null
  to_status: string
  responsible_clinician_name: string | null
  notes: string | null
  created_at_utc: string
}

interface EligibleHospital {
  hospital_id: string
  code: string
  name: string
  distance_km: number
  emergency_available: number
  icu_available: number
  general_available: number
  total_available: number
}

interface AmbOption {
  id: string
  driver_code: string
  driver_name: string
  ambulance_type: string
  availability_status: string
}

export function EmergencyCasesPage() {
  const [summary, setSummary] = useState<EmergencySummary>({
    new_requests: 0,
    awaiting_review: 0,
    ambulance_assigned: 0,
    awaiting_hospital_acceptance: 0,
    in_transfer: 0,
    resolved_or_closed: 0,
    unresolved_total: 0,
  })
  const [items, setItems] = useState<EmergencyCaseItem[]>([])
  const [selected, setSelected] = useState<EmergencyCaseItem | null>(null)
  const [history, setHistory] = useState<EmergencyHist[]>([])
  const [eligibleHospitals, setEligibleHospitals] = useState<EligibleHospital[]>([])
  const [noDestEscalation, setNoDestEscalation] = useState<string | null>(null)
  const [ambulances, setAmbulances] = useState<AmbOption[]>([])

  const [q, setQ] = useState('')
  const [unresolvedOnly, setUnresolvedOnly] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Transition controls
  const [toStatus, setToStatus] = useState('')
  const [reviewedPrio, setReviewedPrio] = useState('')
  const [clinicianName, setClinicianName] = useState('')
  const [destHospId, setDestHospId] = useState('')
  const [referralIdInput, setReferralIdInput] = useState('')
  const [notes, setNotes] = useState('')
  const [ambSelect, setAmbSelect] = useState('')
  const [dispatchConfirm, setDispatchConfirm] = useState(false)

  // Create form
  const [createForm, setCreateForm] = useState({
    requester_name: '',
    contact_number: '+91-00000-00488',
    location_text: '',
    reported_concern: '',
    reported_urgency: 'HIGH',
    responsible_clinician_name: '',
  })

  const load = useCallback(async () => {
    try {
      const p = new URLSearchParams()
      if (unresolvedOnly) p.set('unresolved_only', 'true')
      if (q.trim()) p.set('q', q.trim())
      const [emgRes, ambRes] = await Promise.all([
        apiRequest<{ summary: EmergencySummary; items: EmergencyCaseItem[] }>(`/api/v1/emergency?${p}`),
        apiRequest<{ items: AmbOption[] }>('/api/v1/ambulances'),
      ])
      setSummary(emgRes.summary)
      setItems(emgRes.items ?? [])
      setAmbulances(ambRes.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load emergency queue.')
    }
  }, [unresolvedOnly, q])

  useEffect(() => {
    void load()
  }, [load])

  const openCase = async (row: EmergencyCaseItem) => {
    setSelected(row)
    setToStatus(row.allowed_transitions[0] ?? '')
    setReviewedPrio(row.clinician_reviewed_priority ?? '')
    setClinicianName(row.responsible_clinician_name ?? '')
    setDestHospId(row.destination_hospital_id ?? '')
    setReferralIdInput(row.referral_id ?? '')
    setNotes('')
    setErr(null)
    setMsg(null)
    try {
      const [det, elig] = await Promise.all([
        apiRequest<{ case: EmergencyCaseItem; history: EmergencyHist[] }>(`/api/v1/emergency/${row.id}`),
        apiRequest<{
          eligible_hospitals: EligibleHospital[]
          no_eligible_destination: boolean
          escalation_notice: string | null
        }>(`/api/v1/emergency/${row.id}/eligible-hospitals`),
      ])
      setSelected(det.case)
      setHistory(det.history ?? [])
      setEligibleHospitals(elig.eligible_hospitals ?? [])
      setNoDestEscalation(elig.escalation_notice)
    } catch {
      setHistory([])
    }
  }

  const createCase = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      const res = await apiRequest<{ case: EmergencyCaseItem }>('/api/v1/emergency', {
        method: 'POST',
        body: JSON.stringify(createForm),
      })
      setShowCreate(false)
      setCreateForm({
        requester_name: '',
        contact_number: '+91-00000-00488',
        location_text: '',
        reported_concern: '',
        reported_urgency: 'HIGH',
        responsible_clinician_name: '',
      })
      setMsg(`Emergency case ${res.case.case_code} created.`)
      await load()
      await openCase(res.case)
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Unable to create emergency case.')
    } finally {
      setBusy(false)
    }
  }

  const assignAmbulance = async () => {
    if (!selected || !ambSelect) return
    setBusy(true)
    setErr(null)
    try {
      await apiRequest(`/api/v1/ambulances/${ambSelect}/assign`, {
        method: 'POST',
        body: JSON.stringify({
          emergency_case_id: selected.id,
          referral_id: selected.referral_id,
          dispatch_confirmed: dispatchConfirm,
          notes: `Assigned via Emergency Queue (${selected.case_code})`,
          on_behalf_of_clinician: clinicianName.trim() || null,
        }),
      })
      setMsg('Ambulance assigned transactionally.')
      setAmbSelect('')
      setDispatchConfirm(false)
      await load()
      await openCase(selected)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Ambulance assignment failed.')
    } finally {
      setBusy(false)
    }
  }

  const runTransition = async (e: FormEvent) => {
    e.preventDefault()
    if (!selected || !toStatus) return
    setBusy(true)
    setErr(null)
    try {
      const res = await apiRequest<{ case: EmergencyCaseItem }>(`/api/v1/emergency/${selected.id}/transition`, {
        method: 'POST',
        body: JSON.stringify({
          to_status: toStatus,
          notes,
          clinician_reviewed_priority: reviewedPrio || null,
          responsible_clinician_name: clinicianName.trim() || null,
          destination_hospital_id: destHospId || null,
          referral_id: referralIdInput.trim() || null,
          version: selected.version,
        }),
      })
      setMsg(`Case ${res.case.case_code} moved to ${res.case.status}.`)
      await load()
      await openCase(res.case)
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Status transition blocked.')
    } finally {
      setBusy(false)
    }
  }

  const availAmbulances = ambulances.filter((a) => a.availability_status === 'AVAILABLE' || a.availability_status === 'UNKNOWN')

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#DC2626] flex items-center gap-2">
            <Siren className="h-5 w-5" aria-hidden="true" />
            Emergency Cases Queue
          </h1>
          <p className="text-xs text-[#64748B] mt-0.5">
            Controlled emergency triage and transfer tracking. Publicly reported urgency is distinct from clinician-reviewed priority.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button type="button" onClick={() => setShowCreate((s) => !s)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#DC2626] px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700">
            <Plus className="h-3.5 w-3.5" /> Create Emergency Case
          </button>
        </div>
      </div>

      {/* 6 live KPI counters */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          ['New Requests', summary.new_requests, true],
          ['Awaiting Review', summary.awaiting_review, false],
          ['Ambulance Assigned', summary.ambulance_assigned, false],
          ['Awaiting Hospital', summary.awaiting_hospital_acceptance, false],
          ['In Transfer', summary.in_transfer, false],
          ['Resolved / Closed', summary.resolved_or_closed, false],
        ].map(([label, val, alert]) => (
          <div
            key={String(label)}
            className={`rounded-xl border p-3.5 ${alert && Number(val) > 0 ? 'border-red-200 bg-[#FEF2F2]' : 'border-[#E2E8F0] bg-white'}`}
          >
            <div className="text-[11px] font-medium text-[#64748B]">{label}</div>
            <div className={`text-2xl font-bold tabular-nums mt-0.5 ${alert && Number(val) > 0 ? 'text-[#DC2626]' : 'text-[#14243A]'}`}>{val}</div>
          </div>
        ))}
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      {showCreate && (
        <form onSubmit={createCase} className="rounded-xl border border-red-200 bg-white p-5 grid sm:grid-cols-2 gap-3 text-xs">
          <div className="sm:col-span-2 font-bold text-sm text-[#DC2626]">
            New Emergency Intake (patient registration not required first)
          </div>
          <input required placeholder="Requester name *" value={createForm.requester_name} onChange={(e) => setCreateForm({ ...createForm, requester_name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Contact number *" value={createForm.contact_number} onChange={(e) => setCreateForm({ ...createForm, contact_number: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Location / ward *" value={createForm.location_text} onChange={(e) => setCreateForm({ ...createForm, location_text: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <select value={createForm.reported_urgency} onChange={(e) => setCreateForm({ ...createForm, reported_urgency: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2">
            <option value="CRITICAL">Reported Urgency: Critical</option>
            <option value="HIGH">Reported Urgency: High</option>
            <option value="MODERATE">Reported Urgency: Moderate</option>
            <option value="LOW">Reported Urgency: Low</option>
          </select>
          <input placeholder="Responsible clinician (if identified)" value={createForm.responsible_clinician_name} onChange={(e) => setCreateForm({ ...createForm, responsible_clinician_name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2 sm:col-span-2" />
          <textarea required rows={2} placeholder="Reported concern *" value={createForm.reported_concern} onChange={(e) => setCreateForm({ ...createForm, reported_concern: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2 sm:col-span-2" />
          <div className="sm:col-span-2 flex justify-end gap-2">
            <button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-semibold">Cancel</button>
            <button type="submit" disabled={busy} className="rounded-lg bg-[#DC2626] px-4 py-1.5 font-semibold text-white">Open Emergency Case</button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap gap-3 items-center rounded-xl border border-[#E2E8F0] bg-white p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search case code, requester, location, concern..." className="w-full rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] pl-9 pr-3 py-1.5 text-xs" />
        </div>
        <label className="inline-flex items-center gap-1.5 text-xs font-medium text-[#334155]">
          <input type="checkbox" checked={unresolvedOnly} onChange={(e) => setUnresolvedOnly(e.target.checked)} />
          Unresolved only
        </label>
      </div>

      <div className="grid lg:grid-cols-12 gap-5 items-start">
        {/* Queue */}
        <div className="lg:col-span-6 space-y-3">
          {items.length === 0 ? (
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-8 text-center text-xs text-[#64748B]">
              No emergency cases in this filter.
            </div>
          ) : (
            items.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => void openCase(c)}
                className={`w-full text-left rounded-xl border p-4 space-y-2 transition-colors ${
                  selected?.id === c.id
                    ? 'border-[#DC2626] bg-[#FEF2F2]/60'
                    : c.is_unresolved
                      ? 'border-red-100 bg-white hover:border-red-300'
                      : 'border-[#E2E8F0] bg-white opacity-80'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-bold text-sm text-[#14243A] tabular-nums">
                    <Siren className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                    {c.case_code}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B] tabular-nums">
                      <Clock className="h-3 w-3" /> {c.elapsed_minutes}m
                    </span>
                    <StatusChip status={c.status} />
                  </div>
                </div>
                <div className="text-xs font-medium text-[#14243A]">{c.reported_concern}</div>
                <div className="text-[11px] text-[#64748B]">
                  {c.requester_name} • {c.location_text}
                </div>
                <div className="flex flex-wrap gap-1.5 text-[10px]">
                  <span className="rounded border border-red-200 bg-[#FEF2F2] px-1.5 py-0.5 font-semibold text-[#DC2626]">
                    Reported: {c.reported_urgency}
                  </span>
                  {c.system_suggested_priority && (
                    <span className="rounded border border-blue-200 bg-[#EAF3FF] px-1.5 py-0.5 font-semibold text-[#123B75]">
                      Suggested: {c.system_suggested_priority}
                    </span>
                  )}
                  <span className={`rounded border px-1.5 py-0.5 font-semibold ${c.clinician_reviewed_priority ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
                    Clinician Reviewed: {c.clinician_reviewed_priority ?? 'Pending'}
                  </span>
                </div>
              </button>
            ))
          )}
        </div>

        {/* Detail & Controlled Workflow */}
        <div className="lg:col-span-6 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          {!selected ? (
            <div className="text-center py-12 text-xs text-[#64748B]">
              Select an emergency case to assign an ambulance, check live hospital bed capacity, or record a controlled status transition.
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                <div>
                  <div className="font-bold text-base text-[#14243A] flex items-center gap-2">
                    <Siren className="h-4.5 w-4.5 text-[#DC2626]" />
                    {selected.case_code}
                  </div>
                  <div className="text-[11px] text-[#64748B]">
                    {selected.source_type.replace(/_/g, ' ')} • Opened {new Date(selected.created_at_utc).toLocaleString()}
                  </div>
                </div>
                <StatusChip status={selected.status} />
              </div>

              <div className="grid sm:grid-cols-2 gap-2 text-xs bg-[#F5F8FC] rounded-lg p-3">
                <div><span className="text-[#64748B]">Requester:</span> <strong>{selected.requester_name}</strong></div>
                <div><span className="text-[#64748B]">Phone:</span> <strong className="tabular-nums">{selected.contact_number}</strong></div>
                <div className="sm:col-span-2"><span className="text-[#64748B]">Location:</span> {selected.location_text}</div>
                {selected.patient_id && (
                  <div className="sm:col-span-2">
                    <span className="text-[#64748B]">Linked Patient:</span>{' '}
                    <Link to={`/admin/patients/${selected.patient_id}`} className="font-semibold text-[#1463DF] hover:underline">
                      {selected.patient_name} ({selected.patient_mrn})
                    </Link>
                  </div>
                )}
              </div>

              {/* Ambulance Assignment */}
              <div className="rounded-lg border border-[#E2E8F0] p-3 space-y-2 text-xs">
                <div className="font-bold text-[#14243A] flex items-center gap-1.5">
                  <Ambulance className="h-4 w-4 text-[#1463DF]" /> Ambulance Assignment
                </div>
                {selected.assigned_ambulance ? (
                  <div className="text-[#334155]">
                    Assigned: <strong>{selected.assigned_ambulance.driver_code}</strong> ({selected.assigned_ambulance.driver_name}, {selected.assigned_ambulance.ambulance_type}) — {selected.assigned_ambulance.availability_status}
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center gap-2">
                    <select value={ambSelect} onChange={(e) => setAmbSelect(e.target.value)} className="rounded border border-[#E2E8F0] px-2 py-1.5 flex-1 min-w-[160px]">
                      <option value="">Select eligible ambulance...</option>
                      {availAmbulances.map((a) => (
                        <option key={a.id} value={a.id}>{a.driver_code} · {a.ambulance_type} ({a.availability_status})</option>
                      ))}
                    </select>
                    <label className="inline-flex items-center gap-1 text-[11px]">
                      <input type="checkbox" checked={dispatchConfirm} onChange={(e) => setDispatchConfirm(e.target.checked)} />
                      Dispatch confirmed
                    </label>
                    <button type="button" disabled={!ambSelect || busy} onClick={() => void assignAmbulance()} className="rounded-lg bg-[#1463DF] px-3 py-1.5 text-white font-semibold disabled:opacity-50">
                      Assign
                    </button>
                  </div>
                )}
              </div>

              {/* Live Eligible Hospitals */}
              <div className="rounded-lg border border-[#E2E8F0] p-3 space-y-2 text-xs">
                <div className="font-bold text-[#14243A] flex items-center gap-1.5">
                  <Building2 className="h-4 w-4 text-[#1463DF]" /> Live Eligible Destinations (PS-002 DB)
                </div>
                {noDestEscalation ? (
                  <div className="flex items-start gap-1.5 text-[#DC2626] font-semibold">
                    <AlertOctagon className="h-4 w-4 shrink-0" />
                    <span>{noDestEscalation}</span>
                  </div>
                ) : (
                  <div className="grid sm:grid-cols-2 gap-2">
                    {eligibleHospitals.map((h) => (
                      <button
                        key={h.hospital_id}
                        type="button"
                        onClick={() => setDestHospId(h.hospital_id)}
                        className={`text-left rounded-lg border p-2 ${destHospId === h.hospital_id ? 'border-[#1463DF] bg-[#EAF3FF]' : 'border-[#E2E8F0] bg-[#F5F8FC]'}`}
                      >
                        <div className="font-semibold">{h.name}</div>
                        <div className="text-[10px] text-[#64748B] tabular-nums">
                          {h.distance_km} km • EMG: {h.emergency_available} • ICU: {h.icu_available} • GEN: {h.general_available}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {/* Controlled Transition Form */}
              <form onSubmit={runTransition} className="space-y-2.5 border-t border-[#E2E8F0] pt-3 text-xs">
                <div className="font-bold text-[#123B75]">Controlled Workflow Transition</div>
                <div className="grid sm:grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="emg-next" className="block text-[10px] font-semibold text-[#64748B] mb-1">Next Status</label>
                    <select id="emg-next" value={toStatus} onChange={(e) => setToStatus(e.target.value)} className="w-full rounded border border-[#E2E8F0] px-2 py-1.5">
                      {selected.allowed_transitions.map((st) => (
                        <option key={st} value={st}>{st.replace(/_/g, ' ')}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="emg-cprio" className="block text-[10px] font-semibold text-[#64748B] mb-1">Clinician-reviewed priority</label>
                    <select id="emg-cprio" value={reviewedPrio} onChange={(e) => setReviewedPrio(e.target.value)} className="w-full rounded border border-[#E2E8F0] px-2 py-1.5">
                      <option value="">Not yet reviewed</option>
                      <option value="CRITICAL">CRITICAL</option>
                      <option value="HIGH">HIGH</option>
                      <option value="MODERATE">MODERATE</option>
                      <option value="ROUTINE">ROUTINE</option>
                    </select>
                  </div>
                  <input placeholder="Responsible clinician (required on acceptance)" value={clinicianName} onChange={(e) => setClinicianName(e.target.value)} className="rounded border border-[#E2E8F0] px-2.5 py-1.5" />
                  <input placeholder="Linked PS-001 Referral ID (optional)" value={referralIdInput} onChange={(e) => setReferralIdInput(e.target.value)} className="rounded border border-[#E2E8F0] px-2.5 py-1.5" />
                </div>
                <textarea rows={2} placeholder="Transition notes / documented reason..." value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded border border-[#E2E8F0] px-2.5 py-1.5" />
                <div className="flex justify-end">
                  <button type="submit" disabled={busy || !toStatus} className="rounded-lg bg-[#1463DF] px-4 py-1.5 font-semibold text-white hover:bg-[#104EB5] disabled:opacity-50">
                    Record Transition
                  </button>
                </div>
              </form>

              {/* Status Timeline */}
              <div className="border-t border-[#E2E8F0] pt-3 space-y-1.5">
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">Case History</div>
                <div className="space-y-1.5 max-h-44 overflow-y-auto">
                  {history.map((h) => (
                    <div key={h.id} className="rounded-lg bg-[#F5F8FC] px-3 py-2 text-[11px]">
                      <div className="font-semibold text-[#14243A]">{h.from_status ?? 'OPENED'} → {h.to_status}</div>
                      {h.responsible_clinician_name && <div className="text-[#123B75]">Clinician recorded: {h.responsible_clinician_name}</div>}
                      {h.notes && <div className="text-[#64748B]">{h.notes}</div>}
                      <div className="text-[10px] text-[#94A3B8] tabular-nums">{new Date(h.created_at_utc).toLocaleString()}</div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
