import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, ShieldCheck } from 'lucide-react'
import { apiRequest } from '../../api/client'

interface AuditRow {
  id: string
  actor_id: string | null
  actor_role: string | null
  entity_type: string
  entity_id: string
  event_type: string
  on_behalf_of_clinician: string | null
  reason: string | null
  created_at_utc: string
}

export function AuditLogsPage() {
  const [rows, setRows] = useState<AuditRow[]>([])
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await apiRequest<{ events?: AuditRow[]; items?: AuditRow[] }>('/api/v1/audit?limit=150')
      setRows(res.events ?? res.items ?? [])
    } catch {
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Append-Only Audit Logs
          </h1>
          <p className="text-xs text-[#64748B]">
            Immutable database log (protected by SQLite UPDATE/DELETE abort triggers) distinguishing admin data entry from recorded clinicians.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
            <tr>
              <th className="px-4 py-3 font-semibold">Timestamp</th>
              <th className="px-4 py-3 font-semibold">Event</th>
              <th className="px-4 py-3 font-semibold">Entity</th>
              <th className="px-4 py-3 font-semibold">Actor / Clinician Context</th>
              <th className="px-4 py-3 font-semibold">Reason</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {loading ? (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-[#64748B]">Loading audit trail...</td></tr>
            ) : rows.length === 0 ? (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-[#64748B]">No audit events found.</td></tr>
            ) : (
              rows.map((r) => (
                <tr key={r.id} className="hover:bg-[#F5F8FC]">
                  <td className="px-4 py-2.5 text-[11px] tabular-nums whitespace-nowrap text-[#64748B]">
                    {new Date(r.created_at_utc).toLocaleString()}
                  </td>
                  <td className="px-4 py-2.5 font-semibold text-[#123B75]">{r.event_type}</td>
                  <td className="px-4 py-2.5 text-[11px]">{r.entity_type}: <span className="tabular-nums text-[#64748B]">{r.entity_id.slice(0, 18)}</span></td>
                  <td className="px-4 py-2.5 text-[11px]">
                    <div>{r.actor_id ?? 'public'} ({r.actor_role ?? 'unauth'})</div>
                    {r.on_behalf_of_clinician && (
                      <div className="text-[#1463DF] font-medium">On behalf of: {r.on_behalf_of_clinician}</div>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-[11px] text-[#64748B] max-w-xs truncate">{r.reason ?? '—'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
