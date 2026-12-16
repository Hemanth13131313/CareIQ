import { FormEvent, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Info, UserPlus } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { PublicLayout } from './PublicLayout'

interface PublicHospital {
  id: string
  name: string
  level: string
}

export function PatientRegisterPage() {
  const navigate = useNavigate()
  const idempotencyKey = useMemo(
    () => `patreg-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    [],
  )
  const [hospitals, setHospitals] = useState<PublicHospital[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [fullName, setFullName] = useState('')
  const [dobIso, setDobIso] = useState('')
  const [age, setAge] = useState('')
  const [gender, setGender] = useState('M')
  const [mobileNumber, setMobileNumber] = useState('')
  const [email, setEmail] = useState('')
  const [address, setAddress] = useState('')
  const [cityOrVillage, setCityOrVillage] = useState('')
  const [district, setDistrict] = useState('')
  const [stateName, setStateName] = useState('')
  const [pinCode, setPinCode] = useState('')
  const [preferredHospitalId, setPreferredHospitalId] = useState('')
  const [emergencyContactName, setEmergencyContactName] = useState('')
  const [emergencyContactNumber, setEmergencyContactNumber] = useState('')
  const [purpose, setPurpose] = useState('General Consultation Request')
  const [concern, setConcern] = useState('')
  const [privacyAck, setPrivacyAck] = useState(false)

  useEffect(() => {
    apiRequest<{ hospitals: PublicHospital[] }>('/api/v1/public/hospitals')
      .then((res) => setHospitals(res.hospitals ?? []))
      .catch(() => setHospitals([]))
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!dobIso && !age.trim()) {
      setError('Please enter either your date of birth or age.')
      return
    }
    if (!privacyAck) {
      setError('Please acknowledge the privacy and academic prototype notice.')
      return
    }
    setSubmitting(true)
    try {
      const result = await apiRequest('/api/v1/public/registrations/patient', {
        method: 'POST',
        idempotencyKey,
        body: JSON.stringify({
          full_name: fullName,
          dob_iso: dobIso || null,
          age: age.trim() ? Number(age) : null,
          gender,
          mobile_number: mobileNumber,
          email: email || null,
          address,
          city_or_village: cityOrVillage,
          district,
          state: stateName,
          pin_code: pinCode,
          preferred_hospital_id: preferredHospitalId || null,
          emergency_contact_name: emergencyContactName || null,
          emergency_contact_number: emergencyContactNumber || null,
          registration_purpose: purpose,
          brief_health_concern: concern || null,
          privacy_acknowledged: privacyAck,
          idempotency_key: idempotencyKey,
        }),
      })
      navigate('/registration-success', { state: result })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to submit registration right now.')
    } finally {
      setSubmitting(false)
    }
  }

  const inputCls =
    'w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#14243A] placeholder:text-[#94A3B8] focus:border-[#1463DF]'
  const labelCls = 'block text-xs font-semibold text-[#334155] mb-1'

  return (
    <PublicLayout>
      <div className="max-w-3xl mx-auto px-4 sm:px-6 py-10 space-y-6">
        <Link
          to="/register"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#1463DF] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to registration selection
        </Link>

        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-6 sm:p-8 space-y-6">
          <div className="flex items-start gap-3">
            <div className="h-10 w-10 rounded-xl bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center shrink-0">
              <UserPlus className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl sm:text-2xl font-bold text-[#14243A]">
                Patient / General Public Registration
              </h1>
              <p className="text-xs text-[#64748B] mt-1">
                Submit basic contact and assistance details for administrative review. Do not submit
                detailed medical reports or real sensitive patient identifiers in this academic demo.
              </p>
            </div>
          </div>

          {error && (
            <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#DC2626]">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            {/* Personal Information */}
            <fieldset className="space-y-4">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                1. Personal Information
              </legend>
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label htmlFor="pat-name" className={labelCls}>Full name *</label>
                  <input id="pat-name" required value={fullName} onChange={(e) => setFullName(e.target.value)} className={inputCls} placeholder="e.g., Synthetic Demo Resident" />
                </div>
                <div>
                  <label htmlFor="pat-dob" className={labelCls}>Date of birth (or enter Age)</label>
                  <input id="pat-dob" type="date" value={dobIso} onChange={(e) => setDobIso(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="pat-age" className={labelCls}>Age (years)</label>
                  <input id="pat-age" type="number" min={0} max={130} value={age} onChange={(e) => setAge(e.target.value)} className={inputCls} placeholder="e.g., 34" />
                </div>
                <div>
                  <label htmlFor="pat-gender" className={labelCls}>Gender *</label>
                  <select id="pat-gender" value={gender} onChange={(e) => setGender(e.target.value)} className={inputCls}>
                    <option value="M">Male</option>
                    <option value="F">Female</option>
                    <option value="O">Other</option>
                    <option value="PREFER_NOT_TO_SAY">Prefer not to say</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="pat-mobile" className={labelCls}>Mobile number *</label>
                  <input id="pat-mobile" required value={mobileNumber} onChange={(e) => setMobileNumber(e.target.value)} className={inputCls} placeholder="+91-00000-00999 (demo)" />
                  <p className="text-[11px] text-[#64748B] mt-1">Family members may share the same phone number.</p>
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="pat-email" className={labelCls}>Email address (optional)</label>
                  <input id="pat-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} placeholder="name@example.invalid" />
                </div>
              </div>
            </fieldset>

            {/* Location Information */}
            <fieldset className="space-y-4">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                2. Location Information
              </legend>
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label htmlFor="pat-addr" className={labelCls}>Address *</label>
                  <input id="pat-addr" required value={address} onChange={(e) => setAddress(e.target.value)} className={inputCls} placeholder="Street / house number (fictional)" />
                </div>
                <div>
                  <label htmlFor="pat-city" className={labelCls}>City or village *</label>
                  <input id="pat-city" required value={cityOrVillage} onChange={(e) => setCityOrVillage(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="pat-district" className={labelCls}>District *</label>
                  <input id="pat-district" required value={district} onChange={(e) => setDistrict(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="pat-state" className={labelCls}>State *</label>
                  <input id="pat-state" required value={stateName} onChange={(e) => setStateName(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="pat-pin" className={labelCls}>PIN code *</label>
                  <input id="pat-pin" required value={pinCode} onChange={(e) => setPinCode(e.target.value)} className={inputCls} placeholder="508001" />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="pat-hosp" className={labelCls}>Preferred hospital (optional)</label>
                  <select id="pat-hosp" value={preferredHospitalId} onChange={(e) => setPreferredHospitalId(e.target.value)} className={inputCls}>
                    <option value="">No preference / let administrator assign</option>
                    {hospitals.map((h) => (
                      <option key={h.id} value={h.id}>{h.name} ({h.level})</option>
                    ))}
                  </select>
                </div>
              </div>
            </fieldset>

            {/* Additional Information */}
            <fieldset className="space-y-4">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                3. Additional Information
              </legend>
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="pat-ecname" className={labelCls}>Emergency contact name (optional)</label>
                  <input id="pat-ecname" value={emergencyContactName} onChange={(e) => setEmergencyContactName(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="pat-ecnum" className={labelCls}>Emergency contact number (optional)</label>
                  <input id="pat-ecnum" value={emergencyContactNumber} onChange={(e) => setEmergencyContactNumber(e.target.value)} className={inputCls} placeholder="+91-00000-00888" />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="pat-purpose" className={labelCls}>Registration purpose *</label>
                  <select id="pat-purpose" value={purpose} onChange={(e) => setPurpose(e.target.value)} className={inputCls}>
                    <option>General Consultation Request</option>
                    <option>Follow-Up Coordination</option>
                    <option>Referral Assistance Request</option>
                    <option>Preventive / Community Screening</option>
                    <option>Other Healthcare Assistance</option>
                  </select>
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="pat-concern" className={labelCls}>Brief health concern (optional — non-sensitive summary)</label>
                  <textarea id="pat-concern" rows={3} value={concern} onChange={(e) => setConcern(e.target.value)} className={inputCls} placeholder="Short description (avoid uploading or pasting detailed lab records here)." />
                </div>
              </div>
            </fieldset>

            <label className="flex items-start gap-2.5 rounded-xl border border-blue-200 bg-[#EAF3FF] p-3.5 text-xs text-[#123B75] cursor-pointer">
              <input
                type="checkbox"
                checked={privacyAck}
                onChange={(e) => setPrivacyAck(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#1463DF]"
              />
              <span>
                I acknowledge that CareIQ is an academic prototype using synthetic/demo data, submitting
                this form does not create a login account or guarantee clinical care, and this information
                will be reviewed by an authorized administrator. *
              </span>
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <span className="inline-flex items-center gap-1.5 text-[11px] text-[#64748B]">
                <Info className="h-3.5 w-3.5" aria-hidden="true" />
                Status after submit: Pending Review
              </span>
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-[#1463DF] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#104EB5] disabled:opacity-60"
              >
                {submitting ? 'Submitting...' : 'Submit Patient Registration'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </PublicLayout>
  )
}
