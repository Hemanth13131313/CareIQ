import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck, Siren } from 'lucide-react'
import { apiRequest } from '../../api/client'

interface Notif {
  id: string
  category: string
  severity: string
  title: string
  message: string
  action_url: string | null
  is_read: boolean
  created_at_utc: string
}

export function NotificationsPage() {
  const navigate = useNavigate()
  const [items, setItems] = useState<Notif[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [unreadOnly, setUnreadOnly] = useState(false)

  const load = useCallback(async () => {
    const res = await apiRequest<{ items: Notif[]; unread_count: number }>(
      `/api/v1/notifications?unread_only=${unreadOnly ? 'true' : 'false'}&limit=100`,
    )
    setItems(res.items ?? [])
    setUnreadCount(res.unread_count ?? 0)
  }, [unreadOnly])

  useEffect(() => {
    void load()
  }, [load])

  const markRead = async (n: Notif) => {
    await apiRequest(`/api/v1/notifications/${n.id}/read`, { method: 'POST' })
    await load()
    if (n.action_url) navigate(n.action_url)
  }

  const markAllRead = async () => {
    await apiRequest('/api/v1/notifications/read-all', { method: 'POST' })
    await load()
  }

  return (
    <div className="space-y-5 max-w-4xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <Bell className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Notifications Center ({unreadCount} unread)
          </h1>
          <p className="text-xs text-[#64748B]">
            Alerts generated from public registrations, emergency requests, ambulance assignments, and surveillance events.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs">
            <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
            Unread only
          </label>
          <button
            type="button"
            onClick={() => void markAllRead()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[#F5F8FC]"
          >
            <CheckCheck className="h-3.5 w-3.5" /> Mark all read
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-white divide-y divide-[#E2E8F0]">
        {items.length === 0 ? (
          <div className="px-4 py-10 text-center text-xs text-[#64748B]">No notifications found.</div>
        ) : (
          items.map((n) => {
            const isEmg = n.category === 'EMERGENCY_CASE'
            return (
              <div
                key={n.id}
                className={`p-4 flex flex-wrap items-start justify-between gap-3 ${!n.is_read ? (isEmg ? 'bg-[#FEF2F2]/60' : 'bg-[#EAF3FF]/40') : ''}`}
              >
                <div className="space-y-1 max-w-2xl">
                  <div className="flex items-center gap-2 text-[11px] font-semibold">
                    {isEmg && <Siren className="h-3.5 w-3.5 text-[#DC2626]" />}
                    <span className={isEmg ? 'text-[#DC2626]' : 'text-[#1463DF]'}>
                      {n.category.replace(/_/g, ' ')} • {n.severity}
                    </span>
                    {!n.is_read && <span className="rounded-full bg-[#1463DF] px-1.5 py-0.5 text-[10px] text-white">New</span>}
                  </div>
                  <div className="font-bold text-sm text-[#14243A]">{n.title}</div>
                  <div className="text-xs text-[#64748B]">{n.message}</div>
                  <div className="text-[10px] text-[#94A3B8] tabular-nums">{new Date(n.created_at_utc).toLocaleString()}</div>
                </div>
                <button
                  type="button"
                  onClick={() => void markRead(n)}
                  className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold text-[#1463DF] hover:bg-[#EAF3FF]"
                >
                  {n.action_url ? 'Open' : 'Mark read'}
                </button>
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
