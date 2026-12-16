import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download, ExternalLink, Sparkles } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { ProvenanceBadge, StatusChip } from '../components/StatusChip'

export function ReferralDetailPage() {
  const { referralId } = useParams()
  const { auth, hasRole } = useAuth()
  const [refData, setRefData] = useState<any>(null)
  const [cands, setCands] = useState<any>(null)
  const [selectedHospId, setSelectedHospId] = useState('')
  const [finalPriority, setFinalPriority] = useState('CRITICAL')
  const [ackMissing, setAckMissing] = useState(false)
  const [statusLink, setStatusLink] = useState('')
  const [noteText, setNoteText] = useState('')
  const [aiDraftMode, setAiDraftMode] = useState<string>('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Counter-referral form
  const [crTx, setCrTx] = useState('Inpatient acute stabilization completed.')
  const [crCond, setCrCond] = useState('Stable for local follow-up')
  const [crMeds, setCrMeds] = useState('Aspirin 75 mg OD (synthetic demo)')
  const [crFollowup, setCrFollowup] = useState('Review in 2 weeks at local clinic')

  const load = useCallback(async () => {
    if (!referralId) return
    setError('')
    try {
      const r = await apiRequest(`/api/v1/referrals/${referralId}`)
      setRefData(r)
      setFinalPriority(r.priority_final ?? r.priority_suggested ?? 'HIGH')
      const c = await apiRequest(`/api/v1/referrals/${referralId}/candidates`)
      setCands(c)
      setSelectedHospId(r.receiving_hospital_id ?? c.recommended_hospital_id ?? '')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load referral.')
    }
  }, [referralId])

  useEffect(() => {
    void load()
  }, [load])

  const act = async (path: string, body: any, okMsg: string, onSuccess?: (res: any) => void) => {
    setError('')
    setNotice('')
    try {
      const res = await apiRequest(path, { method: 'POST', body: JSON.stringify(body) })
      setNotice(okMsg)
      onSuccess?.(res)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Action failed.')
    }
  }

  const handleDraftSummary = async () => {
    if (!refData) return
    setError('')
    try {
      const job = await apiRequest('/api/v1/ai/tasks', {
        method: 'POST',
        body: JSON.stringify({
          task_type: 'DRAFT_REFERRAL',
          patient_id: refData.patient_id,
          metadata: {
            patient_name: refData.patient_name,
            age: refData.patient_age,
            sex: refData.patient_sex,
            chief_complaint: refData.intake_snapshot?.chief_complaint,
            priority: finalPriority,
            reasons: refData.priority_reasons,
            target_hospital: cands?.candidates?.find((x: any) => x.hospital_id === selectedHospId)?.hospital_name,
            department: refData.required_department_code,
            treatment_given: refData.treatment_given_so_far,
          },
        }),
      })
      setAiDraftMode(job.mode)
      if (job.artifact?.output?.draft_text) {
        await apiRequest(`/api/v1/referrals/${refData.id}`, {
          method: 'PUT',
          body: JSON.stringify({ version: refData.version, referral_summary: job.artifact.output.draft_text }),
        })
        setNotice(`Referral summary drafted (${job.mode}). Review and approve before sending.`)
        await load()
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not draft summary.')
    }
  }

  if (!refData) {
    return error ? <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div> : <div className="text-sm text-slate-500">Loading referral...</div>
  }

  const isSender = hasRole('sending_clinician') && auth?.hospital_ids.includes(refData.sending_hospital_id)
  const isReceiver = hasRole('receiving_clinician') && refData.receiving_hospital_id && auth?.hospital_ids.includes(refData.receiving_hospital_id)

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-navy-900">{refData.referral_code}</h1>
            <StatusChip status={refData.state} />
            <StatusChip status={refData.priority_final ?? refData.priority_suggested ?? 'MODERATE'} />
            {refData.is_emergency_escalated && <StatusChip status="CRITICAL" label="EMERGENCY QUEUE" />}
          </div>
          <p className="mt-1 text-sm text-slate-700">
            Patient: <Link className="font-semibold text-teal-700 hover:underline" to={`/admin/patients/${refData.patient_id}`}>{refData.patient_name}</Link>{' '}
            ({refData.patient_mrn}) • {refData.sending_hospital_name} → <strong>{refData.receiving_hospital_name ?? 'Pending match'}</strong>
          </p>
          <p className="mt-1 text-xs text-slate-500">
            EN: {refData.status_text_en} | TE: {refData.status_text_te}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a
            href={`/api/v1/referrals/${refData.id}/pdf`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> Referral PDF
          </a>
          <Link
            to={`/record-review/${refData.patient_id}`}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            PS-003 Record Review
          </Link>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {statusLink && (
        <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-xs text-teal-950 flex flex-wrap items-center justify-between gap-2">
          <div>
            <strong>Family Status Link (Non-clinical EN/TE, shown once):</strong>{' '}
            <code className="bg-white px-1.5 py-0.5 rounded">{statusLink}</code>
          </div>
          <Link to={statusLink} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold underline">
            Open Public Status <ExternalLink className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Priority & Missing Info */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Why Is This Patient Urgent? (Illustrative Rules)</h2>
          <ul className="list-disc pl-5 space-y-1 text-slate-700">
            {(refData.priority_reasons ?? []).map((r: string, i: number) => <li key={i}>{r}</li>)}
          </ul>
          {(refData.missing_info ?? []).length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
              <div className="font-semibold text-amber-900">Missing-Information Flags</div>
              <ul className="mt-1 list-disc pl-5 text-amber-900">
                {refData.missing_info.map((m: string, i: number) => <li key={i}>{m}</li>)}
              </ul>
            </div>
          )}
          <div className="border-t border-slate-200 pt-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-navy-900">Referral Summary Draft</span>
              {aiDraftMode && <ProvenanceBadge mode={aiDraftMode} />}
            </div>
            <p className="mt-1 whitespace-pre-wrap text-slate-700">{refData.referral_summary}</p>
            {isSender && refData.state === 'DRAFT' && (
              <button
                type="button"
                onClick={handleDraftSummary}
                className="mt-2 inline-flex items-center gap-1.5 rounded border border-teal-300 bg-teal-50 px-2.5 py-1 text-teal-900 font-medium hover:bg-teal-100"
              >
                <Sparkles className="h-3.5 w-3.5" /> Auto-Draft Referral Summary
              </button>
            )}
          </div>
        </section>

        {/* Workflow Actions */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Role-Authorized Workflow Actions</h2>
          {refData.reservation && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3">
              <strong>Reserved Bed (PS-002):</strong> {refData.reservation.bed_code} ({refData.reservation.bed_type}) • Status:{' '}
              {refData.reservation.status} • Expires {new Date(refData.reservation.expires_at_utc).toLocaleString()}
            </div>
          )}

          {isSender && ['DRAFT', 'REVIEWED'].includes(refData.state) && (
            <div className="space-y-3 border-b border-slate-200 pb-4">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="final-prio" className="block font-medium text-slate-700">Clinician Final Priority</label>
                  <select id="final-prio" value={finalPriority} onChange={(e) => setFinalPriority(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                    <option value="CRITICAL">CRITICAL</option>
                    <option value="HIGH">HIGH</option>
                    <option value="MODERATE">MODERATE</option>
                    <option value="ROUTINE">ROUTINE</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="target-hosp" className="block font-medium text-slate-700">Target Hospital</label>
                  <select id="target-hosp" value={selectedHospId} onChange={(e) => setSelectedHospId(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                    <option value="">— Select —</option>
                    {(cands?.candidates ?? []).map((c: any) => (
                      <option key={c.hospital_id} value={c.hospital_id}>
                        {c.hospital_name} ({c.eligible ? c.match_verdict : 'NOT SUITABLE'}, {c.distance_km}km)
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {refData.state === 'DRAFT' && (
                <button
                  type="button"
                  onClick={() => act(`/api/v1/referrals/${refData.id}/review`, { version: refData.version, decision: 'APPROVE', priority_final: finalPriority, receiving_hospital_id: selectedHospId }, 'Referral approved by clinician.')}
                  className="rounded-lg bg-navy-800 px-3 py-2 text-white font-semibold hover:bg-navy-700"
                >
                  1. Approve Priority &amp; Hospital
                </button>
              )}
              {refData.state === 'REVIEWED' && (
                <div className="space-y-2">
                  {(refData.missing_info ?? []).length > 0 && (
                    <label className="flex items-center gap-2 text-amber-900">
                      <input type="checkbox" checked={ackMissing} onChange={(e) => setAckMissing(e.target.checked)} />
                      Acknowledge missing intake item(s) before sending
                    </label>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      act(
                        `/api/v1/referrals/${refData.id}/send`,
                        { version: refData.version, acknowledge_missing_info: ackMissing },
                        'Referral sent to receiving hospital!',
                        (res) => { if (res.public_status_path) setStatusLink(res.public_status_path) },
                      )
                    }
                    className="rounded-lg bg-teal-700 px-3 py-2 text-white font-semibold hover:bg-teal-800"
                  >
                    2. Send Referral
                  </button>
                </div>
              )}
            </div>
          )}

          {isSender && refData.state === 'NEEDS_INFO' && (
            <div className="space-y-2">
              <div className="font-medium text-amber-900">
                Requested info: {refData.info_requests?.find((i: any) => i.status === 'OPEN')?.requested_item}
              </div>
              <textarea value={noteText} onChange={(e) => setNoteText(e.target.value)} placeholder="Provide requested details..." rows={2} className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/answer-info`, { response_text: noteText || 'Details attached' }, 'Information sent.')} className="rounded bg-teal-700 px-3 py-1.5 text-white font-medium">Send Requested Info</button>
            </div>
          )}

          {isSender && refData.state === 'REJECTED' && (
            <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/reopen-draft`, {}, 'Reopened draft to select alternate hospital.')} className="rounded bg-navy-800 px-3 py-1.5 text-white font-medium">Reopen &amp; Choose Alternate Hospital</button>
          )}

          {isReceiver && refData.state === 'SENT' && (
            <div className="space-y-2">
              <textarea value={noteText} onChange={(e) => setNoteText(e.target.value)} placeholder="Acceptance note, missing-info request, or rejection reason..." rows={2} className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/accept`, { version: refData.version, note: noteText || 'Accepted with bed hold' }, 'Referral accepted & bed reserved atomically!')} className="rounded bg-teal-700 px-3 py-1.5 text-white font-semibold hover:bg-teal-800">Accept (+ Atomic Bed Reserve)</button>
                <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/request-info`, { requested_item: noteText || 'Please upload latest ECG' }, 'Requested additional info.')} className="rounded border border-amber-400 bg-amber-50 px-3 py-1.5 text-amber-900 font-medium">Request More Info</button>
                <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/reject`, { version: refData.version, reason: noteText || 'Capacity unavailable' }, 'Referral rejected.')} className="rounded border border-rose-300 bg-rose-50 px-3 py-1.5 text-rose-900 font-medium">Reject</button>
              </div>
            </div>
          )}

          {(isSender || isReceiver) && refData.state === 'ACCEPTED' && (
            <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/start-transfer`, {}, 'Transfer started!')} className="rounded bg-teal-700 px-3 py-2 text-white font-semibold">Start Patient Transfer</button>
          )}

          {isReceiver && refData.state === 'TRANSFER_STARTED' && (
            <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/confirm-arrival`, {}, 'Arrival confirmed; reserved bed transitioned to OCCUPIED.')} className="rounded bg-teal-700 px-3 py-2 text-white font-semibold">Confirm Patient Arrival</button>
          )}

          {isReceiver && ['ARRIVED', 'TREATMENT_COMPLETE'].includes(refData.state) && (
            <div className="space-y-2 border-t border-slate-200 pt-3">
              <div className="font-semibold text-navy-900">Close Loop — Issue Counter-Referral</div>
              <input value={crTx} onChange={(e) => setCrTx(e.target.value)} placeholder="Treatment completed" className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <input value={crCond} onChange={(e) => setCrCond(e.target.value)} placeholder="Condition" className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <input value={crMeds} onChange={(e) => setCrMeds(e.target.value)} placeholder="Continuing medicines" className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <input value={crFollowup} onChange={(e) => setCrFollowup(e.target.value)} placeholder="Follow-up instructions" className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/counter-referral`, { treatment_completed: crTx, condition_at_return: crCond, continuing_medicines: crMeds, follow_up_instructions: crFollowup }, 'Counter-referral sent back to sending clinic.')} className="rounded bg-teal-700 px-3 py-1.5 text-white font-semibold">Send Counter-Referral</button>
                <Link to={`/admin/discharge/${refData.encounter_id}`} className="rounded border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50">Open PS9 Discharge Plan</Link>
              </div>
            </div>
          )}

          {isSender && refData.state === 'COUNTER_REFERRAL_SENT' && (
            <button type="button" onClick={() => act(`/api/v1/referrals/${refData.id}/close`, {}, 'Referral loop closed!')} className="rounded bg-emerald-700 px-3 py-2 text-white font-semibold">Acknowledge Counter-Referral &amp; Close Loop</button>
          )}

          {refData.counter_referral && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 space-y-1">
              <div className="font-semibold text-emerald-900">Counter-Referral Summary</div>
              <div><strong>Treatment:</strong> {refData.counter_referral.treatment_completed}</div>
              <div><strong>Condition:</strong> {refData.counter_referral.condition_at_return}</div>
              <div><strong>Medicines:</strong> {refData.counter_referral.continuing_medicines}</div>
              <div><strong>Follow-up:</strong> {refData.counter_referral.follow_up_instructions}</div>
            </div>
          )}
        </section>
      </div>

      {/* Candidate Hospital Matching Matrix (PDF p. 5 & 14) */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
        <h2 className="text-sm font-semibold text-navy-900">Candidate Hospital Matching (Live DB Capacity Checked First)</h2>
        {cands && !cands.has_match && (
          <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">{cands.no_match_guidance}</div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
              <tr>
                <th className="px-3 py-2">Hospital</th>
                <th className="px-3 py-2">Distance</th>
                <th className="px-3 py-2">Dept</th>
                <th className="px-3 py-2">EMG</th>
                <th className="px-3 py-2">ICU (Free)</th>
                <th className="px-3 py-2">Target Free</th>
                <th className="px-3 py-2">Verdict</th>
                <th className="px-3 py-2">Exclusion Reasons / Warnings</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(cands?.candidates ?? []).map((c: any) => (
                <tr key={c.hospital_id} className={c.eligible ? 'bg-emerald-50/30' : 'bg-rose-50/20'}>
                  <td className="px-3 py-2.5 font-semibold text-navy-900">{c.hospital_name}</td>
                  <td className="px-3 py-2.5 tabular-nums">{c.distance_km} km</td>
                  <td className="px-3 py-2.5">{c.has_required_department ? 'Yes' : 'No'}</td>
                  <td className="px-3 py-2.5">{c.has_emergency ? 'Yes' : 'No'}</td>
                  <td className="px-3 py-2.5 tabular-nums">{c.has_icu ? `Yes (${c.available_icu_beds})` : 'No'}</td>
                  <td className="px-3 py-2.5 tabular-nums">{c.available_target_beds} free / {c.cleaning_target_beds} clean</td>
                  <td className="px-3 py-2.5"><StatusChip status={c.eligible ? 'AVAILABLE' : 'REJECTED'} label={c.match_verdict.replace(/_/g, ' ')} /></td>
                  <td className="px-3 py-2.5 text-slate-600">
                    {c.exclusion_reasons.join('; ') || 'All criteria satisfied.'}
                    {c.warnings?.length > 0 && <div className="text-amber-800 mt-0.5">{c.warnings.join(' ')}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Referral Audit Events */}
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-navy-900">Referral Audit Timeline</h2>
        <div className="mt-3 space-y-2 text-xs">
          {(refData.events ?? []).map((ev: any) => (
            <div key={ev.id} className="flex flex-wrap items-center gap-3 border-l-2 border-teal-600 pl-3 py-1">
              <span className="font-mono text-[11px] text-slate-500 tabular-nums w-40">{new Date(ev.created_at_utc).toLocaleString()}</span>
              <StatusChip status={ev.to_state} />
              <span className="text-slate-700">{ev.reason || '—'}</span>
              <span className="text-slate-400 ml-auto">{ev.actor_role}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
