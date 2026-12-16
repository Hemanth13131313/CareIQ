import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertOctagon, ArrowLeft, CheckCircle2, Download, Printer } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { StatusChip } from '../components/StatusChip'

type Tab = 'overview' | 'investigations' | 'medications' | 'followup' | 'final'

export function DischargeDetailPage() {
  const { encounterId } = useParams()
  const [plan, setPlan] = useState<any>(null)
  const [tab, setTab] = useState<Tab>('overview')
  const [clinicians, setClinicians] = useState<any[]>([])
  const [slots, setSlots] = useState<string[]>([])
  const [slotMsg, setSlotMsg] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [invReasons, setInvReasons] = useState<Record<string, string>>({})
  const [confirmOpen, setConfirmOpen] = useState(false)

  // Add med form
  const [medName, setMedName] = useState('')
  const [medDose, setMedDose] = useState('500 mg')
  const [medFreq, setMedFreq] = useState('Once daily')
  const [medTiming, setMedTiming] = useState('After food')
  const [medDur, setMedDur] = useState('5 days')
  const [medAction, setMedAction] = useState('CONTINUE')
  const [medInst, setMedInst] = useState('')

  // Follow-up form
  const [fupReq, setFupReq] = useState(true)
  const [noFupReason, setNoFupReason] = useState('')
  const [fupDept, setFupDept] = useState('GENERAL')
  const [fupDoc, setFupDoc] = useState('')
  const [fupDate, setFupDate] = useState('2026-12-22')
  const [fupTime, setFupTime] = useState('10:00')
  const [fupReason, setFupReason] = useState('Post-discharge clinical review')

  const [chk, setChk] = useState({
    identity_verified: false,
    warning_signs_explained: false,
    discharge_documents_ready: false,
  })

  const load = useCallback(async () => {
    if (!encounterId) return
    setError('')
    try {
      const p = await apiRequest(`/api/v1/discharge/${encounterId}`)
      setPlan(p)
      setFupReq(p.followup_required)
      setNoFupReason(p.no_followup_reason ?? '')
      setChk({
        identity_verified: !!p.checklist?.identity_verified,
        warning_signs_explained: !!p.checklist?.warning_signs_explained,
        discharge_documents_ready: !!p.checklist?.discharge_documents_ready,
      })
      const c = await apiRequest(`/api/v1/clinicians?hospital_id=${p.hospital_id}`)
      setClinicians(c.items)
      if (!fupDoc && c.items.length > 0) setFupDoc(c.items[0].id)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load discharge plan.')
    }
  }, [encounterId])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (fupDoc && fupDate) {
      apiRequest(`/api/v1/discharge/slots?clinician_id=${fupDoc}&date_iso=${fupDate}`)
        .then((res) => {
          setSlots(res.available_slots)
          setSlotMsg(res.message)
          if (res.available_slots.length > 0 && !res.available_slots.includes(fupTime)) {
            setFupTime(res.available_slots[0])
          }
        })
        .catch(() => {})
    }
  }, [fupDoc, fupDate])

  const call = async (path: string, method: string, body: any, okMsg: string) => {
    setError('')
    setNotice('')
    try {
      const res = await apiRequest(path, { method, body: body ? JSON.stringify(body) : undefined })
      setPlan(res)
      setNotice(okMsg)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Action failed.')
    }
  }

  const handleAddMed = async (e: FormEvent) => {
    e.preventDefault()
    if (!plan) return
    await call(
      `/api/v1/discharge/${plan.id}/medications`,
      'POST',
      { medicine_name: medName, dose: medDose, frequency: medFreq, timing: medTiming, duration: medDur, action: medAction, patient_instructions: medInst },
      'Medication added. Please re-confirm the medication plan.',
    )
    setMedName('')
    setMedInst('')
  }

  if (!plan) {
    return error ? <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div> : <div className="text-sm text-slate-500">Loading discharge plan...</div>
  }

  const isFinal = plan.status === 'FINALIZED'
  const readyToFinalize =
    plan.progress.completed_areas === 3 &&
    plan.progress.checklist_complete &&
    !plan.before_you_act.blocked

  const steps: { id: Tab; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'investigations', label: '1. Investigations' },
    { id: 'medications', label: '2. Medicines' },
    { id: 'followup', label: '3. Follow-up' },
    { id: 'final', label: '4. Final Review' },
  ]

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link to="/admin/discharge" className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Return to Discharge Worklist
        </Link>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-navy-900">{plan.patient_name} ({plan.patient_mrn})</h1>
            <p className="text-xs text-slate-600">{plan.ward_name} • Bed {plan.bed_code} • {plan.chief_complaint}</p>
          </div>
          <StatusChip status={plan.status} label={plan.progress.banner_text} />
        </div>
      </div>

      {/* Top banner */}
      <div className={`rounded-xl border px-4 py-3 text-sm font-medium ${isFinal ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : plan.progress.completed_areas === 3 ? 'border-teal-300 bg-teal-50 text-teal-900' : 'border-amber-300 bg-amber-50 text-amber-900'}`}>
        {plan.progress.banner_text}
      </div>

      {/* Before You Act cross-module warning */}
      {!isFinal && plan.before_you_act.blocked && (
        <div role="alert" className="rounded-xl border-2 border-rose-700 bg-rose-50 p-4 text-xs text-rose-900 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2">
            <AlertOctagon className="h-5 w-5 text-rose-700 shrink-0" />
            <div>
              <strong>CAREIQ CHECK — Discharge blocked by unresolved PS-003 discrepancy:</strong>{' '}
              {plan.before_you_act.blocking_discrepancies.map((d: any) => d.title).join('; ')}
            </div>
          </div>
          <Link to={`/admin/record-review/${plan.patient_id}`} className="rounded bg-rose-700 px-3 py-1.5 text-white font-semibold">Resolve in Record Review</Link>
        </div>
      )}

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {/* Screen 7: Confirmation & Printable Summary */}
      {isFinal ? (
        <section className="rounded-xl border border-emerald-200 bg-white p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-emerald-800 font-bold text-lg">
              <CheckCircle2 className="h-6 w-6" /> Discharge finalized successfully.
            </div>
            <div className="no-print flex gap-2">
              <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-medium hover:bg-slate-50">
                <Printer className="h-4 w-4" /> Print
              </button>
              <a href={`/api/v1/discharge/${plan.id}/pdf`} className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white hover:bg-teal-800">
                <Download className="h-4 w-4" /> Download PDF
              </a>
            </div>
          </div>
          <p className="text-xs text-slate-600 tabular-nums">
            Finalized at {new Date(plan.finalized_at_utc).toLocaleString()} • Bed moved to <strong>CLEANING</strong>. Any linked PS-001 referral received an automatic counter-referral summary.
          </p>
          {plan.summary_snapshot && (
            <div className="space-y-4 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
                <div><div className="text-slate-500">Patient</div><div className="font-semibold text-navy-900">{plan.summary_snapshot.patient_name} ({plan.summary_snapshot.mrn})</div></div>
                <div><div className="text-slate-500">Hospital / Ward</div><div className="font-semibold text-navy-900">{plan.summary_snapshot.hospital_name} — {plan.summary_snapshot.ward_name}</div></div>
                <div><div className="text-slate-500">Finalized By</div><div className="font-semibold text-navy-900">{plan.summary_snapshot.finalized_by_name}</div></div>
                <div><div className="text-slate-500">Follow-up</div><div className="font-semibold text-navy-900">{plan.summary_snapshot.followup ? `${plan.summary_snapshot.followup.slot_date_iso} ${plan.summary_snapshot.followup.slot_time_hhmm}` : `Not required: ${plan.summary_snapshot.no_followup_reason || '—'}`}</div></div>
              </div>
              <div>
                <h3 className="font-semibold text-navy-900 mb-1.5">Medications Snapshot</h3>
                <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                  {(plan.summary_snapshot.medications ?? []).map((m: any, i: number) => (
                    <li key={i} className="px-3 py-2 flex flex-wrap justify-between gap-2">
                      <span><strong>{m.medicine_name}</strong> {m.dose} • {m.frequency} • {m.timing} • {m.duration} ({m.action})</span>
                      <span className="text-slate-500">{m.patient_instructions}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      ) : (
        <>
          {/* Step Indicator (PDF p. 29) */}
          <nav aria-label="Discharge steps" className="no-print flex flex-wrap gap-2">
            {steps.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setTab(s.id)}
                className={`rounded-lg px-3 py-2 text-xs font-semibold border ${
                  tab === s.id
                    ? 'bg-navy-800 text-white border-navy-800'
                    : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
                }`}
              >
                {s.label}
              </button>
            ))}
          </nav>

          {tab === 'overview' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
                <h2 className="font-semibold text-navy-900">Pending Investigations</h2>
                <StatusChip status={plan.progress.investigations_done ? 'COMPLETED' : 'PENDING'} label={plan.progress.investigations_done ? 'Complete' : `${plan.progress.pending_required_investigations} pending`} />
                <p className="text-xs text-slate-600">Tests, reports, scans, or reviews awaiting completion.</p>
                <button type="button" onClick={() => setTab('investigations')} className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white">Review</button>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
                <h2 className="font-semibold text-navy-900">Medication Plan</h2>
                <StatusChip status={plan.progress.medications_done ? 'COMPLETED' : 'NEEDS_REVIEW'} label={plan.progress.medications_done ? 'Complete' : 'Needs confirmation'} />
                <p className="text-xs text-slate-600">Clinician-entered medicines, changes, duration, and instructions.</p>
                <button type="button" onClick={() => setTab('medications')} className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white">Review</button>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
                <h2 className="font-semibold text-navy-900">Follow-up Schedule</h2>
                <StatusChip status={plan.progress.followup_done ? 'COMPLETED' : 'PENDING'} label={plan.progress.followup_done ? 'Scheduled' : 'Not scheduled'} />
                <p className="text-xs text-slate-600">Required follow-up visit and appointment details (or reason).</p>
                <button type="button" onClick={() => setTab('followup')} className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-semibold text-white">Schedule</button>
              </div>
            </div>
          )}

          {tab === 'investigations' && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
              <h2 className="text-sm font-semibold text-navy-900">Investigations Review</h2>
              {plan.investigations.length === 0 ? (
                <p className="text-slate-500">No investigations listed for this encounter.</p>
              ) : (
                plan.investigations.map((inv: any) => (
                  <div key={inv.id} className="rounded-lg border border-slate-200 p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-semibold text-navy-900">{inv.name}</span> ({inv.category}, {inv.is_required ? 'Required' : 'Optional'})
                        {inv.result_summary && <div className="text-slate-600 mt-0.5">Result: {inv.result_summary}</div>}
                        {inv.not_required_reason && <div className="text-slate-500 mt-0.5">Reason: {inv.not_required_reason}</div>}
                      </div>
                      <StatusChip status={inv.status} />
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/investigations/${inv.id}`, 'POST', { status: 'COMPLETED', result_summary: inv.result_summary || 'Reviewed and satisfied' }, 'Marked complete.')} className="rounded bg-emerald-700 px-2.5 py-1 text-white font-medium">Mark Complete</button>
                      <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/investigations/${inv.id}`, 'POST', { status: 'FOLLOW_UP_NEEDED' }, 'Marked needs follow-up.')} className="rounded bg-amber-600 px-2.5 py-1 text-white font-medium">Needs Follow-up</button>
                      <input aria-label={`Not required reason for ${inv.name}`} placeholder="Reason if Not Required" value={invReasons[inv.id] ?? ''} onChange={(e) => setInvReasons((p) => ({ ...p, [inv.id]: e.target.value }))} className="rounded border border-slate-300 px-2 py-1" />
                      <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/investigations/${inv.id}`, 'POST', { status: 'NOT_REQUIRED', not_required_reason: invReasons[inv.id] ?? '' }, 'Marked not required with reason.')} className="rounded border border-slate-300 px-2.5 py-1 text-slate-700">Not Required</button>
                    </div>
                  </div>
                ))
              )}
              <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/confirm-investigations`, 'POST', {}, 'Investigations section confirmed.')} className="rounded-lg bg-navy-800 px-4 py-2 text-white font-semibold">Confirm Investigations</button>
            </section>
          )}

          {tab === 'medications' && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
              <h2 className="text-sm font-semibold text-navy-900">Clinician Medication Plan (No AI Prescriptions)</h2>
              <div className="space-y-2">
                {plan.medications.map((m: any) => (
                  <div key={m.id} className="rounded border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <strong>{m.medicine_name}</strong> {m.dose} • {m.frequency} • {m.timing} • {m.duration} ({m.action})
                      {m.patient_instructions && <div className="text-slate-600">{m.patient_instructions}</div>}
                    </div>
                    <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/medications/${m.id}`, 'DELETE', null, 'Medication removed — please re-confirm.')} className="text-rose-700 hover:underline">Remove</button>
                  </div>
                ))}
              </div>
              <form onSubmit={handleAddMed} className="grid grid-cols-2 sm:grid-cols-4 gap-2 border-t border-slate-200 pt-3">
                <input aria-label="Medicine name" required placeholder="Medicine name" value={medName} onChange={(e) => setMedName(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5" />
                <input aria-label="Dose" required placeholder="Dose (e.g. 500 mg)" value={medDose} onChange={(e) => setMedDose(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5" />
                <select aria-label="Frequency" value={medFreq} onChange={(e) => setMedFreq(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
                  <option>Once daily</option><option>Twice daily</option><option>As directed</option>
                </select>
                <select aria-label="Timing" value={medTiming} onChange={(e) => setMedTiming(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
                  <option>After food</option><option>Before food</option><option>Morning</option><option>Night</option>
                </select>
                <input aria-label="Duration" required placeholder="Duration" value={medDur} onChange={(e) => setMedDur(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5" />
                <select aria-label="Medication action" value={medAction} onChange={(e) => setMedAction(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
                  <option value="CONTINUE">Continue</option><option value="STOP">Stop</option><option value="CHANGE">Change</option>
                </select>
                <input aria-label="Patient instructions" placeholder="Patient instructions" value={medInst} onChange={(e) => setMedInst(e.target.value)} className="col-span-2 rounded border border-slate-300 px-2 py-1.5" />
                <button type="submit" className="rounded bg-navy-800 px-3 py-1.5 text-white font-medium">Add Medicine</button>
              </form>
              <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/confirm-medications`, 'POST', { instructions_reviewed: true }, 'Medication plan & patient instructions confirmed.')} className="rounded-lg bg-teal-700 px-4 py-2 text-white font-semibold">Confirm Medication Plan &amp; Instructions Reviewed</button>
            </section>
          )}

          {tab === 'followup' && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
              <h2 className="text-sm font-semibold text-navy-900">Follow-up Scheduling</h2>
              <div className="flex gap-4">
                <label className="flex items-center gap-1.5 font-medium"><input type="radio" checked={fupReq} onChange={() => setFupReq(true)} /> Follow-up Required (Yes)</label>
                <label className="flex items-center gap-1.5 font-medium"><input type="radio" checked={!fupReq} onChange={() => setFupReq(false)} /> Not Required (No)</label>
              </div>
              {!fupReq ? (
                <div className="space-y-2">
                  <input aria-label="Reason why follow-up is not required" value={noFupReason} onChange={(e) => setNoFupReason(e.target.value)} placeholder="Document reason why follow-up is not required..." className="w-full max-w-md rounded border border-slate-300 px-2.5 py-1.5" />
                  <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/follow-up`, 'POST', { followup_required: false, no_followup_reason: noFupReason }, 'Saved no-follow-up reason.')} className="rounded bg-navy-800 px-3 py-1.5 text-white font-medium">Save Reason</button>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  <div>
                    <label htmlFor="fu-dept" className="block text-slate-600">Department</label>
                    <select id="fu-dept" value={fupDept} onChange={(e) => setFupDept(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                      <option value="GENERAL">General Medicine</option><option value="CARDIOLOGY">Cardiology</option><option value="PEDIATRIC">Pediatric</option><option value="MATERNITY">Maternity</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="fu-doc" className="block text-slate-600">Clinician</label>
                    <select id="fu-doc" value={fupDoc} onChange={(e) => setFupDoc(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                      {clinicians.map((c) => <option key={c.id} value={c.id}>{c.display_name}</option>)}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="fu-date" className="block text-slate-600">Date</label>
                    <input id="fu-date" type="date" value={fupDate} onChange={(e) => setFupDate(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5" />
                  </div>
                  <div>
                    <label htmlFor="fu-time" className="block text-slate-600">Available Time Slot</label>
                    <select id="fu-time" value={fupTime} onChange={(e) => setFupTime(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                      {slots.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                    {slotMsg && <div className="text-rose-700 mt-1">{slotMsg}</div>}
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="fu-rsn" className="block text-slate-600">Visit Reason</label>
                    <input id="fu-rsn" value={fupReason} onChange={(e) => setFupReason(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5" />
                  </div>
                  <div>
                    <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/follow-up`, 'POST', { followup_required: true, department_code: fupDept, clinician_id: fupDoc, slot_date_iso: fupDate, slot_time_hhmm: fupTime, visit_reason: fupReason }, 'Follow-up appointment booked.')} className="rounded-lg bg-teal-700 px-4 py-2 text-white font-semibold">Book Appointment</button>
                  </div>
                </div>
              )}
              {plan.followup && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
                  <strong>Follow-up scheduled:</strong> {plan.followup.department_code} • {plan.followup.clinician_name} • {plan.followup.slot_date_iso} at {plan.followup.slot_time_hhmm} ({plan.followup.visit_reason})
                </div>
              )}
            </section>
          )}

          {tab === 'final' && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
              <h2 className="text-sm font-semibold text-navy-900">Final Discharge Review &amp; Checklist</h2>
              {plan.progress.blocking_reasons.length > 0 && (
                <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-1 text-amber-900">
                  <strong>{plan.progress.blocking_reasons.length} item(s) need attention:</strong>
                  {plan.progress.blocking_reasons.map((b: any, i: number) => (
                    <div key={i} className="flex items-center justify-between gap-2">
                      <span>• {b.message}</span>
                      <button type="button" onClick={() => setTab(b.area as Tab)} className="font-semibold underline">Review</button>
                    </div>
                  ))}
                </div>
              )}
              <div className="space-y-2">
                {[
                  ['identity_verified', 'Patient identity & demographics verified'],
                  ['warning_signs_explained', 'Red-flag warning signs explained to patient/family'],
                  ['discharge_documents_ready', 'Discharge papers & prescription instructions ready'],
                ].map(([k, label]) => (
                  <label key={k} className="flex items-center gap-2 text-slate-800">
                    <input
                      type="checkbox"
                      checked={(chk as any)[k]}
                      onChange={(e) => setChk((p) => ({ ...p, [k]: e.target.checked }))}
                    />
                    {label}
                  </label>
                ))}
              </div>
              <button type="button" onClick={() => call(`/api/v1/discharge/${plan.id}/checklist`, 'POST', chk, 'Checklist updated.')} className="rounded bg-navy-800 px-3 py-1.5 text-white font-medium">Save Checklist</button>

              <div className="border-t border-slate-200 pt-4 space-y-2">
                <button
                  type="button"
                  disabled={!readyToFinalize}
                  onClick={() => setConfirmOpen(true)}
                  className="rounded-lg bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:bg-slate-300 disabled:text-slate-600"
                >
                  Finalize Discharge
                </button>
                {!readyToFinalize && (
                  <p className="text-slate-500">Disabled until all 3 areas, checklist ticks, and Before You Act checks pass.</p>
                )}
              </div>

              {confirmOpen && (
                <div className="rounded-lg border-2 border-teal-700 bg-teal-50 p-4 space-y-2">
                  <div className="font-semibold text-navy-900">Confirm Final Discharge Action</div>
                  <p>Finalizing creates an immutable discharge PDF snapshot, transitions the bed to <strong>CLEANING</strong>, and sends a counter-referral if linked.</p>
                  <div className="flex gap-2">
                    <button type="button" onClick={async () => { setConfirmOpen(false); await call(`/api/v1/discharge/${plan.id}/finalize`, 'POST', {}, 'Discharge finalized successfully.') }} className="rounded bg-emerald-700 px-4 py-1.5 text-white font-semibold">Yes, Finalize</button>
                    <button type="button" onClick={() => setConfirmOpen(false)} className="rounded border border-slate-300 bg-white px-4 py-1.5 text-slate-700">Cancel</button>
                  </div>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  )
}
