import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowLeft, Play } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { StatusChip } from '../components/StatusChip'

export function BedForecastPage() {
  const { auth, hasRole } = useAuth()
  const hospitalId = auth?.primary_hospital_id ?? 'hosp-spec-b'
  const [forecast, setForecast] = useState<any>(null)
  const [bedType, setBedType] = useState('ICU')
  const [targetDate, setTargetDate] = useState('2026-12-16')
  const [discharges, setDischarges] = useState('1')
  const [admissions, setAdmissions] = useState('3')
  const [emergencies, setEmergencies] = useState('3')
  const [isolation, setIsolation] = useState('0')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [running, setRunning] = useState(false)

  const canManage = hasRole('bed_manager', 'admin')

  const load = useCallback(async () => {
    setError('')
    try {
      const res = await apiRequest<{ items: any[] }>(`/api/v1/beds/forecasts?hospital_id=${hospitalId}`)
      setForecast(res.items[0] ?? null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load forecasts.')
    }
  }, [hospitalId])

  useEffect(() => {
    void load()
  }, [load])

  const handleRun = async () => {
    setRunning(true)
    setError('')
    try {
      const run = await apiRequest('/api/v1/beds/forecasts/run', {
        method: 'POST',
        body: JSON.stringify({ hospital_id: hospitalId, horizon_days: 7 }),
      })
      setForecast(run)
      setNotice('Reproducible 7-day forecast computed from live DB inventory & daily planning inputs.')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not run forecast.')
    } finally {
      setRunning(false)
    }
  }

  const handleSaveInput = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      await apiRequest('/api/v1/beds/demand-inputs', {
        method: 'POST',
        body: JSON.stringify({
          hospital_id: hospitalId,
          bed_type: bedType,
          target_date_iso: targetDate,
          expected_discharges: Number(discharges),
          planned_admissions: Number(admissions),
          expected_emergencies: Number(emergencies),
          expected_isolation: Number(isolation),
        }),
      })
      setNotice(`Saved demand input for ${bedType} on ${targetDate}. Re-run forecast to update projections.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save demand input.')
    }
  }

  const handleReviewRec = async (recId: string, decision: 'ACCEPTED' | 'OVERRIDDEN') => {
    try {
      await apiRequest(`/api/v1/beds/recommendations/${recId}/review`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          override_count: decision === 'OVERRIDDEN' ? 2 : null,
          review_reason: decision === 'ACCEPTED' ? 'Approved reservation hold' : 'Adjusted for staffing',
        }),
      })
      setNotice(`Recommendation ${decision}.`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Review failed.')
    }
  }

  const icuSeries = forecast?.results?.by_bed_type?.ICU ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/admin/beds" className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Live Bed Inventory
          </Link>
          <h1 className="mt-1 text-2xl font-bold text-navy-900">PS-002 Next-Day &amp; 7-Day Bed Demand Forecast</h1>
          <p className="text-sm text-slate-600">
            Shortages are displayed explicitly (never clamped). Illustrative synthetic planning projection.
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            disabled={running}
            onClick={handleRun}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
          >
            <Play className="h-4 w-4" aria-hidden="true" />
            {running ? 'Running...' : 'Run 7-Day Forecast'}
          </button>
        )}
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {hasRole('bed_manager') && (
        <form onSubmit={handleSaveInput} className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Daily Demand Planning Input</h2>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3 items-end">
            <div>
              <label htmlFor="f-type" className="block font-medium text-slate-600">Bed Type</label>
              <select id="f-type" value={bedType} onChange={(e) => setBedType(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5">
                {['GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY'].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="f-date" className="block font-medium text-slate-600">Date</label>
              <input id="f-date" type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5" />
            </div>
            <div>
              <label htmlFor="f-dis" className="block font-medium text-slate-600">Discharges</label>
              <input id="f-dis" type="number" min={0} value={discharges} onChange={(e) => setDischarges(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 tabular-nums" />
            </div>
            <div>
              <label htmlFor="f-adm" className="block font-medium text-slate-600">Planned Adm.</label>
              <input id="f-adm" type="number" min={0} value={admissions} onChange={(e) => setAdmissions(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 tabular-nums" />
            </div>
            <div>
              <label htmlFor="f-emg" className="block font-medium text-slate-600">Emergencies</label>
              <input id="f-emg" type="number" min={0} value={emergencies} onChange={(e) => setEmergencies(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 tabular-nums" />
            </div>
            <div>
              <label htmlFor="f-iso" className="block font-medium text-slate-600">Isolation</label>
              <input id="f-iso" type="number" min={0} value={isolation} onChange={(e) => setIsolation(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 tabular-nums" />
            </div>
            <button type="submit" className="rounded-lg bg-navy-800 px-3 py-1.5 text-white font-medium hover:bg-navy-700">Save Input</button>
          </div>
        </form>
      )}

      {!forecast ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No forecast run recorded yet. Click &ldquo;Run 7-Day Forecast&rdquo; to compute projections from current inventory and seeded planning inputs.
        </div>
      ) : (
        <>
          {/* 7-Day Outlook Matrix (PDF p. 14) */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-navy-900">7-Day Bed Demand Outlook</h2>
              <span className="text-xs text-slate-500">Method: {forecast.method_version}</span>
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
                <tr>
                  <th className="px-3 py-2">Date</th>
                  {Object.keys(forecast.results.by_bed_type).map((bt) => <th key={bt} className="px-3 py-2">{bt}</th>)}
                  <th className="px-3 py-2">Overall</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {forecast.results.daily_overall.map((day: any) => (
                  <tr key={day.target_date_iso}>
                    <td className="px-3 py-2.5 font-medium tabular-nums">{day.target_date_iso}</td>
                    {Object.keys(forecast.results.by_bed_type).map((bt) => (
                      <td key={bt} className="px-3 py-2.5"><StatusChip status={day.by_type[bt]} /></td>
                    ))}
                    <td className="px-3 py-2.5"><StatusChip status={day.overall_verdict} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          {/* Companion Active ML Ridge Comparison (explicitly separated from live balance) */}
          {forecast.results?.ml_ridge_comparison && (
            <section className="rounded-xl border border-blue-200 bg-[#EAF3FF]/60 p-4 text-xs space-y-1">
              <div className="font-bold text-[#123B75]">
                Companion ML Comparison — ICU Day 1 ({forecast.results.ml_ridge_comparison.model_id})
              </div>
              <div className="text-[#14243A]">
                Predicted next-day occupancy: <strong>{forecast.results.ml_ridge_comparison.predicted_next_day_occupancy} beds</strong>
                {' '}(raw linear demand: {forecast.results.ml_ridge_comparison.raw_predicted_demand}, unclamped shortage: {forecast.results.ml_ridge_comparison.projected_shortage_unclamped})
                {' '}• Artifact: <span className="font-mono">{forecast.results.ml_ridge_comparison.artifact_path}</span>
              </div>
              <div className="text-[10px] text-[#64748B]">{forecast.results.ml_ridge_comparison.note}</div>
            </section>
          )}

          {/* ICU Demand vs Capacity Chart */}
          {icuSeries.length > 0 && (
            <section className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-navy-900">ICU Projected Demand vs. Usable Capacity</h2>
              <div className="mt-3 h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={icuSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="target_date_iso" tick={{ fontSize: 11 }} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="usable_capacity" name="Usable Capacity" fill="#0d9488" />
                    <Bar dataKey="projected_demand" name="Projected Demand" fill="#0f2942" />
                    <Bar dataKey="shortage_beds" name="Shortage" fill="#be123c" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          {/* Recommendations & Causes */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <h2 className="text-sm font-semibold text-navy-900">Recommended Bed Reservations &amp; Shortage Causes</h2>
            <div className="space-y-3">
              {forecast.recommendations.map((rec: any) => (
                <div key={rec.id} className="rounded-lg border border-slate-200 p-3 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-navy-900">
                      {rec.bed_type} • {rec.target_date_iso} — Hold {rec.recommended_hold_count} bed(s)
                    </div>
                    <StatusChip status={rec.review_status} />
                  </div>
                  <p className="text-slate-700">{rec.rationale}</p>
                  <ul className="list-disc pl-5 text-slate-600">
                    {rec.actions.map((a: string, i: number) => <li key={i}>{a}</li>)}
                  </ul>
                  {hasRole('bed_manager') && rec.review_status === 'PENDING' && (
                    <div className="flex gap-2">
                      <button type="button" onClick={() => handleReviewRec(rec.id, 'ACCEPTED')} className="rounded bg-teal-700 px-3 py-1 text-white font-medium">Accept Hold</button>
                      <button type="button" onClick={() => handleReviewRec(rec.id, 'OVERRIDDEN')} className="rounded border border-slate-300 px-3 py-1 text-slate-700">Override</button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
