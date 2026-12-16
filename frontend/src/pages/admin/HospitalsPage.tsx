import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Building2, Plus, RefreshCw } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'

interface HospitalItem {
  id: string
  code: string
  name: string
  level: string
  address: string
  distance_km_from_rural: number
  has_emergency: boolean
  has_icu: boolean
  has_isolation: boolean
  departments: { id: string; code: string; name: string }[]
  wards: { id: string; code: string; name: string; bed_type: string }[]
}

export function HospitalsPage() {
  const [items, setItems] = useState<HospitalItem[]>([])
  const [showAdd, setShowAdd] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [form, setForm] = useState({
    code: '',
    name: '',
    level: 'DISTRICT',
    address: '',
    distance_km_from_rural: 10,
    has_emergency: true,
    has_icu: true,
    has_isolation: false,
  })

  const load = useCallback(async () => {
    try {
      const res = await apiRequest<{ items: HospitalItem[] }>('/api/v1/hospitals')
      setItems(res.items ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Unable to load hospitals.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const createHospital = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    setMsg(null)
    try {
      await apiRequest('/api/v1/hospitals', { method: 'POST', body: JSON.stringify(form) })
      setMsg('Hospital added to demo network.')
      setShowAdd(false)
      setForm({ code: '', name: '', level: 'DISTRICT', address: '', distance_km_from_rural: 10, has_emergency: true, has_icu: true, has_isolation: false })
      await load()
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Unable to add hospital.')
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <Building2 className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Hospital Network Management
          </h1>
          <p className="text-xs text-[#64748B]">Manage demonstration hospitals, capabilities, departments, and ward mappings used by PS-001/PS-002 matching.</p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <button type="button" onClick={() => setShowAdd((s) => !s)} className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3 py-1.5 text-xs font-semibold text-white">
            <Plus className="h-3.5 w-3.5" /> Add Hospital
          </button>
        </div>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      {showAdd && (
        <form onSubmit={createHospital} className="rounded-xl border border-blue-200 bg-white p-5 grid sm:grid-cols-3 gap-3 text-xs">
          <input required placeholder="Code (e.g. HOSP-D) *" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <input required placeholder="Hospital name *" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <select value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2">
            <option value="LOCAL">LOCAL</option>
            <option value="DISTRICT">DISTRICT</option>
            <option value="SPECIALIST">SPECIALIST</option>
          </select>
          <input required placeholder="Address *" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} className="rounded-lg border border-[#E2E8F0] px-3 py-2 sm:col-span-2" />
          <input type="number" step="0.5" min="0" placeholder="Distance (km)" value={form.distance_km_from_rural} onChange={(e) => setForm({ ...form, distance_km_from_rural: Number(e.target.value) })} className="rounded-lg border border-[#E2E8F0] px-3 py-2" />
          <div className="sm:col-span-2 flex flex-wrap gap-4 items-center">
            <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={form.has_emergency} onChange={(e) => setForm({ ...form, has_emergency: e.target.checked })} /> Emergency</label>
            <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={form.has_icu} onChange={(e) => setForm({ ...form, has_icu: e.target.checked })} /> ICU</label>
            <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={form.has_isolation} onChange={(e) => setForm({ ...form, has_isolation: e.target.checked })} /> Isolation</label>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="rounded-lg border border-[#E2E8F0] px-3 py-1.5 font-semibold">Cancel</button>
            <button type="submit" className="rounded-lg bg-[#1463DF] px-4 py-1.5 font-semibold text-white">Save</button>
          </div>
        </form>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        {items.map((h) => (
          <div key={h.id} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="font-bold text-sm text-[#14243A]">{h.name}</div>
                <div className="text-[11px] text-[#64748B]">{h.code} • {h.level} • {h.distance_km_from_rural} km from rural centre</div>
              </div>
              <span className="rounded bg-[#EAF3FF] px-2 py-0.5 text-[10px] font-semibold text-[#123B75]">Demo</span>
            </div>
            <div className="text-xs text-[#64748B]">{h.address}</div>
            <div className="flex flex-wrap gap-1.5 text-[10px] font-semibold">
              {h.has_emergency && <span className="rounded bg-[#FEF2F2] text-[#DC2626] border border-red-200 px-2 py-0.5">Emergency Dept</span>}
              {h.has_icu && <span className="rounded bg-[#EAF3FF] text-[#123B75] border border-blue-200 px-2 py-0.5">ICU</span>}
              {h.has_isolation && <span className="rounded bg-amber-50 text-amber-900 border border-amber-200 px-2 py-0.5">Isolation</span>}
            </div>
            <div className="text-[11px] text-[#334155]">
              <strong>Departments ({h.departments.length}):</strong> {h.departments.map((d) => d.code).join(', ') || 'None yet'}
            </div>
            <div className="text-[11px] text-[#64748B]">
              <strong>Wards ({h.wards.length}):</strong> {h.wards.map((w) => w.code).join(', ') || 'None yet'}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
