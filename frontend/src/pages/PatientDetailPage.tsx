import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Check,
  Download,
  FileText,
  Sparkles,
  Upload,
} from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { ProvenanceBadge, StatusChip } from '../components/StatusChip'

export function PatientDetailPage() {
  const { patientId } = useParams()
  const [patient, setPatient] = useState<any>(null)
  const [docs, setDocs] = useState<any[]>([])
  const [obs, setObs] = useState<any[]>([])
  const [notes, setNotes] = useState<any[]>([])
  const [timeline, setTimeline] = useState<any[]>([])
  const [jobs, setJobs] = useState<any[]>([])
  const [selectedDoc, setSelectedDoc] = useState<any>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [uploading, setUploading] = useState(false)
  const [runningAi, setRunningAi] = useState(false)

  // Upload form
  const [docType, setDocType] = useState('BLOOD_TEST')
  const [file, setFile] = useState<File | null>(null)

  // Manual observation form
  const [obsCat, setObsCat] = useState('LAB')
  const [obsConcept, setObsConcept] = useState('hemoglobin')
  const [obsValue, setObsValue] = useState('')
  const [obsUnit, setObsUnit] = useState('g/dL')
  const [obsSource, setObsSource] = useState('Local Note')

  // Note form
  const [noteTitle, setNoteTitle] = useState('')
  const [noteBody, setNoteBody] = useState('')

  const loadAll = useCallback(async () => {
    if (!patientId) return
    setError('')
    try {
      const [p, d, o, n, t, j] = await Promise.all([
        apiRequest(`/api/v1/patients/${patientId}`),
        apiRequest(`/api/v1/patients/${patientId}/documents`),
        apiRequest(`/api/v1/patients/${patientId}/observations`),
        apiRequest(`/api/v1/patients/${patientId}/notes`),
        apiRequest(`/api/v1/intelligence/patients/${patientId}/timeline`),
        apiRequest(`/api/v1/ai/jobs?patient_id=${patientId}`),
      ])
      setPatient(p)
      setDocs(d.items)
      setObs(o.items)
      setNotes(n.items)
      setTimeline(t.events ?? t.items ?? [])
      setJobs(j.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load patient record.')
    }
  }, [patientId])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault()
    if (!file || !patientId) return
    setError('')
    setNotice('')
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('doc_type', docType)
      if (patient?.encounters?.[0]?.id) {
        form.append('encounter_id', patient.encounters[0].id)
      }
      const res = await apiRequest(`/api/v1/patients/${patientId}/documents`, {
        method: 'POST',
        body: form,
        isFormData: true,
      })
      setSelectedDoc(res)
      setFile(null)
      setNotice(`Uploaded '${res.original_filename_sanitized}' (${res.page_count} page(s), ${res.extraction_status}).`)
      await loadAll()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const handleInspectDoc = async (docId: string) => {
    try {
      const d = await apiRequest(`/api/v1/documents/${docId}`)
      setSelectedDoc(d)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not inspect document.')
    }
  }

  const handleRunAiExtract = async (docId?: string) => {
    if (!patientId) return
    setRunningAi(true)
    setError('')
    setNotice('')
    try {
      const res = await apiRequest('/api/v1/ai/tasks', {
        method: 'POST',
        body: JSON.stringify({
          task_type: docId ? 'EXTRACT_DOCUMENT' : 'SUMMARIZE_PATIENT',
          patient_id: patientId,
          document_ids: docId ? [docId] : [],
        }),
      })
      setNotice(`Job ${res.status} (${res.mode} • ${res.model_id}). Review the draft below before approving.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'AI task failed.')
    } finally {
      setRunningAi(false)
    }
  }

  const handleReviewArtifact = async (artifactId: string, decision: 'APPROVED' | 'REJECTED') => {
    try {
      const res = await apiRequest(`/api/v1/ai/artifacts/${artifactId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          review_notes: `Reviewed in patient workspace (${decision})`,
          promote_facts_to_observations: decision === 'APPROVED',
        }),
      })
      setNotice(`Draft ${decision}. Promoted ${res.promoted_observations} verified fact(s) to observations.`)
      await loadAll()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Review failed.')
    }
  }

  const handleAddObs = async (e: FormEvent) => {
    e.preventDefault()
    if (!patientId || !obsValue.trim()) return
    const num = Number(obsValue.split('/')[0])
    try {
      await apiRequest(`/api/v1/patients/${patientId}/observations`, {
        method: 'POST',
        body: JSON.stringify({
          encounter_id: patient?.encounters?.[0]?.id,
          category: obsCat,
          concept_code: obsConcept,
          concept_label: obsConcept.replace(/_/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase()),
          value_text: obsValue,
          value_numeric: Number.isFinite(num) ? num : null,
          unit: obsUnit || null,
          source_label: obsSource || 'Manual Entry',
        }),
      })
      setObsValue('')
      setNotice('Observation recorded.')
      await loadAll()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save observation.')
    }
  }

  const handleAddNote = async (e: FormEvent) => {
    e.preventDefault()
    if (!patientId || !noteTitle.trim() || !noteBody.trim()) return
    try {
      await apiRequest(`/api/v1/patients/${patientId}/notes`, {
        method: 'POST',
        body: JSON.stringify({
          encounter_id: patient?.encounters?.[0]?.id,
          note_type: 'PROGRESS',
          title: noteTitle,
          body: noteBody,
        }),
      })
      setNoteTitle('')
      setNoteBody('')
      setNotice('Immutable clinical note saved.')
      await loadAll()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save note.')
    }
  }

  if (!patient) {
    return error ? (
      <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div>
    ) : (
      <div className="text-sm text-slate-500">Loading patient profile...</div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Persistent patient header */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-navy-900">{patient.full_name}</h1>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-mono text-slate-700">{patient.mrn}</span>
            <StatusChip status="DRAFT" label="Synthetic Only" />
          </div>
          <p className="mt-1 text-xs text-slate-600 tabular-nums">
            {patient.age} yrs • {patient.sex} • Origin: {patient.origin_hospital?.name} •{' '}
            Allergies: {patient.known_allergies.length ? patient.known_allergies.join(', ') : 'None recorded'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to={`/admin/referrals/new?patientId=${patient.id}`}
            className="rounded-lg bg-teal-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-800"
          >
            Create Referral
          </Link>
          <Link
            to={`/admin/record-review/${patient.id}`}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Record Review ({patient.open_discrepancies})
          </Link>
          <button
            type="button"
            disabled={runningAi}
            onClick={() => handleRunAiExtract()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-teal-300 bg-teal-50 px-3 py-1.5 text-xs font-medium text-teal-900 hover:bg-teal-100"
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            {runningAi ? 'Running...' : 'Summarize Patient'}
          </button>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Documents & Upload */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <Upload className="h-4 w-4 text-teal-700" aria-hidden="true" />
            Uploaded Documents (PDF, TXT, PNG, JPG — max 10 MB)
          </h2>
          <form onSubmit={handleUpload} className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
            <div>
              <label htmlFor="doc-type" className="block text-xs font-medium text-slate-600">Type</label>
              <select
                id="doc-type"
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
              >
                <option value="BLOOD_TEST">Blood Test</option>
                <option value="ECG">ECG</option>
                <option value="IMAGING_REPORT">Imaging Report</option>
                <option value="PRESCRIPTION">Prescription</option>
                <option value="DOCTOR_NOTE">Doctor Note</option>
                <option value="PREVIOUS_RECORD">Previous Record</option>
              </select>
            </div>
            <div>
              <label htmlFor="doc-file" className="block text-xs font-medium text-slate-600">File</label>
              <input
                id="doc-file"
                type="file"
                accept=".pdf,.txt,.png,.jpg,.jpeg"
                required
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="mt-1 w-full text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={uploading || !file}
              className="rounded-lg bg-navy-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-navy-700 disabled:opacity-50"
            >
              {uploading ? 'Validating...' : 'Upload & Extract Text'}
            </button>
          </form>

          <div className="space-y-2">
            {docs.length === 0 ? (
              <p className="text-xs text-slate-500">No documents uploaded yet.</p>
            ) : (
              docs.map((d) => (
                <div key={d.id} className="rounded-lg border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-medium text-navy-900 flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-slate-500" />
                      {d.original_filename_sanitized}
                    </div>
                    <div className="mt-0.5 text-slate-500 tabular-nums">
                      {d.doc_type} • {d.page_count} page(s) • SHA256 {d.sha256.slice(0, 10)}…
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusChip status={d.extraction_status} />
                    <button type="button" onClick={() => handleInspectDoc(d.id)} className="text-teal-700 font-medium hover:underline">
                      Pages
                    </button>
                    <button
                      type="button"
                      disabled={runningAi}
                      onClick={() => handleRunAiExtract(d.id)}
                      className="rounded border border-teal-300 bg-teal-50 px-2 py-0.5 text-teal-900 font-medium hover:bg-teal-100"
                    >
                      Extract Facts
                    </button>
                    <a
                      href={`/api/v1/documents/${d.id}/download`}
                      className="inline-flex items-center gap-1 text-slate-600 hover:text-navy-900"
                      aria-label={`Download ${d.original_filename_sanitized}`}
                    >
                      <Download className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>
              ))
            )}
          </div>

          {selectedDoc && (
            <div className="rounded-lg border border-sky-200 bg-sky-50/40 p-3 space-y-2 text-xs">
              <div className="font-semibold text-navy-900">
                Extracted Pages: {selectedDoc.original_filename_sanitized}
              </div>
              {selectedDoc.extraction_error && (
                <p className="text-amber-900 font-medium">{selectedDoc.extraction_error}</p>
              )}
              {(selectedDoc.pages ?? []).map((pg: any) => (
                <div key={pg.page_number} className="rounded border border-slate-200 bg-white p-2">
                  <div className="font-medium text-slate-700">
                    Page {pg.page_number} {pg.needs_manual_review ? '• Manual Review Flagged' : ''}
                  </div>
                  <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px] text-slate-700">
                    {pg.text_content || '(No embedded text — OCR unavailable or blank page)'}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* AI Drafts & Review */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900">Extraction &amp; AI Draft Review Queue</h2>
          {jobs.length === 0 ? (
            <p className="text-xs text-slate-500">
              No AI/template jobs yet. Upload a document and click &ldquo;Extract Facts&rdquo; or &ldquo;Summarize Patient&rdquo;.
            </p>
          ) : (
            <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
              {jobs.map((j) => (
                <div key={j.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-navy-900">{j.task_type.replace(/_/g, ' ')}</div>
                    <div className="flex items-center gap-1.5">
                      <ProvenanceBadge mode={j.mode} modelId={j.model_id} />
                      <StatusChip status={j.artifact?.review_status ?? j.status} />
                    </div>
                  </div>
                  {j.error_message && <p className="text-rose-700">{j.error_code}: {j.error_message}</p>}
                  {j.artifact && (
                    <>
                      <p className="text-slate-700 whitespace-pre-wrap">{j.artifact.output.summary}</p>
                      <div className="text-[11px] text-slate-500 tabular-nums">
                        Verified facts: {j.artifact.validation_report.verified_facts_count} • Rejected quotes:{' '}
                        {j.artifact.validation_report.rejected_facts_count} • Latency: {j.latency_ms}ms
                      </div>
                      {j.artifact.review_status === 'DRAFT' && (
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleReviewArtifact(j.artifact.id, 'APPROVED')}
                            className="inline-flex items-center gap-1 rounded bg-teal-700 px-2.5 py-1 text-white font-medium hover:bg-teal-800"
                          >
                            <Check className="h-3 w-3" /> Approve &amp; Promote Facts
                          </button>
                          <button
                            type="button"
                            onClick={() => handleReviewArtifact(j.artifact.id, 'REJECTED')}
                            className="rounded border border-slate-300 px-2.5 py-1 text-slate-700 hover:bg-slate-50"
                          >
                            Reject
                          </button>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Manual Observations */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4">
          <h2 className="text-sm font-semibold text-navy-900">Observations ({obs.length})</h2>
          <form onSubmit={handleAddObs} className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
            <select value={obsCat} onChange={(e) => setObsCat(e.target.value)} aria-label="Category" className="rounded border border-slate-300 px-2 py-1.5">
              <option value="LAB">LAB</option>
              <option value="VITAL">VITAL</option>
              <option value="ALLERGY">ALLERGY</option>
              <option value="MEDICATION">MEDICATION</option>
              <option value="LATERALITY">LATERALITY</option>
              <option value="DIAGNOSIS">DIAGNOSIS</option>
            </select>
            <input value={obsConcept} onChange={(e) => setObsConcept(e.target.value)} aria-label="Concept" placeholder="concept" className="rounded border border-slate-300 px-2 py-1.5" />
            <input value={obsValue} onChange={(e) => setObsValue(e.target.value)} aria-label="Value" placeholder="value (e.g. 9.0)" required className="rounded border border-slate-300 px-2 py-1.5" />
            <input value={obsUnit} onChange={(e) => setObsUnit(e.target.value)} aria-label="Unit" placeholder="unit" className="rounded border border-slate-300 px-2 py-1.5" />
            <button type="submit" className="rounded bg-teal-700 px-2 py-1.5 text-white font-medium hover:bg-teal-800">Add</button>
            <input value={obsSource} onChange={(e) => setObsSource(e.target.value)} aria-label="Source label" placeholder="Source label" className="col-span-2 sm:col-span-5 rounded border border-slate-300 px-2 py-1.5" />
          </form>
          <div className="max-h-64 overflow-y-auto divide-y divide-slate-100 text-xs">
            {obs.map((o) => (
              <div key={o.id} className="py-2 flex items-start justify-between gap-2">
                <div>
                  <span className="font-semibold text-navy-900">{o.concept_label}:</span> {o.value_text} {o.unit ?? ''}
                  <div className="text-[11px] text-slate-500">
                    {o.source_label} {o.source_page ? `(p.${o.source_page})` : ''} • {o.source_type}
                  </div>
                </div>
                <StatusChip status={o.verification_status} />
              </div>
            ))}
          </div>
        </section>

        {/* Clinical Notes */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
          <h2 className="text-sm font-semibold text-navy-900">Immutable Clinical Notes ({notes.length})</h2>
          <form onSubmit={handleAddNote} className="space-y-2 text-xs">
            <input aria-label="Note title" value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} placeholder="Note title" required className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
            <textarea aria-label="Note body" value={noteBody} onChange={(e) => setNoteBody(e.target.value)} placeholder="Synthetic clinical note..." rows={3} required className="w-full rounded border border-slate-300 px-2.5 py-1.5" />
            <button type="submit" className="rounded bg-navy-800 px-3 py-1.5 text-white font-medium hover:bg-navy-700">Save Note</button>
          </form>
          <div className="space-y-2 max-h-52 overflow-y-auto text-xs">
            {notes.map((n) => (
              <div key={n.id} className="rounded border border-slate-200 p-2.5">
                <div className="font-semibold text-navy-900">{n.title}</div>
                <p className="mt-1 text-slate-700 whitespace-pre-wrap">{n.body}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Unified Cross-Module Timeline */}
      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-navy-900">Unified Patient Journey Timeline ({timeline.length})</h2>
        <div className="mt-3 space-y-2 max-h-72 overflow-y-auto text-xs">
          {timeline.map((ev, i) => (
            <div key={i} className="flex flex-wrap items-start gap-3 border-l-2 border-teal-600 pl-3 py-1">
              <span className="font-mono text-[11px] text-slate-500 tabular-nums w-36 shrink-0">
                {new Date(ev.timestamp_utc ?? ev.timestamp).toLocaleString()}
              </span>
              <span className="rounded bg-navy-800 text-white px-1.5 py-0.5 text-[10px] font-semibold">
                {ev.module}
              </span>
              <div className="flex-1 min-w-0">
                <div className="font-medium text-navy-900">{ev.title}</div>
                {ev.detail && <div className="text-slate-600 truncate">{ev.detail}</div>}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
