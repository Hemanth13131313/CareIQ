import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw, ScanSearch } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { StatusChip } from '../components/StatusChip'

type Section = 'dashboard' | 'patients' | 'ward-events' | 'procedures'

export function InfectionPage() {
  const { auth, hasRole } = useAuth()
  const hospitalId = auth?.primary_hospital_id ?? 'hosp-spec-b'
  const [section, setSection] = useState<Section>('dashboard')
  const [wardId, setWardId] = useState('')
  const [period, setPeriod] = useState('30d')
  const [category, setCategory] = useState('')
  const [severity, setSeverity] = useState('')
  const [search, setSearch] = useState('')
  const [dash, setDash] = useState<any>(null)
  const [patScan, setPatScan] = useState<any[]>([])
  const [wardEvents, setWardEvents] = useState<any[]>([])
  const [procedures, setProcedures] = useState<any[]>([])
  const [wards, setWards] = useState<any[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    apiRequest<{ items: any[] }>('/api/v1/hospitals')
      .then((res) => {
        const h = res.items.find((x) => x.id === hospitalId) ?? res.items.find((x) => x.id === 'hosp-spec-b')
        setWards(h?.wards ?? [])
      })
      .catch(() => {})
  }, [hospitalId])

  const load = useCallback(async () => {
    setError('')
    try {
      const qs = new URLSearchParams({ hospital_id: hospitalId, period })
      if (wardId) qs.set('ward_id', wardId)
      if (category) qs.set('category', category)
      if (severity) qs.set('severity', severity)
      if (search.trim()) qs.set('search', search.trim())
      const [d, p, w, pr] = await Promise.all([
        apiRequest(`/api/v1/infection/dashboard?${qs.toString()}`),
        apiRequest(`/api/v1/infection/patients?hospital_id=${hospitalId}${wardId ? `&ward_id=${wardId}` : ''}`),
        apiRequest(`/api/v1/infection/ward-events?hospital_id=${hospitalId}${wardId ? `&ward_id=${wardId}` : ''}${category ? `&category=${category}` : ''}`),
        apiRequest(`/api/v1/infection/procedures?hospital_id=${hospitalId}${wardId ? `&ward_id=${wardId}` : ''}`),
      ])
      setDash(d)
      setPatScan(p.items)
      setWardEvents(w.items)
      setProcedures(pr.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load surveillance data.')
    }
  }, [hospitalId, wardId, period, category, severity, search])

  useEffect(() => {
    void load()
  }, [load])

  const runDetect = async () => {
    setError('')
    try {
      const res = await apiRequest(`/api/v1/infection/detect?hospital_id=${hospitalId}`, { method: 'POST' })
      setNotice(`Cluster detection complete (${res.cluster_count} cluster(s) tracked; reruns are idempotent).`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Detection failed.')
    }
  }

  const reviewPatient = async (patientId: string) => {
    try {
      await apiRequest(`/api/v1/infection/patients/${patientId}/review`, {
        method: 'POST',
        body: JSON.stringify({ decision: 'CONTINUE_MONITORING', notes: 'Reviewed in PS10 patient scan panel.' }),
      })
      setNotice('Patient marked reviewed.')
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Review failed.')
    }
  }

  const reviewProc = async (procId: string, status: 'REVIEWED' | 'NEEDS_INVESTIGATION') => {
    try {
      await apiRequest(`/api/v1/infection/procedures/${procId}/review`, {
        method: 'POST',
        body: JSON.stringify({ review_status: status, notes: `Updated to ${status}` }),
      })
      setNotice('Procedure review saved.')
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Procedure review failed.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">PS10 Infection Control Surveillance</h1>
          <p className="text-sm text-slate-600">
            Alerts flag potential unusual patterns for human review — never confirmed outbreaks.
          </p>
        </div>
        {hasRole('infection_reviewer', 'admin') && (
          <button
            type="button"
            onClick={runDetect}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800"
          >
            <ScanSearch className="h-4 w-4" aria-hidden="true" />
            Run Cluster Detector
          </button>
        )}
      </div>

      {/* Section Nav (PDF p. 34: Dashboard -> Patients -> Ward Events -> Procedures) */}
      <nav aria-label="Surveillance sections" className="flex flex-wrap gap-2">
        {([
          ['dashboard', 'Dashboard'],
          ['patients', 'Patients'],
          ['ward-events', 'Ward Events'],
          ['procedures', 'Procedures'],
        ] as [Section, string][]).map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setSection(id)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold border ${section === id ? 'bg-navy-800 text-white border-navy-800' : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'}`}
          >
            {label}
          </button>
        ))}
      </nav>

      {/* Visible Filters */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-slate-200 bg-white p-3 text-xs">
        <select aria-label="Ward filter" value={wardId} onChange={(e) => setWardId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
          <option value="">All wards</option>
          {wards.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
        </select>
        <select aria-label="Time period filter" value={period} onChange={(e) => setPeriod(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
          <option value="today">Today</option>
          <option value="7d">7 days</option>
          <option value="30d">30 days</option>
          <option value="all">All dates</option>
        </select>
        <select aria-label="Infection category filter" value={category} onChange={(e) => setCategory(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
          <option value="">All categories</option>
          {['FEVER_CLUSTER','RESPIRATORY','WOUND_SSI','GI_DIARRHEA','URINARY_CAUTI','BLOODSTREAM_CLABSI','OTHER'].map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select aria-label="Severity filter" value={severity} onChange={(e) => setSeverity(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5">
          <option value="">All severities</option>
          {['LOW','MODERATE','HIGH','URGENT'].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <input aria-label="Search event or patient" placeholder="Search keyword..." value={search} onChange={(e) => setSearch(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5" />
        <button type="button" onClick={() => void load()} className="ml-auto inline-flex items-center gap-1 rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-50">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {section === 'dashboard' && dash && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              ['Patients needing review', dash.cards.patients_needing_review],
              ['Unusual ward events', dash.cards.unusual_ward_events],
              ['Procedures needing attention', dash.cards.procedures_needing_attention],
              ['Open investigations', dash.cards.open_investigations],
            ].map(([label, val]) => (
              <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                <div className="text-xs text-slate-600">{label}</div>
                <div className="mt-2 text-3xl font-bold tabular-nums text-navy-900">{val}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-navy-900">Infection-Related Events Trend</h2>
              <div className="mt-3 h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={dash.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="count" stroke="#0d9488" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-navy-900">Ward Comparison</h2>
              <div className="mt-3 h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dash.ward_comparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="ward_name" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="event_count" fill="#0f2942" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <h2 className="text-sm font-semibold text-navy-900">Cluster Alerts &amp; Investigations</h2>
            {dash.alerts.length === 0 ? (
              <p className="text-xs text-slate-600">No unusual infection patterns need review for this selection.</p>
            ) : (
              dash.alerts.map((a: any) => (
                <div key={a.id} className="rounded-lg border border-amber-200 bg-amber-50/40 p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusChip status={a.priority} />
                      <StatusChip status={a.status} />
                      <span className="font-semibold text-navy-900">Unusual infection pattern detected — {a.ward_name} ({a.category})</span>
                    </div>
                    <p className="text-slate-700">{a.why_flagged}</p>
                  </div>
                  <Link to={`/admin/infection/clusters/${a.id}`} className="rounded-lg bg-navy-800 px-3 py-1.5 text-white font-semibold">Open Investigation</Link>
                </div>
              ))
            )}
          </section>
        </div>
      )}

      {section === 'patients' && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Patient Record Scan</h2>
          {patScan.length === 0 ? (
            <p className="text-slate-600">No patient records match the selected filters.</p>
          ) : (
            patScan.map((p) => (
              <div key={p.patient_id} className="rounded-lg border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="font-semibold text-navy-900">{p.patient_name} ({p.mrn}) • {p.ward_name}</div>
                  <div className="text-slate-600">{p.reason_label} • {p.related_patient_count} related patient(s) in same ward</div>
                  {p.reviewed_at_utc && (
                    <div className="text-emerald-800 mt-0.5">
                      Reviewed on {new Date(p.reviewed_at_utc).toLocaleDateString()}
                      {p.reviewed_by_name ? ` by ${p.reviewed_by_name}` : ''}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <StatusChip status={p.review_status} />
                  {hasRole('infection_reviewer', 'receiving_clinician') && p.review_status !== 'REVIEWED' && (
                    <button type="button" onClick={() => reviewPatient(p.patient_id)} className="rounded bg-teal-700 px-2.5 py-1 text-white font-medium">Mark Reviewed</button>
                  )}
                </div>
              </div>
            ))
          )}
        </section>
      )}

      {section === 'ward-events' && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Ward Events Timeline</h2>
          {wardEvents.length === 0 ? (
            <p className="text-slate-600">No relevant ward events found for this period.</p>
          ) : (
            wardEvents.map((e) => (
              <div key={e.id} className={`rounded-lg border p-3 flex flex-wrap items-start justify-between gap-2 ${e.review_status === 'NEEDS_REVIEW' ? 'border-amber-300 bg-amber-50/40' : 'border-slate-200'}`}>
                <div>
                  <div className="font-semibold text-navy-900">{e.ward_name} • {e.patient_name} — {e.category}</div>
                  <div className="text-slate-700">{e.summary}</div>
                  <div className="text-slate-500 tabular-nums mt-0.5">{new Date(e.occurred_at_utc).toLocaleString()}</div>
                </div>
                <div className="flex gap-1.5">
                  <StatusChip status={e.severity} />
                  <StatusChip status={e.review_status === 'NEEDS_REVIEW' ? 'REVIEW_NEEDED' : 'REVIEWED'} label={e.unusual_label} />
                </div>
              </div>
            ))
          )}
        </section>
      )}

      {section === 'procedures' && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Procedures Review</h2>
          {procedures.length === 0 ? (
            <p className="text-slate-600">No procedures match the selected filters.</p>
          ) : (
            procedures.map((pr) => (
              <div key={pr.id} className="rounded-lg border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-navy-900">{pr.procedure_name} ({pr.procedure_category})</div>
                  <div className="text-slate-600">{pr.patient_name} • {pr.ward_name} • {new Date(pr.performed_at_utc).toLocaleString()}</div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusChip status={pr.review_status} />
                  {hasRole('infection_reviewer') && (
                    <>
                      <button type="button" onClick={() => reviewProc(pr.id, 'REVIEWED')} className="rounded bg-teal-700 px-2.5 py-1 text-white">Mark Reviewed</button>
                      <button type="button" onClick={() => reviewProc(pr.id, 'NEEDS_INVESTIGATION')} className="rounded border border-amber-400 px-2.5 py-1 text-amber-900">Needs Investigation</button>
                    </>
                  )}
                </div>
              </div>
            ))
          )}
        </section>
      )}
    </div>
  )
}
