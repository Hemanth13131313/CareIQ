import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeftRight, CalendarClock, Sparkles } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { StatusChip } from '../components/StatusChip'

export function BedsPage() {
  const { auth, hasRole } = useAuth()
  const [hospitalId, setHospitalId] = useState(auth?.primary_hospital_id ?? '')
  const [summary, setSummary] = useState<any>(null)
  const [beds, setBeds] = useState<any[]>([])
  const [history, setHistory] = useState<any[]>([])
  const [typeFilter, setTypeFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [fromBedId, setFromBedId] = useState('')
  const [toBedId, setToBedId] = useState('')
  const [moveReason, setMoveReason] = useState('Step-down transfer')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const isBedMgr = hasRole('bed_manager')

  const load = useCallback(async () => {
    if (!hospitalId) return
    setError('')
    try {
      const qs = new URLSearchParams({ hospital_id: hospitalId })
      if (typeFilter) qs.set('bed_type', typeFilter)
      if (statusFilter) qs.set('status', statusFilter)
      const [s, b, h] = await Promise.all([
        apiRequest(`/api/v1/beds/summary?hospital_id=${hospitalId}`),
        apiRequest(`/api/v1/beds?${qs.toString()}`),
        apiRequest(`/api/v1/beds/history?hospital_id=${hospitalId}&bed_type=ICU&days=14`),
      ])
      setSummary(s)
      setBeds(b.items)
      setHistory(h.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load bed inventory.')
    }
  }, [hospitalId, typeFilter, statusFilter])

  useEffect(() => {
    void load()
  }, [load])

  const markCleaned = async (bedId: string) => {
    setError('')
    try {
      await apiRequest(`/api/v1/beds/${bedId}/mark-cleaned`, { method: 'POST' })
      setNotice('Bed marked cleaned and AVAILABLE.')
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not mark bed cleaned.')
    }
  }

  const expireStale = async () => {
    setError('')
    try {
      const res = await apiRequest(`/api/v1/beds/expire-stale?hospital_id=${hospitalId}`, { method: 'POST' })
      setNotice(`Expired ${res.expired_count} overdue reservation(s).`)
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not expire reservations.')
    }
  }

  const handleMove = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    try {
      const res = await apiRequest('/api/v1/beds/move', {
        method: 'POST',
        body: JSON.stringify({ from_bed_id: fromBedId, to_bed_id: toBedId, reason: moveReason }),
      })
      setNotice(`Moved patient: ${res.from_bed} → CLEANING, ${res.to_bed} → OCCUPIED.`)
      setFromBedId('')
      setToBedId('')
      await load()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Bed move failed.')
    }
  }

  const occupiedBeds = beds.filter((b) => b.status === 'OCCUPIED' && b.current_encounter_id)
  const availableBeds = beds.filter((b) => b.status === 'AVAILABLE')

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">PS-002 Live Bed Inventory</h1>
          <p className="text-sm text-slate-600">
            Authoritative DB-derived counts by type and ward. Cleaning and maintenance beds are excluded from allocation.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {(auth?.hospital_ids?.length ?? 0) > 1 && (
            <select
              aria-label="Select hospital"
              value={hospitalId}
              onChange={(e) => setHospitalId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
            >
              {auth?.hospital_ids.map((hid) => (
                <option key={hid} value={hid}>{hid}</option>
              ))}
            </select>
          )}
          {isBedMgr && (
            <button type="button" onClick={expireStale} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50">
              Release Expired Holds
            </button>
          )}
          <Link
            to="/admin/beds/forecast"
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
          >
            <CalendarClock className="h-4 w-4" aria-hidden="true" />
            7-Day Demand Forecast
          </Link>
        </div>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}
      {notice && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">{notice}</div>}

      {summary && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {[
              ['Total Beds', summary.totals.total, 'text-navy-900'],
              ['Available', summary.totals.AVAILABLE, 'text-emerald-700'],
              ['Occupied', summary.totals.OCCUPIED, 'text-sky-800'],
              ['Reserved', summary.totals.RESERVED, 'text-indigo-700'],
              ['Cleaning', summary.totals.CLEANING, 'text-amber-700'],
              ['Maintenance', summary.totals.MAINTENANCE, 'text-slate-600'],
            ].map(([label, val, cls]) => (
              <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
                <div className="text-xs text-slate-500">{label}</div>
                <div className={`mt-1 text-2xl font-bold tabular-nums ${cls}`}>{val}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            {/* Capacity by Bed Type */}
            <section className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-navy-900">Capacity by Bed Type</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Type</th>
                      <th className="px-3 py-2">Total</th>
                      <th className="px-3 py-2">Avail</th>
                      <th className="px-3 py-2">Occ</th>
                      <th className="px-3 py-2">Res</th>
                      <th className="px-3 py-2">Clean</th>
                      <th className="px-3 py-2">Protected</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 tabular-nums">
                    {Object.entries(summary.by_type).map(([bt, row]: [string, any]) => (
                      <tr key={bt}>
                        <td className="px-3 py-2 font-semibold text-navy-900">{bt}</td>
                        <td className="px-3 py-2">{row.total}</td>
                        <td className="px-3 py-2 font-semibold text-emerald-700">{row.AVAILABLE}</td>
                        <td className="px-3 py-2">{row.OCCUPIED}</td>
                        <td className="px-3 py-2">{row.RESERVED}</td>
                        <td className="px-3 py-2">{row.CLEANING}</td>
                        <td className="px-3 py-2">{row.protected_available}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* 14-day ICU Occupancy History Chart */}
            <section className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="text-sm font-semibold text-navy-900">14-Day ICU Occupancy History (Synthetic)</h2>
              {history.length === 0 ? (
                <p className="mt-6 text-xs text-slate-500">No historical capacity snapshots recorded for this hospital.</p>
              ) : (
                <div className="mt-3 h-52 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={history}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="snapshot_date_iso" tick={{ fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="occupied" name="Occupied" stroke="#0f2942" strokeWidth={2} />
                      <Line type="monotone" dataKey="available" name="Available" stroke="#0d9488" strokeWidth={2} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>
          </div>
        </>
      )}

      {/* Bed Movement Panel */}
      {isBedMgr && occupiedBeds.length > 0 && availableBeds.length > 0 && (
        <form onSubmit={handleMove} className="rounded-xl border border-slate-200 bg-white p-4 flex flex-wrap items-end gap-3 text-xs">
          <div className="font-semibold text-navy-900 flex items-center gap-1.5 w-full">
            <ArrowLeftRight className="h-4 w-4 text-teal-700" /> Atomic Patient Bed Move (Source → CLEANING, Dest → OCCUPIED)
          </div>
          <div>
            <label htmlFor="move-from" className="block text-slate-600">From (Occupied)</label>
            <select id="move-from" required value={fromBedId} onChange={(e) => setFromBedId(e.target.value)} className="mt-1 rounded border border-slate-300 px-2 py-1.5">
              <option value="">— Select —</option>
              {occupiedBeds.map((b) => <option key={b.id} value={b.id}>{b.bed_code} ({b.bed_type})</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="move-to" className="block text-slate-600">To (Available)</label>
            <select id="move-to" required value={toBedId} onChange={(e) => setToBedId(e.target.value)} className="mt-1 rounded border border-slate-300 px-2 py-1.5">
              <option value="">— Select —</option>
              {availableBeds.map((b) => <option key={b.id} value={b.id}>{b.bed_code} ({b.bed_type})</option>)}
            </select>
          </div>
          <div className="flex-1 min-w-[160px]">
            <label htmlFor="move-reason" className="block text-slate-600">Reason</label>
            <input id="move-reason" value={moveReason} onChange={(e) => setMoveReason(e.target.value)} required className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5" />
          </div>
          <button type="submit" className="rounded-lg bg-navy-800 px-3 py-1.5 text-white font-medium hover:bg-navy-700">Move Patient</button>
        </form>
      )}

      {/* Bed Grid Filter */}
      <div className="flex flex-wrap gap-3 text-xs">
        <select aria-label="Filter bed type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
          <option value="">All bed types</option>
          {['GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY'].map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        <select aria-label="Filter bed status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
          <option value="">All statuses</option>
          {['AVAILABLE','OCCUPIED','RESERVED','CLEANING','MAINTENANCE'].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        {beds.slice(0, 60).map((b) => (
          <div key={b.id} className="rounded-lg border border-slate-200 bg-white p-3 space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-navy-900 tabular-nums">{b.bed_code}</span>
              <StatusChip status={b.status} />
            </div>
            <div className="text-slate-500">{b.ward_name} • {b.bed_type}</div>
            {(b.is_protected_emergency || b.is_protected_isolation) && (
              <div className="text-[11px] font-medium text-amber-800">
                Protected: {b.is_protected_emergency ? 'Emergency' : 'Isolation'}
              </div>
            )}
            {b.expected_ready_at_utc && (
              <div className="text-[11px] text-amber-800 tabular-nums">
                Expected ready: {new Date(b.expected_ready_at_utc).toLocaleTimeString()}
              </div>
            )}
            {isBedMgr && b.status === 'CLEANING' && (
              <button
                type="button"
                onClick={() => markCleaned(b.id)}
                className="mt-1 w-full rounded bg-teal-700 px-2 py-1 text-white font-medium hover:bg-teal-800"
              >
                <Sparkles className="inline h-3 w-3 mr-1" /> Mark Cleaned &amp; Ready
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
