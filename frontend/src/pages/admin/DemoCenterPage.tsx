import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Play, Sparkles } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

const AGENT_SCENARIOS = [
  {
    id: 'SCENARIO_A_ADAPTIVE_REPLAN',
    title: 'Scenario A: Successful Adaptive Replanning',
    desc: 'Targets Hospital A (0 free ICU beds) → agent observes capacity gap → replans dynamically to Hospital B → proposes parameter-bound bed reservation awaiting human approval.',
  },
  {
    id: 'SCENARIO_B_SAFE_TERMINATION',
    title: 'Scenario B: Safe Termination (No Eligible Hospital)',
    desc: 'Excludes specialist hospitals with free capacity → agent detects 0 eligible destinations → halts safely with TERMINATED_NO_ELIGIBLE_OPTION and requests human escalation.',
  },
  {
    id: 'SCENARIO_C_APPROVAL_CONFLICT',
    title: 'Scenario C: Approval Rejection / State Conflict',
    desc: 'Prepares an ambulance assignment proposal requiring human approval; reject it or mutate ambulance status first to prove live DB revalidation prevents duplicate bookings.',
  },
  {
    id: 'SCENARIO_DISCHARGE_BLOCKED',
    title: 'Discharge Readiness Gate Audit (PS9)',
    desc: 'Inspects Suresh Kumar’s incomplete discharge requirements via real backend tool without allowing finalization.',
  },
  {
    id: 'SCENARIO_INFECTION_CLUSTER',
    title: 'Ward G-2 Infection Cluster Audit (PS10)',
    desc: 'Queries live Hospital B Ward G-2 events & procedures to surface potential cluster investigation status.',
  },
]

export function DemoCenterPage() {
  const [results, setResults] = useState<Record<string, { execution_id: string; status: string; replan_count: number; summary: string }>>({})
  const [busyId, setBusyId] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const runScenario = async (id: string) => {
    setBusyId(id)
    setErr(null)
    try {
      const res = await apiRequest('/api/v1/intelligence/demo/run-scenario', {
        method: 'POST',
        body: JSON.stringify({ scenario_id: id }),
      })
      setResults((prev) => ({ ...prev, [id]: res }))
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Scenario execution failed.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          Academic Demo Center
        </h1>
        <p className="text-xs text-[#64748B]">Execute live, reproducible scenarios against real database records and tools. Zero mocked frontend simulations.</p>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}

      <div className="grid md:grid-cols-2 gap-4">
        {AGENT_SCENARIOS.map((s) => {
          const r = results[s.id]
          return (
            <div key={s.id} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-3 flex flex-col justify-between">
              <div className="space-y-1.5">
                <div className="font-bold text-sm text-[#123B75]">{s.title}</div>
                <p className="text-xs text-[#64748B] leading-relaxed">{s.desc}</p>
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    disabled={busyId === s.id}
                    onClick={() => void runScenario(s.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#104EB5] disabled:opacity-60"
                  >
                    <Play className="h-3.5 w-3.5" /> {busyId === s.id ? 'Executing...' : 'Run Live Scenario'}
                  </button>
                  <Link to="/admin/agents" className="inline-flex items-center gap-1 text-xs font-semibold text-[#1463DF] hover:underline">
                    Open Agent Center <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
                {r && (
                  <div className="rounded-lg bg-[#F5F8FC] border border-[#E2E8F0] p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] text-[#64748B]">{r.execution_id}</span>
                      <StatusChip status={r.status} />
                    </div>
                    <div className="text-[#334155]">{r.summary}</div>
                    <div className="text-[10px] text-[#64748B]">Replans triggered: {r.replan_count}</div>
                  </div>
                )}
              </div>
            </div>
          )
        })}
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-2 text-xs">
        <div className="font-bold text-sm text-[#14243A]">Direct Guided Module Demonstrations</div>
        <div className="flex flex-wrap gap-2.5 pt-1">
          {[
            ['Public Patient Registration', '/register/patient'],
            ['Public Emergency Page', '/emergency'],
            ['Ambulance Conflict Check', '/admin/ambulances'],
            ['Medical Report Discrepancies', '/admin/record-review'],
            ['Discharge Hard Gate', '/admin/discharge'],
            ['Infection Cluster View', '/admin/infection'],
            ['Unseen ML Model Lab', '/admin/ai-lab'],
            ['System Health Checks', '/admin/system-health'],
          ].map(([label, dest]) => (
            <Link key={dest} to={dest} className="rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] px-3 py-1.5 font-semibold text-[#14243A] hover:border-[#1463DF] hover:text-[#1463DF]">
              {label}
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}
