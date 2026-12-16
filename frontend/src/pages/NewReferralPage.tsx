import { FormEvent, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { RefreshCw, Save, WifiOff } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import {
  OfflineReferralDraft,
  listOfflineDrafts,
  removeOfflineDraft,
  saveOfflineDraft,
} from '../lib/offlineQueue'

export function NewReferralPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const { refreshPendingDrafts } = useAuth()

  const [patients, setPatients] = useState<any[]>([])
  const [patientId, setPatientId] = useState(params.get('patientId') ?? '')
  const [dept, setDept] = useState('CARDIOLOGY')
  const [careLevel, setCareLevel] = useState('SPECIALIST')
  const [bedType, setBedType] = useState('ICU')
  const [needsEmergency, setNeedsEmergency] = useState(true)
  const [needsIcu, setNeedsIcu] = useState(true)
  const [needsIsolation, setNeedsIsolation] = useState(false)
  const [chiefComplaint, setChiefComplaint] = useState('Chest pain, abnormal ECG, low oxygen')
  const [bp, setBp] = useState('90/60')
  const [spo2, setSpo2] = useState('88')
  const [hr, setHr] = useState('124')
  const [tempC, setTempC] = useState('37.1')
  const [rr, setRr] = useState('26')
  const [historyText, setHistoryText] = useState('Hypertension, Diabetes')
  const [allergiesText, setAllergiesText] = useState('Penicillin')
  const [treatmentGiven, setTreatmentGiven] = useState('')
  const [reasonForReferral, setReasonForReferral] = useState('Requires specialist care and ICU bed unavailable locally.')

  const [drafts, setDrafts] = useState<OfflineReferralDraft[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const loadDrafts = async () => {
    const items = await listOfflineDrafts()
    setDrafts(items)
    await refreshPendingDrafts()
  }

  useEffect(() => {
    apiRequest<{ items: any[] }>('/api/v1/patients?page_size=100')
      .then((res) => {
        setPatients(res.items)
        if (!patientId && res.items.length > 0) {
          setPatientId(res.items[0].id)
        }
      })
      .catch(() => {})
    void loadDrafts()
  }, [])

  const buildPayload = () => ({
    patient_id: patientId,
    required_department_code: dept,
    required_care_level: careLevel,
    required_bed_type: bedType,
    needs_emergency: needsEmergency,
    needs_icu: needsIcu,
    needs_isolation: needsIsolation,
    intake_snapshot: {
      chief_complaint: chiefComplaint,
      symptoms: [chiefComplaint],
      vitals: {
        bp: bp || null,
        spo2: spo2 ? Number(spo2) : null,
        hr: hr ? Number(hr) : null,
        temp_c: tempC ? Number(tempC) : null,
        rr: rr ? Number(rr) : null,
      },
      history: historyText.split(',').map((s) => s.trim()).filter(Boolean),
      allergies: allergiesText.split(',').map((s) => s.trim()).filter(Boolean),
    },
    treatment_given_so_far: treatmentGiven || null,
    reason_for_referral: reasonForReferral || null,
  })

  const handleSaveOffline = async () => {
    const draft: OfflineReferralDraft = {
      id: `draft-${Date.now()}`,
      idempotencyKey: `idem-${crypto.randomUUID()}`,
      createdAtUtc: new Date().toISOString(),
      syncStatus: 'PENDING',
      payload: buildPayload(),
    }
    await saveOfflineDraft(draft)
    setNotice('Synthetic referral draft saved locally to browser IndexedDB (cleared on logout).')
    await loadDrafts()
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setNotice('')
    setSubmitting(true)
    const payload = buildPayload()
    const attemptKey = `idem-${crypto.randomUUID()}`
    try {
      const created = await apiRequest('/api/v1/referrals', {
        method: 'POST',
        body: JSON.stringify(payload),
        idempotencyKey: attemptKey,
      })
      navigate(`/admin/referrals/${created.id}`)
    } catch (err) {
      if (err instanceof ApiError && err.isNetworkError) {
        const draft: OfflineReferralDraft = {
          id: `draft-${Date.now()}`,
          idempotencyKey: attemptKey,
          createdAtUtc: new Date().toISOString(),
          syncStatus: 'PENDING',
          lastError: err.message,
          payload,
        }
        await saveOfflineDraft(draft)
        setNotice('Local backend unreachable — saved draft safely to IndexedDB for later sync.')
        await loadDrafts()
      } else {
        setError(err instanceof ApiError ? err.message : 'Unable to create referral.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  const handleSyncDraft = async (draft: OfflineReferralDraft) => {
    setError('')
    try {
      const created = await apiRequest('/api/v1/referrals', {
        method: 'POST',
        body: JSON.stringify(draft.payload),
        idempotencyKey: draft.idempotencyKey,
      })
      await removeOfflineDraft(draft.id)
      await loadDrafts()
      navigate(`/admin/referrals/${created.id}`)
    } catch (err) {
      const updated: OfflineReferralDraft = {
        ...draft,
        syncStatus: err instanceof ApiError && err.status === 409 ? 'CONFLICT' : 'FAILED',
        lastError: err instanceof ApiError ? err.message : 'Sync failed',
      }
      await saveOfflineDraft(updated)
      await loadDrafts()
      setError(`Sync issue (${updated.syncStatus}): ${updated.lastError}`)
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Create New Referral (PS-001)</h1>
        <p className="text-sm text-slate-600">
          CareIQ calculates an illustrative priority level with reasons and flags missing info. The sending clinician always makes the final decision.
        </p>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{notice}</div>}

      <form onSubmit={handleSubmit} className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
          <div className="sm:col-span-2">
            <label htmlFor="ref-pat" className="block text-xs font-medium text-slate-700">Synthetic Patient *</label>
            <select
              id="ref-pat"
              required
              value={patientId}
              onChange={(e) => setPatientId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
            >
              {patients.map((p) => (
                <option key={p.id} value={p.id}>{p.full_name} ({p.mrn}, {p.age}/{p.sex})</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="ref-dept" className="block text-xs font-medium text-slate-700">Required Department *</label>
            <select id="ref-dept" value={dept} onChange={(e) => setDept(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2">
              <option value="CARDIOLOGY">Cardiology</option>
              <option value="GENERAL">General Medicine</option>
              <option value="EMERGENCY">Emergency</option>
              <option value="PEDIATRIC">Pediatric</option>
              <option value="MATERNITY">Maternity</option>
              <option value="ISOLATION">Isolation</option>
            </select>
          </div>
          <div>
            <label htmlFor="ref-level" className="block text-xs font-medium text-slate-700">Care Level</label>
            <select id="ref-level" value={careLevel} onChange={(e) => setCareLevel(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2">
              <option value="LOCAL">Local Centre</option>
              <option value="DISTRICT">District Hospital</option>
              <option value="SPECIALIST">Specialist Hospital</option>
            </select>
          </div>
          <div>
            <label htmlFor="ref-bed" className="block text-xs font-medium text-slate-700">Required Bed Type</label>
            <select id="ref-bed" value={bedType} onChange={(e) => setBedType(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2">
              <option value="ICU">ICU</option>
              <option value="GENERAL">General Ward</option>
              <option value="EMERGENCY">Emergency</option>
              <option value="ISOLATION">Isolation</option>
              <option value="PEDIATRIC">Pediatric</option>
              <option value="MATERNITY">Maternity</option>
            </select>
          </div>
          <div className="flex flex-wrap items-center gap-4 pt-5 text-xs">
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={needsEmergency} onChange={(e) => setNeedsEmergency(e.target.checked)} /> Emergency</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={needsIcu} onChange={(e) => setNeedsIcu(e.target.checked)} /> ICU</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={needsIsolation} onChange={(e) => setNeedsIsolation(e.target.checked)} /> Isolation</label>
          </div>
        </div>

        <div>
          <label htmlFor="ref-cc" className="block text-xs font-medium text-slate-700">Chief Complaint &amp; Symptoms *</label>
          <input id="ref-cc" required value={chiefComplaint} onChange={(e) => setChiefComplaint(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-sm">
          <div>
            <label htmlFor="v-bp" className="block text-xs font-medium text-slate-700">BP (mmHg)</label>
            <input id="v-bp" value={bp} onChange={(e) => setBp(e.target.value)} placeholder="90/60" className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 tabular-nums" />
          </div>
          <div>
            <label htmlFor="v-spo2" className="block text-xs font-medium text-slate-700">SpO2 (%)</label>
            <input id="v-spo2" type="number" value={spo2} onChange={(e) => setSpo2(e.target.value)} placeholder="88" className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 tabular-nums" />
          </div>
          <div>
            <label htmlFor="v-hr" className="block text-xs font-medium text-slate-700">HR (bpm)</label>
            <input id="v-hr" type="number" value={hr} onChange={(e) => setHr(e.target.value)} placeholder="124" className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 tabular-nums" />
          </div>
          <div>
            <label htmlFor="v-temp" className="block text-xs font-medium text-slate-700">Temp (°C)</label>
            <input id="v-temp" type="number" step="0.1" value={tempC} onChange={(e) => setTempC(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 tabular-nums" />
          </div>
          <div>
            <label htmlFor="v-rr" className="block text-xs font-medium text-slate-700">RR (/min)</label>
            <input id="v-rr" type="number" value={rr} onChange={(e) => setRr(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 tabular-nums" />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <label htmlFor="ref-hist" className="block text-xs font-medium text-slate-700">History (comma-separated)</label>
            <input id="ref-hist" value={historyText} onChange={(e) => setHistoryText(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label htmlFor="ref-alg" className="block text-xs font-medium text-slate-700">Allergies (comma-separated)</label>
            <input id="ref-alg" value={allergiesText} onChange={(e) => setAllergiesText(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label htmlFor="ref-tx" className="block text-xs font-medium text-slate-700">Treatment Given So Far</label>
            <textarea id="ref-tx" rows={2} value={treatmentGiven} onChange={(e) => setTreatmentGiven(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
          <div>
            <label htmlFor="ref-rsn" className="block text-xs font-medium text-slate-700">Reason for Referral</label>
            <textarea id="ref-rsn" rows={2} value={reasonForReferral} onChange={(e) => setReasonForReferral(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" />
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={submitting || !patientId}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            {submitting ? 'Assessing...' : 'Create Draft & Find Suitable Hospitals'}
          </button>
          <button
            type="button"
            onClick={handleSaveOffline}
            className="inline-flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900 hover:bg-amber-100"
          >
            <WifiOff className="h-4 w-4" aria-hidden="true" />
            Save Offline Draft (Synthetic Only)
          </button>
        </div>
      </form>

      {/* Low-internet / Offline Draft Sync Queue */}
      {drafts.length > 0 && (
        <section className="rounded-xl border border-amber-200 bg-amber-50/50 p-5 space-y-3">
          <h2 className="text-sm font-semibold text-amber-950">
            Offline Synthetic Draft Queue ({drafts.length})
          </h2>
          <p className="text-xs text-amber-900">
            Stored in browser IndexedDB using idempotency keys (no duplicate creation on retry). Automatically cleared on sign out.
          </p>
          {drafts.map((d) => (
            <div key={d.id} className="rounded-lg border border-amber-200 bg-white p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <div className="font-semibold text-navy-900">
                  {d.payload.intake_snapshot?.chief_complaint || 'Draft referral'} ({d.payload.required_department_code})
                </div>
                <div className="text-slate-500">
                  Saved {new Date(d.createdAtUtc).toLocaleString()} • Status: <strong>{d.syncStatus}</strong>
                  {d.lastError ? ` — ${d.lastError}` : ''}
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => handleSyncDraft(d)}
                  className="inline-flex items-center gap-1 rounded bg-teal-700 px-3 py-1 text-white font-medium hover:bg-teal-800"
                >
                  <RefreshCw className="h-3 w-3" /> Sync Now
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    await removeOfflineDraft(d.id)
                    await loadDrafts()
                  }}
                  className="rounded border border-slate-300 px-2.5 py-1 text-slate-700 hover:bg-slate-50"
                >
                  Discard
                </button>
              </div>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
