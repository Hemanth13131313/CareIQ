import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Sparkles } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { ProvenanceBadge, StatusChip } from '../components/StatusChip'

export function InfectionClusterPage() {
  const { clusterId } = useParams()
  const { hasRole } = useAuth()
  const [cluster, setCluster] = useState<any>(null)
  const [decision, setDecision] = useState('MONITOR')
  const [notes, setNotes] = useState('')
  const [actionsText, setActionsText] = useState('Hand hygiene audit, IV site inspection')
  const [nextReview, setNextReview] = useState('2026-12-17')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    if (!clusterId) return
    setError('')
    try {
      const c = await apiRequest(`/api/v1/infection/clusters/${clusterId}`)
      setCluster(c)
      if (c.next_review_date_iso) setNextReview(c.next_review_date_iso)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load cluster investigation.')
    }
  }, [clusterId])

  useEffect(() => {
    void load()
  }, [load])

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    if (!clusterId) return
    setError('')
    try {
      const res = await apiRequest(`/api/v1/infection/clusters/${clusterId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          notes,
          actions: actionsText.split(',').map((s) => s.trim()).filter(Boolean),
          next_review_date_iso: nextReview,
        }),
      })
      setCluster(res)
      setNotes('')
      setNotice('Investigation findings and next review date saved.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Save failed.')
    }
  }

  const handleAiSummary = async () => {
    if (!clusterId) return
    try {
      const job = await apiRequest('/api/v1/ai/tasks', {
        method: 'POST',
        body: JSON.stringify({ task_type: 'SUMMARIZE_CLUSTER', entity_id: clusterId }),
      })
      setNotice(`Evidence summary drafted (${job.mode}).`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Summary failed.')
    }
  }

  if (!cluster) {
    return error ? <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div> : <div className="text-sm text-slate-500">Loading cluster...</div>
  }

  return (
    <div className="space-y-6">
      <div>
        <Link to="/admin/infection" className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Surveillance Dashboard
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-bold text-navy-900">
            Unusual infection pattern detected — {cluster.ward_name} ({cluster.category})
          </h1>
          <StatusChip status={cluster.priority} />
          <StatusChip status={cluster.status} />
        </div>
        <p className="mt-1 text-xs text-slate-600">{cluster.why_flagged}</p>
        <p className="mt-0.5 text-xs font-medium text-amber-800">
          {cluster.common_details?.note}
        </p>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-navy-900">Related Cases Timeline ({cluster.distinct_patient_count} patients)</h2>
            <button type="button" onClick={handleAiSummary} className="inline-flex items-center gap-1 rounded border border-teal-300 bg-teal-50 px-2.5 py-1 text-teal-900 font-medium">
              <Sparkles className="h-3 w-3" /> Summarize Evidence
            </button>
          </div>
          {cluster.ai_summary && (
            <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3 space-y-1">
              <ProvenanceBadge mode={cluster.ai_summary.mode} />
              <p className="text-slate-700">{cluster.ai_summary.summary}</p>
            </div>
          )}
          <div className="space-y-2">
            {cluster.members.map((m: any) => (
              <div key={m.event_id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-center justify-between">
                  <Link to={`/admin/patients/${m.patient_id}`} className="font-semibold text-teal-700 hover:underline">
                    {m.patient_name} ({m.patient_mrn})
                  </Link>
                  <StatusChip status={m.severity} />
                </div>
                <div className="text-slate-700 mt-1">{m.summary}</div>
                <div className="text-slate-500 tabular-nums mt-0.5">{new Date(m.occurred_at_utc).toLocaleString()}</div>
                {m.procedure && (
                  <div className="mt-1 text-amber-900 font-medium">
                    Linked Procedure: {m.procedure.name} ({m.procedure.category})
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Investigation Decision &amp; Summary</h2>
          {hasRole('infection_reviewer') ? (
            <form onSubmit={handleSave} className="space-y-3">
              <div>
                <label htmlFor="clu-dec" className="block font-medium text-slate-700">Decision</label>
                <select id="clu-dec" value={decision} onChange={(e) => setDecision(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5">
                  <option value="MONITOR">Monitor</option>
                  <option value="INVESTIGATE_FURTHER">Investigate further</option>
                  <option value="URGENT_REVIEW">Urgent review</option>
                  <option value="RESOLVE">Resolve</option>
                </select>
              </div>
              <div>
                <label htmlFor="clu-notes" className="block font-medium text-slate-700">Findings &amp; Action Notes *</label>
                <textarea id="clu-notes" required minLength={4} rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5" placeholder="Record what was checked and next steps..." />
              </div>
              <div>
                <label htmlFor="clu-actions" className="block font-medium text-slate-700">Actions Taken (comma-separated)</label>
                <input id="clu-actions" value={actionsText} onChange={(e) => setActionsText(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5" />
              </div>
              <div>
                <label htmlFor="clu-next" className="block font-medium text-slate-700">Next Review Date</label>
                <input id="clu-next" type="date" value={nextReview} onChange={(e) => setNextReview(e.target.value)} className="mt-1 rounded border border-slate-300 px-2.5 py-1.5" />
              </div>
              <button type="submit" className="rounded-lg bg-teal-700 px-4 py-2 text-white font-semibold hover:bg-teal-800">Save Investigation</button>
            </form>
          ) : (
            <p className="text-slate-500">Only users with the <code>infection_reviewer</code> role can record investigation decisions.</p>
          )}

          <div className="border-t border-slate-200 pt-3 space-y-2">
            <h3 className="font-semibold text-navy-900">Recorded Review History ({cluster.reviews.length})</h3>
            {cluster.reviews.map((rv: any) => (
              <div key={rv.id} className="rounded border border-slate-200 p-2.5 space-y-0.5">
                <div className="flex justify-between">
                  <StatusChip status={rv.decision === 'RESOLVE' ? 'RESOLVED' : rv.decision} />
                  <span className="text-slate-500 tabular-nums">{new Date(rv.created_at_utc).toLocaleString()}</span>
                </div>
                <p className="text-slate-700 mt-1">{rv.notes}</p>
                <div className="text-slate-500">By {rv.actor_name} • Actions: {rv.actions.join(', ') || 'None'}</div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
