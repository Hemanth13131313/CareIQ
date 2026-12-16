import { FormEvent, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Ambulance, Phone, ShieldAlert, Siren } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { StatusChip } from '../../components/StatusChip'
import { PublicLayout } from './PublicLayout'

interface PublicAmbulance {
  driver_code: string
  service_provider: string
  ambulance_type: string
  service_area: string
  city_or_district: string
  primary_phone: string
  availability_status: string
  last_availability_update_utc: string
  is_synthetic_demo: boolean
}

interface OfficialRef {
  label: string
  number: string
  note: string
}

export function PublicEmergencyPage() {
  const navigate = useNavigate()
  const idempotencyKey = useMemo(
    () => `emgreq-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    [],
  )
  const [disclaimer, setDisclaimer] = useState('')
  const [officialRefs, setOfficialRefs] = useState<OfficialRef[]>([])
  const [ambulances, setAmbulances] = useState<PublicAmbulance[]>([])
  const [loading, setLoading] = useState(true)

  const [requesterName, setRequesterName] = useState('')
  const [contactNumber, setContactNumber] = useState('')
  const [contactMethod, setContactMethod] = useState('PHONE')
  const [locationText, setLocationText] = useState('')
  const [concern, setConcern] = useState('')
  const [urgency, setUrgency] = useState('HIGH')
  const [privacyAck, setPrivacyAck] = useState(false)
  const [disclaimerAck, setDisclaimerAck] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiRequest<{
      disclaimer: string
      official_reference_numbers: OfficialRef[]
      authorized_demo_ambulances: PublicAmbulance[]
    }>('/api/v1/public/emergency-contacts')
      .then((res) => {
        setDisclaimer(res.disclaimer)
        setOfficialRefs(res.official_reference_numbers ?? [])
        setAmbulances(res.authorized_demo_ambulances ?? [])
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!privacyAck || !disclaimerAck) {
      setError('Please acknowledge both the privacy notice and the non-monitoring emergency disclaimer.')
      return
    }
    setSubmitting(true)
    try {
      const res = await apiRequest('/api/v1/public/emergency-requests', {
        method: 'POST',
        idempotencyKey,
        body: JSON.stringify({
          requester_name: requesterName,
          contact_number: contactNumber,
          preferred_contact_method: contactMethod,
          location_text: locationText,
          reported_concern: concern,
          reported_urgency: urgency,
          privacy_acknowledged: privacyAck,
          emergency_disclaimer_acknowledged: disclaimerAck,
          idempotency_key: idempotencyKey,
        }),
      })
      navigate('/registration-success', {
        state: {
          registration_type: 'EMERGENCY',
          case_code: res.case_code,
          status: res.status,
          warning: res.warning,
          duplicate_replay: res.duplicate_replay,
          note: 'No login account was created. An administrator notification has been recorded.',
        },
      })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to submit emergency request.')
    } finally {
      setSubmitting(false)
    }
  }

  const inputCls =
    'w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#14243A] focus:border-[#DC2626]'
  const labelCls = 'block text-xs font-semibold text-[#334155] mb-1'

  return (
    <PublicLayout>
      <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
        {/* Prominent non-monitoring warning */}
        <div className="rounded-2xl border-2 border-[#DC2626]/40 bg-[#FEF2F2] p-6 space-y-3">
          <div className="flex items-center gap-2.5 text-[#DC2626]">
            <Siren className="h-6 w-6 shrink-0" aria-hidden="true" />
            <h1 className="text-xl sm:text-2xl font-bold">Emergency Assistance &amp; Contacts</h1>
          </div>
          <p className="text-sm text-red-900 font-medium leading-relaxed">
            {disclaimer ||
              'CareIQ is an academic prototype and is NOT an actively monitored emergency response service. Submitting a request here does NOT guarantee immediate assistance or ambulance dispatch. For urgent real-world emergencies, call 112 or 108 immediately.'}
          </p>
          <div className="flex flex-wrap gap-3 pt-1">
            {officialRefs.map((ref) => (
              <div
                key={ref.number}
                className="rounded-xl border border-red-200 bg-white px-4 py-2.5 flex items-center gap-3"
              >
                <Phone className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                <div>
                  <div className="text-sm font-bold text-[#14243A] tabular-nums">{ref.number}</div>
                  <div className="text-[11px] text-[#64748B]">{ref.label}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* Authorized public ambulance contacts */}
          <div className="lg:col-span-5 space-y-4">
            <div className="flex items-center gap-2">
              <Ambulance className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
              <h2 className="text-lg font-bold text-[#14243A]">Authorized Public Demo Ambulances</h2>
            </div>
            <p className="text-xs text-[#64748B]">
              Only entries explicitly authorized for public listing appear below. Private driver contacts
              remain restricted to the administrator directory. All demo numbers are non-dialable placeholders.
            </p>
            {loading ? (
              <div className="text-xs text-[#64748B]">Loading contacts...</div>
            ) : ambulances.length === 0 ? (
              <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 text-xs text-[#64748B]">
                No ambulances are currently authorized for public listing.
              </div>
            ) : (
              <div className="space-y-3">
                {ambulances.map((a) => (
                  <div
                    key={a.driver_code}
                    className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-sm font-bold text-[#14243A]">{a.service_provider}</div>
                        <div className="text-[11px] text-[#64748B]">
                          {a.driver_code} • {a.ambulance_type.replace(/_/g, ' ')}
                        </div>
                      </div>
                      <StatusChip status={a.availability_status} />
                    </div>
                    <div className="text-xs text-[#334155]">
                      Area: {a.service_area} ({a.city_or_district})
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#E2E8F0]">
                      <a
                        href={`tel:${a.primary_phone.replace(/\s+/g, '')}`}
                        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#1463DF] hover:underline tabular-nums"
                      >
                        <Phone className="h-3.5 w-3.5" aria-hidden="true" />
                        {a.primary_phone}
                      </a>
                      {a.is_synthetic_demo && (
                        <span className="rounded bg-amber-50 border border-amber-200 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
                          Fictional Demo
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-[#64748B]">
                      Last status update: {new Date(a.last_availability_update_utc).toLocaleString()} (manual record — dialer opens device phone app, call not auto-connected)
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Emergency assistance request form */}
          <div className="lg:col-span-7 rounded-2xl border border-[#E2E8F0] bg-white p-6 space-y-5">
            <div className="space-y-1">
              <h2 className="text-lg font-bold text-[#14243A]">Log an Emergency Assistance Request</h2>
              <p className="text-xs text-[#64748B]">
                Optional academic demonstration intake form. Publicly reported urgency is reviewed by a
                human before clinical priority assignment.
              </p>
            </div>

            {error && (
              <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#DC2626]">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="emg-name" className={labelCls}>Person requesting assistance *</label>
                  <input id="emg-name" required value={requesterName} onChange={(e) => setRequesterName(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="emg-phone" className={labelCls}>Contact number *</label>
                  <input id="emg-phone" required value={contactNumber} onChange={(e) => setContactNumber(e.target.value)} className={inputCls} placeholder="+91-00000-00499 (demo)" />
                </div>
                <div>
                  <label htmlFor="emg-method" className={labelCls}>Preferred contact method</label>
                  <select id="emg-method" value={contactMethod} onChange={(e) => setContactMethod(e.target.value)} className={inputCls}>
                    <option value="PHONE">Phone Call</option>
                    <option value="CALLBACK">Request Callback</option>
                    <option value="SMS">SMS Message</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="emg-urg" className={labelCls}>Self-reported urgency *</label>
                  <select id="emg-urg" value={urgency} onChange={(e) => setUrgency(e.target.value)} className={inputCls}>
                    <option value="CRITICAL">Critical (Unverified Report)</option>
                    <option value="HIGH">High (Unverified Report)</option>
                    <option value="MODERATE">Moderate</option>
                    <option value="LOW">Low / Non-Life-Threatening</option>
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="emg-loc" className={labelCls}>Location / landmark *</label>
                  <input id="emg-loc" required value={locationText} onChange={(e) => setLocationText(e.target.value)} className={inputCls} placeholder="Fictional street / crossroad / village" />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="emg-conc" className={labelCls}>Brief description of the situation *</label>
                  <textarea id="emg-conc" required rows={3} value={concern} onChange={(e) => setConcern(e.target.value)} className={inputCls} placeholder="Describe what happened (synthetic demonstration scenario)." />
                </div>
              </div>

              <div className="space-y-2.5 text-xs">
                <label className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-[#FEF2F2] p-3 text-red-900 cursor-pointer">
                  <input type="checkbox" checked={disclaimerAck} onChange={(e) => setDisclaimerAck(e.target.checked)} className="mt-0.5 h-4 w-4" />
                  <span>
                    I understand this academic website is <strong>not</strong> actively monitored and submitting
                    this form does not guarantee ambulance dispatch or emergency medical care. *
                  </span>
                </label>
                <label className="flex items-start gap-2.5 rounded-lg border border-[#E2E8F0] bg-[#F5F8FC] p-3 text-[#334155] cursor-pointer">
                  <input type="checkbox" checked={privacyAck} onChange={(e) => setPrivacyAck(e.target.checked)} className="mt-0.5 h-4 w-4" />
                  <span>I consent to storing this synthetic demonstration request for administrative review. *</span>
                </label>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <span className="inline-flex items-center gap-1.5 text-[11px] text-[#64748B]">
                  <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                  Human review required after submission
                </span>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-[#DC2626] px-5 py-2.5 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-60"
                >
                  <Siren className="h-4 w-4" aria-hidden="true" />
                  <span>{submitting ? 'Submitting...' : 'Submit Emergency Request'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      </div>
    </PublicLayout>
  )
}
