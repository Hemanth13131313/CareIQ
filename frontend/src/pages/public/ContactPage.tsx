import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Building2, MapPin, ShieldAlert, Siren } from 'lucide-react'
import { apiRequest } from '../../api/client'
import { PublicLayout } from './PublicLayout'

interface PublicHospital {
  id: string
  code: string
  name: string
  level: string
  address: string
  has_emergency: boolean
  is_demo: boolean
}

export function ContactPage() {
  const [hospitals, setHospitals] = useState<PublicHospital[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiRequest<{ hospitals: PublicHospital[] }>('/api/v1/public/hospitals')
      .then((res) => setHospitals(res.hospitals ?? []))
      .catch(() => setHospitals([]))
      .finally(() => setLoading(false))
  }, [])

  return (
    <PublicLayout>
      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-8">
        <div className="space-y-2">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#14243A]">
            Network Facilities &amp; Contact Information
          </h1>
          <p className="text-sm text-[#64748B] max-w-2xl">
            Directory of fictional academic demonstration facilities configured in this CareIQ instance.
            Confidential clinical records and internal hospital capacity metrics are not publicly accessible.
          </p>
        </div>

        <div className="rounded-xl border border-red-200 bg-[#FEF2F2] p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 text-xs text-red-900">
            <Siren className="h-5 w-5 text-[#DC2626] shrink-0 mt-0.5" aria-hidden="true" />
            <div>
              <div className="font-bold text-[#DC2626]">Urgent Medical Situation?</div>
              <div>
                Do not rely on this academic prototype for emergency response. Call official public
                emergency services (112 / 108 in India) immediately.
              </div>
            </div>
          </div>
          <Link
            to="/emergency"
            className="rounded-lg bg-[#DC2626] px-4 py-2 text-xs font-semibold text-white hover:bg-red-700"
          >
            Open Emergency Page
          </Link>
        </div>

        {loading ? (
          <div className="text-sm text-[#64748B]">Loading public facility directory...</div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {hospitals.map((h) => (
              <div
                key={h.id}
                className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-2.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <div className="h-8 w-8 rounded-lg bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center">
                      <Building2 className="h-4 w-4" aria-hidden="true" />
                    </div>
                    <div>
                      <div className="font-bold text-sm text-[#14243A]">{h.name}</div>
                      <div className="text-[11px] font-medium text-[#64748B]">
                        {h.code} • {h.level} Facility
                      </div>
                    </div>
                  </div>
                  {h.is_demo && (
                    <span className="rounded bg-[#EAF3FF] px-2 py-0.5 text-[10px] font-semibold text-[#123B75]">
                      Demo
                    </span>
                  )}
                </div>
                <div className="text-xs text-[#64748B] flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{h.address}</span>
                </div>
                <div className="text-xs font-medium text-[#334155]">
                  Emergency Department Listed: {h.has_emergency ? 'Yes (Demo)' : 'No (Primary Care)'}
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 text-xs text-[#64748B] flex items-start gap-2.5">
          <ShieldAlert className="h-4 w-4 text-[#1463DF] shrink-0 mt-0.5" aria-hidden="true" />
          <div>
            CareIQ is an academic software prototype for healthcare coordination workflows. No real
            patients, personal contact numbers, or clinical hospital connections exist in this deployment.
          </div>
        </div>
      </div>
    </PublicLayout>
  )
}
