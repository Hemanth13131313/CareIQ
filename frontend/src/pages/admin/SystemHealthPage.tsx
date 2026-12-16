import { useCallback, useEffect, useState } from 'react'
import { HeartPulse, RefreshCw } from 'lucide-react'
import { apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface HealthCheck {
  component: string
  status: string
  detail: string
  action?: string | null
}

interface HealthResponse {
  overall_status: string
  app_version: string
  checks: HealthCheck[]
}

export function SystemHealthPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null)

  const load = useCallback(async () => {
    try {
      const r = await apiRequest<HealthResponse>('/api/v1/intelligence/system-health')
      setHealth(r)
    } catch {
      setHealth(null)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <div className="space-y-5 max-w-4xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <HeartPulse className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            System Health Center
          </h1>
          <p className="text-xs text-[#64748B]">Live operational readiness checks (secrets are never exposed).</p>
        </div>
        <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
          <RefreshCw className="h-3.5 w-3.5" /> Re-check
        </button>
      </div>

      {health && (
        <>
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 flex items-center justify-between">
            <div className="text-sm font-bold text-[#14243A]">Overall Platform Status (v{health.app_version})</div>
            <StatusChip status={health.overall_status === 'OPERATIONAL' ? 'AVAILABLE' : 'HIGH'} label={health.overall_status} />
          </div>
          <div className="rounded-xl border border-[#E2E8F0] bg-white divide-y divide-[#E2E8F0]">
            {health.checks.map((c) => (
              <div key={c.component} className="p-4 flex flex-wrap items-start justify-between gap-3 text-xs">
                <div className="space-y-0.5 max-w-xl">
                  <div className="font-bold text-[#14243A]">{c.component}</div>
                  <div className="text-[#64748B]">{c.detail}</div>
                  {c.action && <div className="text-[#1463DF] font-medium mt-1">Action: {c.action}</div>}
                </div>
                <StatusChip status={c.status === 'OPERATIONAL' ? 'AVAILABLE' : c.status === 'UNAVAILABLE' ? 'FAILED' : 'PENDING'} label={c.status.replace(/_/g, ' ')} />
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
