import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { StatusChip } from '../components/StatusChip'

export function DischargeWorklistPage() {
  const [items, setItems] = useState<any[]>([])
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const qs = new URLSearchParams()
      if (search.trim()) qs.set('search', search.trim())
      if (statusFilter !== 'ALL') qs.set('status', statusFilter)
      const res = await apiRequest<{ items: any[] }>(`/api/v1/discharge/worklist?${qs.toString()}`)
      setItems(res.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load discharge worklist.')
    } finally {
      setLoading(false)
    }
  }, [search, statusFilter])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">PS9 Discharge Readiness Worklist</h1>
        <p className="text-sm text-slate-600">
          Review pending investigations, clinician medication plans, and follow-up scheduling before final discharge.
        </p>
      </div>

      <div className="flex flex-wrap gap-3 items-center text-xs">
        <div className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 flex-1 min-w-[220px] max-w-md">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            aria-label="Search patient"
            placeholder="Search patient name or MRN..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full outline-none"
          />
        </div>
        <select
          aria-label="Discharge status filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2"
        >
          <option value="ALL">All statuses</option>
          <option value="IN_PROGRESS">In progress</option>
          <option value="ATTENTION">Attention needed</option>
          <option value="READY">Ready</option>
          <option value="FINALIZED">Finalized</option>
        </select>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}

      {loading ? (
        <p className="text-sm text-slate-500">Loading worklist...</p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No inpatient encounters match your hospital scope and filters.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map((item) => (
            <div key={item.encounter_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="font-semibold text-navy-900">{item.patient_name}</h2>
                  <div className="text-xs text-slate-500 tabular-nums">{item.mrn} • {item.ward_name} / {item.bed_code}</div>
                </div>
                <StatusChip status={item.readiness_status} label={item.readiness_status === 'ATTENTION' ? 'Attention needed' : item.readiness_status.replace(/_/g, ' ')} />
              </div>
              <div className="text-xs text-slate-600">
                <div>Attending: {item.attending_clinician}</div>
                <div>Expected discharge: {item.expected_discharge_date || 'TBD'}</div>
              </div>
              <div>
                <div className="flex justify-between text-xs font-medium text-slate-700 mb-1">
                  <span>Readiness Progress</span>
                  <span className="tabular-nums">{item.completed_areas} of {item.total_areas} complete</span>
                </div>
                <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className={`h-full ${item.completed_areas === 3 ? 'bg-emerald-600' : 'bg-teal-600'}`}
                    style={{ width: `${(item.completed_areas / item.total_areas) * 100}%` }}
                  />
                </div>
              </div>
              <Link
                to={`/admin/discharge/${item.encounter_id}`}
                className="block text-center rounded-lg bg-teal-700 px-3 py-2 text-xs font-semibold text-white hover:bg-teal-800"
              >
                {item.readiness_status === 'FINALIZED' ? 'View Discharge Summary' : 'Review'}
              </Link>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
