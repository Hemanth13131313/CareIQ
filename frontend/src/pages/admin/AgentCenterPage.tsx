import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Bot, CheckCircle2, Play, RefreshCw, ShieldAlert, XCircle } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface AgentExec {
  id: string
  agent_capability: string
  scenario_code: string | null
  goal_text: string
  reasoning_mode: string
  status: string
  step_count: number
  tool_call_count: number
  replan_count: number
  decision_summary: string | null
  duration_ms: number
  created_at_utc: string
}

interface ToolCall {
  id: string
  step_index: number
  tool_name: string
  permission_tier: string
  arguments: Record<string, unknown>
  observation_summary: string
  is_replan_trigger: boolean
  status: string
  duration_ms: number
}

interface ApprovalReq {
  id: string
  execution_id: string
  tool_name: string
  proposed_action_summary: string
  parameters_sha256: string
  status: string
  responsible_clinician_name: string | null
  review_notes: string | null
}

interface ArchInfo {
  components: { component: string; implementation: string }[]
  tools: { name: string; description: string; permission_tier: string; arguments_schema: string[] }[]
  guide_note: string
}

export function AgentCenterPage() {
  const [tab, setTab] = useState<'runs' | 'architecture' | 'tools'>('runs')
  const [runs, setRuns] = useState<AgentExec[]>([])
  const [pendingApprovals, setPendingApprovals] = useState<ApprovalReq[]>([])
  const [selected, setSelected] = useState<AgentExec | null>(null)
  const [toolCalls, setToolCalls] = useState<ToolCall[]>([])
  const [approvals, setApprovals] = useState<ApprovalReq[]>([])
  const [arch, setArch] = useState<ArchInfo | null>(null)

  const [capability, setCapability] = useState('REFERRAL_INTELLIGENCE')
  const [goal, setGoal] = useState('Evaluate Hospital A ICU bed availability for pat-ravi; replan automatically to an eligible hospital if full.')
  const [clinicianName, setClinicianName] = useState('Dr. Arjun Nair')
  const [approvalNotes, setApprovalNotes] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const [exRes, archRes] = await Promise.all([
        apiRequest<{ items: AgentExec[]; pending_approvals: ApprovalReq[] }>('/api/v1/agents/executions'),
        apiRequest<ArchInfo>('/api/v1/agents/architecture'),
      ])
      setRuns(exRes.items ?? [])
      setPendingApprovals(exRes.pending_approvals ?? [])
      setArch(archRes)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Unable to load agent activity.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const openDetail = async (id: string) => {
    try {
      const det = await apiRequest<{ execution: AgentExec; tool_calls: ToolCall[]; approvals: ApprovalReq[] }>(
        `/api/v1/agents/executions/${id}`,
      )
      setSelected(det.execution)
      setToolCalls(det.tool_calls ?? [])
      setApprovals(det.approvals ?? [])
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Failed to load execution detail.')
    }
  }

  const runAgent = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    setMsg(null)
    const contextMap: Record<string, Record<string, unknown>> = {
      REFERRAL_INTELLIGENCE: { patient_id: 'pat-ravi', preferred_hospital_id: 'hosp-dist-a', required_department: 'CARDIOLOGY', required_care_level: 'SPECIALIST', required_bed_type: 'ICU', vitals: { bp: '92/60', spo2: 91, hr: 116 } },
      BED_ALLOCATION: { hospital_id: 'hosp-dist-a', bed_type: 'ICU' },
      MEDICAL_DOCUMENT_ANALYSIS: { patient_id: 'pat-ravi' },
      DISCHARGE_READINESS: { patient_id: 'pat-suresh', encounter_id: 'enc-suresh' },
      INFECTION_SURVEILLANCE: { hospital_id: 'hosp-spec-b' },
      EMERGENCY_COORDINATION: { emergency_case_id: 'emg-demo-01' },
    }
    try {
      const res = await apiRequest<{ execution: AgentExec; tool_calls: ToolCall[]; approvals: ApprovalReq[] }>(
        '/api/v1/agents/executions',
        {
          method: 'POST',
          body: JSON.stringify({ agent_capability: capability, goal_text: goal, context: contextMap[capability] ?? {} }),
        },
      )
      setSelected(res.execution)
      setToolCalls(res.tool_calls ?? [])
      setApprovals(res.approvals ?? [])
      setMsg(`Execution ${res.execution.id} finished with status ${res.execution.status}.`)
      await load()
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Agent run failed.')
    } finally {
      setBusy(false)
    }
  }

  const decide = async (apprId: string, decision: 'APPROVED' | 'REJECTED') => {
    setBusy(true)
    setErr(null)
    try {
      const res = await apiRequest<{ approval: ApprovalReq }>(`/api/v1/agents/approvals/${apprId}/decide`, {
        method: 'POST',
        body: JSON.stringify({
          decision,
          responsible_clinician_name: clinicianName.trim() || 'Identified Clinician (Demo)',
          notes: approvalNotes || `${decision} via Agent Activity Center`,
        }),
      })
      setMsg(`Approval ${res.approval.status}.`)
      await load()
      if (selected) await openDetail(selected.id)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Approval action failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
            <Bot className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
            Agent Activity Center (Supervised 12-Component Engine)
          </h1>
          <p className="text-xs text-[#64748B]">
            Real persisted tool traces, context-dependent replanning, parameter-bound human approvals, and honest reasoning-mode labels.
          </p>
        </div>
        <button type="button" onClick={() => void load()} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-semibold">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      <div className="flex gap-2 border-b border-[#E2E8F0]">
        {([['runs', `Executions (${runs.length})`], ['architecture', '12-Component Map'], ['tools', `Tool Registry (${arch?.tools.length ?? 0})`]] as const).map(([k, lbl]) => (
          <button key={k} type="button" onClick={() => setTab(k)} className={`px-4 py-2 text-xs font-semibold border-b-2 ${tab === k ? 'border-[#1463DF] text-[#1463DF]' : 'border-transparent text-[#64748B]'}`}>{lbl}</button>
        ))}
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}
      {msg && <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900">{msg}</div>}

      {tab === 'runs' && (
        <div className="space-y-5">
          {/* Launch Form */}
          <form onSubmit={runAgent} className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3 text-xs">
            <div className="font-bold text-sm text-[#123B75]">Launch Supervised Agent Goal</div>
            <div className="grid md:grid-cols-4 gap-3">
              <select value={capability} onChange={(e) => setCapability(e.target.value)} className="rounded-lg border border-[#E2E8F0] px-3 py-2">
                <option value="REFERRAL_INTELLIGENCE">Referral Intelligence Agent</option>
                <option value="BED_ALLOCATION">Bed Allocation Agent</option>
                <option value="MEDICAL_DOCUMENT_ANALYSIS">Document Analysis Agent</option>
                <option value="DISCHARGE_READINESS">Discharge Readiness Agent</option>
                <option value="INFECTION_SURVEILLANCE">Infection Surveillance Agent</option>
                <option value="EMERGENCY_COORDINATION">Emergency Coordination Agent</option>
              </select>
              <input value={goal} onChange={(e) => setGoal(e.target.value)} className="md:col-span-2 rounded-lg border border-[#E2E8F0] px-3 py-2" placeholder="Explicit goal..." />
              <button type="submit" disabled={busy} className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#1463DF] px-4 py-2 font-semibold text-white hover:bg-[#104EB5] disabled:opacity-50">
                <Play className="h-3.5 w-3.5" /> Execute Agent
              </button>
            </div>
          </form>

          {pendingApprovals.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-2.5 text-xs">
              <div className="font-bold text-amber-900 flex items-center gap-1.5">
                <ShieldAlert className="h-4 w-4" /> Pending Parameter-Bound Human Approvals ({pendingApprovals.length})
              </div>
              <div className="grid sm:grid-cols-2 gap-2">
                <input value={clinicianName} onChange={(e) => setClinicianName(e.target.value)} placeholder="Responsible clinician name" className="rounded border border-amber-300 bg-white px-2.5 py-1.5" />
                <input value={approvalNotes} onChange={(e) => setApprovalNotes(e.target.value)} placeholder="Review notes / rejection reason" className="rounded border border-amber-300 bg-white px-2.5 py-1.5" />
              </div>
              {pendingApprovals.map((a) => (
                <div key={a.id} className="rounded-lg bg-white border border-amber-200 p-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="font-semibold text-[#14243A]">{a.proposed_action_summary}</div>
                    <div className="text-[10px] text-[#64748B] tabular-nums">SHA-256 bound: {a.parameters_sha256.slice(0, 16)}…</div>
                  </div>
                  <div className="flex gap-2">
                    <button type="button" disabled={busy} onClick={() => void decide(a.id, 'APPROVED')} className="inline-flex items-center gap-1 rounded bg-[#16A34A] px-3 py-1 text-white font-semibold"><CheckCircle2 className="h-3.5 w-3.5" /> Approve &amp; Revalidate</button>
                    <button type="button" disabled={busy} onClick={() => void decide(a.id, 'REJECTED')} className="inline-flex items-center gap-1 rounded border border-red-200 bg-[#FEF2F2] px-3 py-1 text-[#DC2626] font-semibold"><XCircle className="h-3.5 w-3.5" /> Reject</button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="grid lg:grid-cols-12 gap-5 items-start">
            <div className="lg:col-span-5 rounded-xl border border-[#E2E8F0] bg-white divide-y divide-[#E2E8F0]">
              {runs.length === 0 ? (
                <div className="p-8 text-center text-xs text-[#64748B]">No agent executions yet. Launch a goal above or run a scenario from Demo Center.</div>
              ) : (
                runs.map((r) => (
                  <button key={r.id} type="button" onClick={() => void openDetail(r.id)} className={`w-full text-left p-4 space-y-1.5 ${selected?.id === r.id ? 'bg-[#EAF3FF]/60' : 'hover:bg-[#F5F8FC]'}`}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-[#123B75]">{r.agent_capability.replace(/_/g, ' ')}</span>
                      <StatusChip status={r.status} />
                    </div>
                    <div className="text-xs text-[#334155] line-clamp-2">{r.goal_text}</div>
                    <div className="text-[10px] text-[#64748B] flex flex-wrap gap-2 tabular-nums">
                      <span>{r.reasoning_mode}</span>
                      <span>Steps: {r.step_count}</span>
                      <span>Replans: {r.replan_count}</span>
                      <span>{r.duration_ms}ms</span>
                    </div>
                  </button>
                ))
              )}
            </div>

            <div className="lg:col-span-7 rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
              {!selected ? (
                <div className="py-12 text-center text-xs text-[#64748B]">Select an agent execution to inspect real tool calls, observations, replans, and approval records.</div>
              ) : (
                <>
                  <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E2E8F0] pb-3">
                    <div>
                      <div className="font-bold text-sm text-[#14243A]">{selected.agent_capability.replace(/_/g, ' ')}</div>
                      <div className="text-[11px] text-[#64748B] tabular-nums">{selected.id} • Mode: {selected.reasoning_mode}</div>
                    </div>
                    <StatusChip status={selected.status} />
                  </div>
                  <div className="text-xs bg-[#F5F8FC] rounded-lg p-3 space-y-1">
                    <div><strong>Goal:</strong> {selected.goal_text}</div>
                    <div><strong>Summary:</strong> {selected.decision_summary ?? '—'}</div>
                    <div className="text-[11px] text-[#64748B]">Steps: {selected.step_count} • Tools: {selected.tool_call_count} • Replans triggered: {selected.replan_count}</div>
                  </div>
                  <div className="space-y-2">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">Executed Tool Trace</div>
                    {toolCalls.map((tc) => (
                      <div key={tc.id} className={`rounded-lg border p-3 text-xs space-y-1 ${tc.is_replan_trigger ? 'border-amber-300 bg-amber-50/50' : 'border-[#E2E8F0] bg-white'}`}>
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[#123B75]">Step {tc.step_index}: {tc.tool_name}</span>
                          <div className="flex items-center gap-1.5">
                            {tc.is_replan_trigger && <span className="rounded bg-amber-200 px-1.5 py-0.5 text-[10px] font-bold text-amber-950">REPLAN</span>}
                            <span className="rounded bg-[#EAF3FF] px-1.5 py-0.5 text-[10px] font-semibold text-[#123B75]">{tc.permission_tier}</span>
                            <StatusChip status={tc.status} />
                          </div>
                        </div>
                        <div className="text-[#334155]">{tc.observation_summary}</div>
                      </div>
                    ))}
                  </div>
                  {approvals.length > 0 && (
                    <div className="border-t border-[#E2E8F0] pt-3 space-y-2 text-xs">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">Approval Records</div>
                      {approvals.map((a) => (
                        <div key={a.id} className="rounded-lg bg-[#F5F8FC] p-3">
                          <div className="flex justify-between"><strong>{a.proposed_action_summary}</strong><StatusChip status={a.status} /></div>
                          {a.review_notes && <div className="text-[#64748B] mt-1">{a.review_notes}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === 'architecture' && arch && (
        <div className="space-y-4">
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">{arch.guide_note}</div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {arch.components.map((c) => (
              <div key={c.component} className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-1">
                <div className="font-bold text-xs text-[#123B75]">{c.component}</div>
                <div className="text-xs text-[#64748B]">{c.implementation}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'tools' && arch && (
        <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
              <tr><th className="px-4 py-3">Tool Name</th><th className="px-4 py-3">Permission Tier</th><th className="px-4 py-3">Validated Arguments</th><th className="px-4 py-3">Description</th></tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {arch.tools.map((t) => (
                <tr key={t.name}>
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#123B75]">{t.name}</td>
                  <td className="px-4 py-2.5"><span className="rounded bg-[#EAF3FF] px-2 py-0.5 text-[10px] font-semibold text-[#123B75]">{t.permission_tier}</span></td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-[#64748B]">{t.arguments_schema.join(', ')}</td>
                  <td className="px-4 py-2.5 text-[#334155]">{t.description}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
