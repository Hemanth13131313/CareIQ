import { useEffect, useState } from 'react'
import { Cpu } from 'lucide-react'
import { apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface ModelEntry {
  id: string
  name: string
  category: string
  status: string
  artifact: string | null
  version: string | null
  limitations: string
}

interface VersionOption {
  version_key: string
  artifact_path: string
  exists: boolean
  sha256: string | null
  display_name: string
}

export function ModelRegistryPage() {
  const [models, setModels] = useState<ModelEntry[]>([])
  const [active, setActive] = useState<{ heart: string; bed: string } | null>(null)
  const [heartVers, setHeartVers] = useState<VersionOption[]>([])
  const [bedVers, setBedVers] = useState<VersionOption[]>([])

  useEffect(() => {
    apiRequest<{
      models: ModelEntry[]
      active_versions?: { heart: string; bed: string }
      available_heart_versions?: VersionOption[]
      available_bed_versions?: VersionOption[]
    }>('/api/v1/intelligence/models')
      .then((r) => {
        setModels(r.models ?? [])
        setActive(r.active_versions ?? null)
        setHeartVers(r.available_heart_versions ?? [])
        setBedVers(r.available_bed_versions ?? [])
      })
      .catch(() => {})
  }, [])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <Cpu className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          Model Registry
        </h1>
        <p className="text-xs text-[#64748B]">Clear distinction between pretrained GenAI APIs, locally trained ML artifacts (with rollback-safe versions), deterministic rule engines, and blocked research tracks.</p>
      </div>

      {active && (
        <div className="grid md:grid-cols-2 gap-3 text-xs">
          <div className="rounded-xl border border-blue-200 bg-[#EAF3FF] p-3.5 space-y-1">
            <div className="font-bold text-[#123B75]">Active Runtime Heart Model: {active.heart.toUpperCase()}</div>
            <div className="text-[#334155]">
              Staged versions: {heartVers.map((v) => `${v.version_key.toUpperCase()} (${v.exists ? 'ready' : 'missing'})`).join(' • ')}
            </div>
          </div>
          <div className="rounded-xl border border-blue-200 bg-[#EAF3FF] p-3.5 space-y-1">
            <div className="font-bold text-[#123B75]">Active Runtime Bed Forecast Model: {active.bed.toUpperCase()}</div>
            <div className="text-[#334155]">
              Staged versions: {bedVers.map((v) => `${v.version_key.toUpperCase()} (${v.exists ? 'ready' : 'missing'})`).join(' • ')}
            </div>
          </div>
        </div>
      )}

      <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
            <tr>
              <th className="px-4 py-3">Model / Engine</th>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Artifact / Version</th>
              <th className="px-4 py-3">Limitations</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {models.map((m) => {
              const ok =
                !m.status.startsWith('NOT_') &&
                !m.status.includes('BLOCKED') &&
                !m.status.includes('MISSING') &&
                (m.status.includes('OPERATIONAL') || m.status.includes('TRAINED') || m.status.includes('CONFIGURED'))
              const chipStatus = ok ? 'AVAILABLE' : m.status.includes('NOT_CONFIGURED') ? 'HIGH' : 'BLOCKED'
              return (
                <tr key={m.id} className="hover:bg-[#F5F8FC]">
                  <td className="px-4 py-3 font-semibold text-[#14243A]">{m.name}<div className="text-[10px] text-[#64748B] font-mono">{m.id}</div></td>
                  <td className="px-4 py-3"><span className="rounded bg-[#EAF3FF] px-2 py-0.5 text-[10px] font-semibold text-[#123B75]">{m.category.replace(/_/g, ' ')}</span></td>
                  <td className="px-4 py-3"><StatusChip status={chipStatus} label={m.status.replace(/_/g, ' ')} /></td>
                  <td className="px-4 py-3 font-mono text-[11px] text-[#64748B]">{m.artifact ?? 'None'} {m.version ? `(${m.version})` : ''}</td>
                  <td className="px-4 py-3 text-[#334155] max-w-sm">{m.limitations}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
