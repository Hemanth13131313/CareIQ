import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { StatusChip } from '../components/StatusChip'

interface PublicStatusData {
  referral_code: string
  hospital_name: string
  department_name: string
  priority: string | null
  priority_label: string
  state: string
  status_message: string
  language: 'en' | 'te'
  updated_at_utc: string
  disclaimer: string
}

export function PublicStatusPage() {
  const { token } = useParams()
  const [lang, setLang] = useState<'en' | 'te'>('en')
  const [data, setData] = useState<PublicStatusData | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!token) return
    setLoading(true)
    setError('')
    apiRequest<PublicStatusData>(`/api/v1/public/status/${encodeURIComponent(token)}?lang=${lang}`)
      .then(setData)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : 'Unable to load status link.'),
      )
      .finally(() => setLoading(false))
  }, [token, lang])

  return (
    <div className="min-h-screen bg-[#f4f6f9] flex flex-col">
      <div className="bg-navy-900 text-slate-100 text-xs px-4 py-2 flex items-center justify-center gap-2">
        <ShieldAlert className="h-3.5 w-3.5 text-teal-400" aria-hidden="true" />
        <span>CareIQ Academic Prototype — Synthetic Family Status View (Non-Clinical)</span>
      </div>
      <main className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between gap-4">
            <h1 className="text-lg font-semibold text-navy-900">
              {lang === 'te' ? 'రిఫరల్ స్థితి (Referral Status)' : 'Referral Status Update'}
            </h1>
            <div className="inline-flex rounded-lg border border-slate-300 overflow-hidden text-xs">
              <button
                type="button"
                onClick={() => setLang('en')}
                className={`px-3 py-1 font-medium ${lang === 'en' ? 'bg-teal-700 text-white' : 'bg-white text-slate-700'}`}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => setLang('te')}
                className={`px-3 py-1 font-medium ${lang === 'te' ? 'bg-teal-700 text-white' : 'bg-white text-slate-700'}`}
              >
                తెలుగు
              </button>
            </div>
          </div>

          {loading ? (
            <p className="mt-6 text-sm text-slate-500">Loading status...</p>
          ) : error ? (
            <div role="alert" className="mt-6 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
              {error}
            </div>
          ) : (
            data && (
              <div className="mt-6 space-y-4">
                <div className="rounded-xl border border-teal-200 bg-teal-50 p-4">
                  <div className="text-xs font-medium text-teal-800">
                    {lang === 'te' ? 'ప్రస్తుత స్థితి' : 'Current Status'}
                  </div>
                  <p className="mt-1 text-base font-semibold text-navy-900">
                    {data.status_message}
                  </p>
                </div>

                <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
                  <div className="rounded-lg border border-slate-200 p-3">
                    <dt className="text-xs text-slate-500">Reference Code</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums">{data.referral_code}</dd>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <dt className="text-xs text-slate-500">Priority</dt>
                    <dd className="mt-1">
                      <StatusChip
                        status={data.priority ?? 'MODERATE'}
                        label={data.priority_label}
                      />
                    </dd>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <dt className="text-xs text-slate-500">Hospital</dt>
                    <dd className="mt-0.5 font-medium">{data.hospital_name}</dd>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-3">
                    <dt className="text-xs text-slate-500">Department</dt>
                    <dd className="mt-0.5 font-medium">{data.department_name}</dd>
                  </div>
                </dl>

                <p className="text-xs text-slate-500 tabular-nums">
                  Last updated: {new Date(data.updated_at_utc).toLocaleString()}
                </p>
                <p className="text-[11px] text-slate-500 border-t border-slate-200 pt-3">
                  {data.disclaimer}
                </p>
              </div>
            )
          )}
        </div>
      </main>
    </div>
  )
}
