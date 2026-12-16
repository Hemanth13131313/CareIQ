import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ApiError, apiRequest } from '../api/client'

export function ReportsPage() {
  const [refDash, setRefDash] = useState<any>(null)
  const [audit, setAudit] = useState<any[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([
      apiRequest('/api/v1/dashboard/referrals'),
      apiRequest('/api/v1/audit?page=1&page_size=40'),
    ])
      .then(([r, a]) => {
        setRefDash(r)
        setAudit(a.items)
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Unable to load reports.'))
  }, [])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Analytics &amp; Append-Only Audit Log</h1>
        <p className="text-sm text-slate-600">
          Metrics computed strictly from recorded synthetic database events.
        </p>
      </div>

      {error && <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</div>}

      {refDash && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2">
            <h2 className="text-sm font-semibold text-navy-900">Referral Delay Tracking (Demo Data)</h2>
            <div className="text-xs text-slate-600">
              Avg Sent → Accepted:{' '}
              <strong className="tabular-nums text-navy-900">
                {refDash.delay_tracking.avg_sent_to_accept_minutes !== null
                  ? `${refDash.delay_tracking.avg_sent_to_accept_minutes} min`
                  : 'Insufficient samples'}
              </strong>
            </div>
            <div className="text-xs text-slate-600">
              Avg Accepted → Arrived:{' '}
              <strong className="tabular-nums text-navy-900">
                {refDash.delay_tracking.avg_accept_to_arrive_minutes !== null
                  ? `${refDash.delay_tracking.avg_accept_to_arrive_minutes} min`
                  : 'Insufficient samples'}
              </strong>
            </div>
            <p className="text-[11px] text-slate-500 pt-2">{refDash.delay_tracking.note}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-navy-900">Referrals by Priority</h2>
            <div className="mt-2 h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={refDash.by_priority}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="priority" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0d9488" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-navy-900">Referrals by State</h2>
            <div className="mt-2 h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={refDash.by_state}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="state" tick={{ fontSize: 9 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0f2942" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white overflow-x-auto shadow-xs">
        <div className="px-5 py-4 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-navy-900">Append-Only Audit Events (Latest 40)</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">UTC Time</th>
              <th className="px-4 py-2.5">Event</th>
              <th className="px-4 py-2.5">Entity</th>
              <th className="px-4 py-2.5">Role</th>
              <th className="px-4 py-2.5">Reason</th>
              <th className="px-4 py-2.5">Request ID</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {audit.map((a) => (
              <tr key={a.id}>
                <td className="px-4 py-2 tabular-nums whitespace-nowrap text-slate-500">{new Date(a.created_at_utc).toLocaleString()}</td>
                <td className="px-4 py-2 font-semibold text-navy-900">{a.event_type}</td>
                <td className="px-4 py-2 font-mono text-[11px]">{a.entity_type}:{a.entity_id.slice(0, 14)}</td>
                <td className="px-4 py-2">{a.actor_role ?? 'system'}</td>
                <td className="px-4 py-2 text-slate-600 max-w-xs truncate">{a.reason ?? '—'}</td>
                <td className="px-4 py-2 font-mono text-[10px] text-slate-400">{a.request_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
