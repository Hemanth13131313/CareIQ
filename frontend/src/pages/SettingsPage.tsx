import { useEffect, useState } from 'react'
import { apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { ProvenanceBadge, StatusChip } from '../components/StatusChip'

export function SettingsPage() {
  const { aiStatus, hasRole } = useAuth()
  const [settings, setSettings] = useState<any[]>([])
  const [users, setUsers] = useState<any[]>([])

  useEffect(() => {
    apiRequest<{ items: any[] }>('/api/v1/settings').then((r) => setSettings(r.items)).catch(() => {})
    if (hasRole('admin')) {
      apiRequest<{ items: any[] }>('/api/v1/admin/users').then((r) => setUsers(r.items)).catch(() => {})
    }
  }, [hasRole])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Settings, AI Status &amp; Scope Disclosure</h1>
        <p className="text-sm text-slate-600">
          All rules, thresholds, and demo accounts are illustrative synthetic configurations.
        </p>
      </div>

      {aiStatus && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-navy-900">GenAI &amp; OCR Runtime Configuration</h2>
            <ProvenanceBadge mode={aiStatus.active_mode} modelId={aiStatus.model_id} />
          </div>
          <div>Provider: <strong>{aiStatus.provider}</strong> • Model: <code>{aiStatus.model_id}</code> • API key configured: <strong>{aiStatus.configured ? 'Yes (hidden server-side)' : 'No'}</strong></div>
          <div>Timeout: {aiStatus.timeout_seconds}s • Max transient retries: {aiStatus.max_retries}</div>
          <div>OCR: {aiStatus.ocr_note}</div>
        </section>
      )}

      <section className="rounded-xl border border-amber-200 bg-amber-50/60 p-5 space-y-2 text-xs">
        <div className="flex items-center gap-2">
          <StatusChip status="DRAFT" label="NOT IMPLEMENTED — SCOPE UNCONFIRMED" />
          <h2 className="text-sm font-semibold text-navy-900">Precision Medicine Research Track (PDF pp. 36–39)</h2>
        </div>
        <p className="text-slate-700">
          The four research blueprints (Genomics Nucleotide Transformer, Cardiology CTGAN + TabNet, Oncology Breast Histopathology WSI / MIL + Diffusion [PDF p. 38], and Neuroimaging Longitudinal 3D MRI + CycleGAN) are documented in <code>docs/RESEARCH_SCOPE.md</code>. Standalone reproducible CPU benchmarks are available in AI Lab / Model Registry for the synthetic 90-day <strong>PS-002 Ridge</strong> bed forecast and the official <strong>UCI Heart Disease Cleveland (id=45)</strong> tabular cohort (n=303, CC BY 4.0). No WSI, mammography CNN, 3D MRI, DNA, or CTGAN models are claimed as trained.
        </p>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
        <h2 className="text-sm font-semibold text-navy-900">Illustrative Synthetic Thresholds</h2>
        {settings.map((s) => (
          <div key={s.key} className="rounded-lg border border-slate-200 p-3">
            <div className="font-semibold text-navy-900">{s.key}</div>
            <div className="text-slate-500">{s.description}</div>
            <pre className="mt-2 rounded bg-slate-50 p-2 overflow-x-auto text-[11px]">{JSON.stringify(s.value, null, 2)}</pre>
          </div>
        ))}
      </section>

      {hasRole('admin') && (
        <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3 text-xs">
          <h2 className="text-sm font-semibold text-navy-900">Scoped Accounts (Admin View)</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-slate-600">
                <tr><th className="px-3 py-2">Username</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Roles</th><th className="px-3 py-2">Demo?</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="px-3 py-2 font-mono">{u.username}</td>
                    <td className="px-3 py-2">{u.display_name}</td>
                    <td className="px-3 py-2">{u.roles.map((r: any) => `${r.role}@${r.hospital_id}`).join(', ')}</td>
                    <td className="px-3 py-2">{u.is_demo_account ? 'Yes' : 'No'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
