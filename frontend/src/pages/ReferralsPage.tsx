import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertOctagon, Plus } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { StatusChip } from '../components/StatusChip'

export function ReferralsPage() {
  const { hasRole, pendingOfflineDraftCount } = useAuth()
  const [items, setItems] = useState<any[]>([])
  const [direction, setDirection] = useState<'all' | 'sent' | 'received'>('all')
  const [stateFilter, setStateFilter] = useState('')
  const [emergencyOnly, setEmergencyOnly] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const qs = new URLSearchParams({ direction })
      if (stateFilter) qs.set('state', stateFilter)
      if (emergencyOnly) qs.set('emergency_only', 'true')
      const res = await apiRequest<{ items: any[] }>(`/api/v1/referrals?${qs.toString()}`)
      setItems(res.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to fetch referrals.')
    } finally {
      setLoading(false)
    }
  }, [direction, stateFilter, emergencyOnly])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">PS-001 Smart Referrals &amp; Transfers</h1>
          <p className="text-sm text-slate-600">
            Emergency-escalated cases appear at the top of the queue. Distance is ranked strictly after capability and live bed availability.
          </p>
        </div>
        <div className="flex gap-2">
          {pendingOfflineDraftCount > 0 && (
            <Link
              to="/admin/referrals/new"
              className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900"
            >
              Offline Queue ({pendingOfflineDraftCount})
            </Link>
          )}
          {hasRole('sending_clinician') && (
            <Link
              to="/admin/referrals/new"
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Create New Referral
            </Link>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 text-xs">
        <div className="flex rounded-lg border border-slate-300 overflow-hidden">
          {(['all', 'sent', 'received'] as const).map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDirection(d)}
              className={`px-3 py-1.5 font-medium capitalize ${
                direction === d ? 'bg-navy-800 text-white' : 'bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              {d}
            </button>
          ))}
        </div>
        <select
          aria-label="Filter by state"
          value={stateFilter}
          onChange={(e) => setStateFilter(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5"
        >
          <option value="">All states</option>
          {['DRAFT','REVIEWED','SENT','NEEDS_INFO','ACCEPTED','TRANSFER_STARTED','ARRIVED','TREATMENT_COMPLETE','COUNTER_REFERRAL_SENT','CLOSED','REJECTED','CANCELLED'].map((s) => (
            <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
          ))}
        </select>
        <label className="flex items-center gap-1.5 font-medium text-rose-800">
          <input
            type="checkbox"
            checked={emergencyOnly}
            onChange={(e) => setEmergencyOnly(e.target.checked)}
          />
          Emergency queue only
        </label>
        <button type="button" onClick={() => void load()} className="ml-auto rounded border border-slate-300 px-3 py-1.5 hover:bg-slate-50">
          Refresh
        </button>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}

      <div className="rounded-xl border border-slate-200 bg-white overflow-x-auto shadow-xs">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-600">
            <tr>
              <th className="px-4 py-3">Code</th>
              <th className="px-4 py-3">Patient</th>
              <th className="px-4 py-3">Department / Bed</th>
              <th className="px-4 py-3">Priority</th>
              <th className="px-4 py-3">Route</th>
              <th className="px-4 py-3">State</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">Loading referrals...</td></tr>
            ) : items.length === 0 ? (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">No referrals match your current filters and hospital scope.</td></tr>
            ) : (
              items.map((r) => (
                <tr key={r.id} className={r.is_emergency_escalated ? 'bg-rose-50/40' : 'hover:bg-slate-50'}>
                  <td className="px-4 py-3 font-mono text-xs tabular-nums">
                    <div className="flex items-center gap-1.5">
                      {r.is_emergency_escalated && (
                        <AlertOctagon className="h-4 w-4 text-rose-700 shrink-0" aria-label="Emergency escalated" />
                      )}
                      <span>{r.referral_code}</span>
                    </div>
                  </td>
                  <td className="px-4 py-3 font-medium text-navy-900">
                    {r.patient_name}
                    <div className="text-[11px] text-slate-500 tabular-nums">{r.patient_mrn}</div>
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {r.required_department_code} • {r.required_bed_type}
                  </td>
                  <td className="px-4 py-3">
                    <StatusChip status={r.priority_final ?? r.priority_suggested ?? 'MODERATE'} />
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-700">
                    {r.sending_hospital_name} → <strong>{r.receiving_hospital_name ?? 'Pending match'}</strong>
                  </td>
                  <td className="px-4 py-3"><StatusChip status={r.state} /></td>
                  <td className="px-4 py-3">
                    <Link to={`/admin/referrals/${r.id}`} className="text-teal-700 font-semibold text-xs hover:underline">
                      Open
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
