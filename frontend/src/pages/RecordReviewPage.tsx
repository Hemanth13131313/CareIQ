import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AlertOctagon, RefreshCw, Sparkles } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError, apiRequest } from '../api/client'
import { ProvenanceBadge, StatusChip } from '../components/StatusChip'

export function RecordReviewPage() {
  const { patientId } = useParams()
  const navigate = useNavigate()
  const [dash, setDash] = useState<any>(null)
  const [comparison, setComparison] = useState<any>(null)
  const [discs, setDiscs] = useState<any[]>([])
  const [reviewReasons, setReviewReasons] = useState<Record<string, string>>({})
  const [corrValues, setCorrValues] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [scanning, setScanning] = useState(false)

  const loadDash = useCallback(async () => {
    try {
      const d = await apiRequest('/api/v1/dashboard/discrepancies')
      setDash(d)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load documentation dashboard.')
    }
  }, [])

  const loadPatient = useCallback(async (pid: string) => {
    setError('')
    try {
      const [c, dl] = await Promise.all([
        apiRequest(`/api/v1/patients/${pid}/comparison`),
        apiRequest(`/api/v1/patients/${pid}/discrepancies`),
      ])
      setComparison(c)
      setDiscs(dl.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load patient discrepancy view.')
    }
  }, [])

  useEffect(() => {
    void loadDash()
  }, [loadDash])

  useEffect(() => {
    if (patientId) {
      void loadPatient(patientId)
    }
  }, [patientId, loadPatient])

  const handleScan = async () => {
    if (!patientId) return
    setScanning(true)
    setError('')
    try {
      const res = await apiRequest(`/api/v1/patients/${patientId}/discrepancies/run`, { method: 'POST' })
      setDiscs(res.items)
      setNotice(`Discrepancy check complete: ${res.total} flag(s). Record Health: ${res.record_health.status}.`)
      await loadPatient(patientId)
      await loadDash()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Scan failed.')
    } finally {
      setScanning(false)
    }
  }

  const handleReview = async (discId: string, decision: 'CONFIRM_REPORT' | 'CORRECT' | 'DISMISS') => {
    const reason = (reviewReasons[discId] ?? '').trim() || `Clinician ${decision.toLowerCase()} after source review`
    setError('')
    try {
      await apiRequest(`/api/v1/discrepancies/${discId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          reason,
          corrected_value_text: decision === 'CORRECT' ? (corrValues[discId] ?? '').trim() : undefined,
        }),
      })
      setNotice(`Discrepancy marked ${decision}. Original source observations remain immutable.`)
      if (patientId) await loadPatient(patientId)
      await loadDash()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Review failed.')
    }
  }

  const handleExplainAi = async (discId: string) => {
    try {
      const job = await apiRequest('/api/v1/ai/tasks', {
        method: 'POST',
        body: JSON.stringify({ task_type: 'EXPLAIN_DISCREPANCY', patient_id: patientId, entity_id: discId }),
      })
      setNotice(`Explanation drafted (${job.mode}).`)
      if (patientId) await loadPatient(patientId)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Explanation draft failed.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">PS-003 Report Discrepancy Detector</h1>
          <p className="text-sm text-slate-600">
            &ldquo;One Patient, One Truth&rdquo; — catches disagreements before care decisions. Original documents are never overwritten.
          </p>
        </div>
        {patientId && (
          <button
            type="button"
            disabled={scanning}
            onClick={handleScan}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
          >
            <RefreshCw className={`h-4 w-4 ${scanning ? 'animate-spin' : ''}`} />
            Run Discrepancy Scan
          </button>
        )}
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {/* Documentation Dashboard */}
      {dash && (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
          <div className="xl:col-span-2 rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <h2 className="text-sm font-semibold text-navy-900">Hospital Documentation Quality (High-Priority First)</h2>
              <span className="tabular-nums text-slate-500">
                Checked: {dash.patients_checked} • Pending: {dash.pending_count} • Resolved: {dash.resolved_count}
              </span>
            </div>
            <div className="overflow-x-auto max-h-60 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-600 sticky top-0">
                  <tr>
                    <th className="px-3 py-2">Patient</th>
                    <th className="px-3 py-2">Record Health</th>
                    <th className="px-3 py-2">Open</th>
                    <th className="px-3 py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {dash.patients.map((p: any) => (
                    <tr key={p.patient_id} className={p.patient_id === patientId ? 'bg-teal-50/50' : ''}>
                      <td className="px-3 py-2 font-medium text-navy-900">
                        {p.patient_name} <span className="text-slate-400">({p.mrn})</span>
                      </td>
                      <td className="px-3 py-2"><StatusChip status={p.health_status} /></td>
                      <td className="px-3 py-2 tabular-nums">{p.open_count}</td>
                      <td className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() => navigate(`/admin/record-review/${p.patient_id}`)}
                          className="text-teal-700 font-semibold hover:underline"
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-navy-900">Discrepancies by Category</h2>
            {dash.by_category.length === 0 ? (
              <p className="mt-6 text-xs text-slate-500">Select a patient and run a scan to populate category counts.</p>
            ) : (
              <div className="mt-3 h-48 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dash.by_category}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 9 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#0f2942" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Selected Patient View */}
      {patientId && comparison && (
        <div className="space-y-6">
          {/* Before You Act Warning Box (PDF p. 22) */}
          {comparison.record_health.before_you_act_blocked && (
            <div role="alert" className="rounded-xl border-2 border-rose-700 bg-rose-700 text-white p-5 space-y-2 shadow-sm">
              <div className="flex items-center gap-2 text-sm font-bold uppercase tracking-wide">
                <AlertOctagon className="h-5 w-5" aria-hidden="true" />
                CAREIQ CHECK — Before You Act
              </div>
              <p className="text-sm">
                {comparison.record_health.blocking_discrepancies.length} important difference(s) require clinician review before finalizing prescriptions or discharge:
              </p>
              <ul className="list-disc pl-5 text-xs space-y-0.5">
                {comparison.record_health.blocking_discrepancies.map((b: any) => (
                  <li key={b.id}>{b.title} ({b.severity})</li>
                ))}
              </ul>
            </div>
          )}

          {/* Side-by-Side Comparison Matrix (PDF p. 22) */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 overflow-x-auto space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-navy-900">Side-by-Side Record Comparison</h2>
              <StatusChip status={comparison.record_health.status} />
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-navy-800 text-white uppercase">
                <tr>
                  <th className="px-3 py-2">Information</th>
                  {comparison.sources.map((src: string) => <th key={src} className="px-3 py-2">{src}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {comparison.rows.map((row: any) => (
                  <tr key={row.concept_code} className={row.has_conflict ? 'bg-rose-50' : ''}>
                    <td className="px-3 py-2.5 font-semibold text-navy-900">{row.concept_label}</td>
                    {comparison.sources.map((src: string) => {
                      const vals = row.by_source[src] ?? []
                      return (
                        <td key={src} className="px-3 py-2.5">
                          {vals.length === 0 ? '—' : vals.map((v: any) => (
                            <div key={v.id}>
                              <span className="font-medium">{v.value_text} {v.unit ?? ''}</span>
                              {v.source_page && <span className="text-slate-500"> (p.{v.source_page})</span>}
                            </div>
                          ))}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* Discrepancy Review Cards */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold text-navy-900">Detected Discrepancies &amp; Evidence Review ({discs.length})</h2>
            {discs.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-6 text-xs text-slate-500">
                No discrepancies flagged yet. Click &ldquo;Run Discrepancy Scan&rdquo; above to check patient records.
              </div>
            ) : (
              discs.map((d) => (
                <article key={d.id} className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs shadow-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusChip status={d.severity} />
                      <StatusChip status={d.status} />
                      <span className="font-semibold text-sm text-navy-900">{d.title}</span>
                    </div>
                    <span className="text-slate-500">{d.discrepancy_type}</span>
                  </div>
                  <p className="text-slate-700"><strong>Why flagged:</strong> {d.explanation_deterministic}</p>
                  {d.possible_explanation && <p className="text-slate-600"><strong>Possible explanation:</strong> {d.possible_explanation}</p>}
                  {d.temporal_note && <p className="text-amber-900"><strong>Timing / Latest info:</strong> {d.temporal_note}</p>}

                  {/* Evidence Side-by-Side */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-slate-50 rounded-lg p-3 border border-slate-200">
                    <div>
                      <div className="font-semibold text-navy-900">Source A: {d.source_a.source_label}</div>
                      <div>Value: <strong>{d.source_a.value_text} {d.source_a.unit ?? ''}</strong></div>
                      {d.source_a.source_page && <div>Page {d.source_a.source_page}</div>}
                      {d.source_a.evidence_quote && <div className="italic text-slate-600">&ldquo;{d.source_a.evidence_quote}&rdquo;</div>}
                      {d.source_a.source_doc_id && (
                        <Link to={`/admin/patients/${patientId}`} className="text-teal-700 underline">Show me the source report</Link>
                      )}
                    </div>
                    {d.source_b && (
                      <div>
                        <div className="font-semibold text-navy-900">Source B: {d.source_b.source_label}</div>
                        <div>Value: <strong>{d.source_b.value_text} {d.source_b.unit ?? ''}</strong></div>
                        {d.source_b.source_page && <div>Page {d.source_b.source_page}</div>}
                        {d.source_b.evidence_quote && <div className="italic text-slate-600">&ldquo;{d.source_b.evidence_quote}&rdquo;</div>}
                      </div>
                    )}
                  </div>

                  {d.ai_explanation && (
                    <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3 space-y-1">
                      <ProvenanceBadge mode={d.ai_explanation.mode} modelId={d.ai_explanation.model_id} />
                      <p className="text-slate-700">{d.ai_explanation.summary}</p>
                    </div>
                  )}

                  {['OPEN', 'IN_REVIEW', 'REOPENED'].includes(d.status) && (
                    <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 pt-3">
                      <input
                        aria-label="Review justification note"
                        placeholder="Justification / review note..."
                        value={reviewReasons[d.id] ?? ''}
                        onChange={(e) => setReviewReasons((p) => ({ ...p, [d.id]: e.target.value }))}
                        className="flex-1 min-w-[200px] rounded border border-slate-300 px-2.5 py-1.5"
                      />
                      <input
                        aria-label="Corrected observation value"
                        placeholder="Corrected value (for Correct)"
                        value={corrValues[d.id] ?? ''}
                        onChange={(e) => setCorrValues((p) => ({ ...p, [d.id]: e.target.value }))}
                        className="w-44 rounded border border-slate-300 px-2.5 py-1.5"
                      />
                      <button type="button" onClick={() => handleReview(d.id, 'CONFIRM_REPORT')} className="rounded bg-navy-800 px-2.5 py-1.5 text-white font-medium">Confirm Report</button>
                      <button type="button" onClick={() => handleReview(d.id, 'CORRECT')} className="rounded bg-teal-700 px-2.5 py-1.5 text-white font-medium">Append Correction</button>
                      <button type="button" onClick={() => handleReview(d.id, 'DISMISS')} className="rounded border border-slate-300 px-2.5 py-1.5 text-slate-700">Dismiss</button>
                      <button type="button" onClick={() => handleExplainAi(d.id)} className="inline-flex items-center gap-1 rounded border border-teal-300 bg-teal-50 px-2.5 py-1.5 text-teal-900">
                        <Sparkles className="h-3 w-3" /> Explain
                      </button>
                    </div>
                  )}

                  {(d.reviews ?? []).length > 0 && (
                    <div className="text-[11px] text-slate-500 border-t border-slate-100 pt-2">
                      <strong>Review History:</strong>{' '}
                      {d.reviews.map((rv: any) => `${rv.decision} (${rv.actor_role}: "${rv.reason}")`).join(' → ')}
                    </div>
                  )}
                </article>
              ))
            )}
          </section>
        </div>
      )}
    </div>
  )
}
