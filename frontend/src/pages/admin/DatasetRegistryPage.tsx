import { useEffect, useState } from 'react'
import { Database } from 'lucide-react'
import { apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'

interface DatasetEntry {
  id: string
  name: string
  publisher: string
  url: string
  version: string
  license: string
  status: string
  size: string
  sha256?: string | null
  restrictions: string
  intended_use: string
  limitations: string
}

export function DatasetRegistryPage() {
  const [datasets, setDatasets] = useState<DatasetEntry[]>([])

  useEffect(() => {
    apiRequest<{ datasets: DatasetEntry[] }>('/api/v1/intelligence/datasets')
      .then((r) => setDatasets(r.datasets ?? []))
      .catch(() => {})
  }, [])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <Database className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          Dataset Source Registry
        </h1>
        <p className="text-xs text-[#64748B]">Official publishers, licenses, checksums, restrictions, and honest status of active vs blocked datasets.</p>
      </div>

      <div className="grid gap-4">
        {datasets.map((d) => (
          <div key={d.id} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-2 text-xs">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="font-bold text-sm text-[#14243A]">{d.name}</div>
                <div className="text-[11px] text-[#64748B]">{d.id} • {d.publisher} • {d.license}</div>
              </div>
              <StatusChip status={d.status.includes('ACTIVE') || d.status.includes('USED') || d.status.includes('DOWNLOADED') || d.status === 'AVAILABLE' ? 'AVAILABLE' : 'BLOCKED'} label={d.status.replace(/_/g, ' ')} />
            </div>
            <div className="grid sm:grid-cols-2 gap-2 pt-1 text-[#334155]">
              <div><strong>Size / Version:</strong> {d.size} ({d.version})</div>
              <div><strong>Source:</strong> {d.url.startsWith('http') ? <a href={d.url} target="_blank" rel="noopener noreferrer" className="text-[#1463DF] underline">{d.url}</a> : <span className="font-mono text-[11px]">{d.url}</span>}</div>
              <div><strong>Intended Use:</strong> {d.intended_use}</div>
              <div><strong>Restrictions:</strong> {d.restrictions}</div>
              <div className="sm:col-span-2"><strong>Limitations:</strong> {d.limitations}</div>
              {d.sha256 && <div className="sm:col-span-2 font-mono text-[10px] text-[#64748B] break-all">SHA-256: {d.sha256}</div>}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
