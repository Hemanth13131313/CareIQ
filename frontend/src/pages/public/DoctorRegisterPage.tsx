import { FormEvent, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ShieldAlert, Stethoscope, Upload } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'
import { PublicLayout } from './PublicLayout'

export function DoctorRegisterPage() {
  const navigate = useNavigate()
  const idempotencyKey = useMemo(
    () => `docreg-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    [],
  )
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [fullName, setFullName] = useState('')
  const [mobileNumber, setMobileNumber] = useState('')
  const [email, setEmail] = useState('')
  const [city, setCity] = useState('')
  const [stateName, setStateName] = useState('')
  const [qualification, setQualification] = useState('')
  const [specialization, setSpecialization] = useState('')
  const [regNo, setRegNo] = useState('')
  const [council, setCouncil] = useState('')
  const [hospitalName, setHospitalName] = useState('')
  const [department, setDepartment] = useState('')
  const [yearsExp, setYearsExp] = useState('0')
  const [profAddress, setProfAddress] = useState('')
  const [availabilityNotes, setAvailabilityNotes] = useState('')
  const [proofFile, setProofFile] = useState<File | null>(null)
  const [privacyAck, setPrivacyAck] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!privacyAck) {
      setError('Please acknowledge the privacy and academic verification notice.')
      return
    }
    if (proofFile && proofFile.size > 5 * 1024 * 1024) {
      setError('Proof document must be 5 MB or smaller.')
      return
    }
    setSubmitting(true)
    try {
      const form = new FormData()
      form.append('full_name', fullName)
      form.append('mobile_number', mobileNumber)
      form.append('email', email)
      form.append('city', city)
      form.append('state', stateName)
      form.append('qualification', qualification)
      form.append('specialization', specialization)
      form.append('medical_registration_number', regNo)
      form.append('registration_council', council)
      form.append('hospital_or_clinic_name', hospitalName)
      form.append('department', department)
      form.append('years_experience', yearsExp)
      form.append('professional_address', profAddress)
      form.append('availability_notes', availabilityNotes)
      form.append('privacy_acknowledged', String(privacyAck))
      form.append('idempotency_key', idempotencyKey)
      if (proofFile) {
        form.append('proof_document', proofFile)
      }

      const result = await apiRequest('/api/v1/public/registrations/doctor', {
        method: 'POST',
        idempotencyKey,
        isFormData: true,
        body: form,
      })
      navigate('/registration-success', { state: result })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to submit doctor registration.')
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
              <Stethoscope className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl sm:text-2xl font-bold text-[#14243A]">Doctor Registration</h1>
              <p className="text-xs text-[#64748B] mt-1">
                Submit professional details for administrative review and inclusion in the CareIQ demo
                doctor directory. This does not create a login account.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-900 flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-[#D97706]" aria-hidden="true" />
            <span>
              Approval represents an administrative review within this academic prototype only. CareIQ is
              not connected to an official medical council registry.
            </span>
          </div>

          {error && (
            <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#DC2626]">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <fieldset className="space-y-4">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                1. Personal Information
              </legend>
              <div className="grid sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label htmlFor="doc-name" className={labelCls}>Full name *</label>
                  <input id="doc-name" required value={fullName} onChange={(e) => setFullName(e.target.value)} className={inputCls} placeholder="Dr. Demo Clinician" />
                </div>
                <div>
                  <label htmlFor="doc-mobile" className={labelCls}>Mobile number *</label>
                  <input id="doc-mobile" required value={mobileNumber} onChange={(e) => setMobileNumber(e.target.value)} className={inputCls} placeholder="+91-00000-00399" />
                </div>
                <div>
                  <label htmlFor="doc-email" className={labelCls}>Professional email *</label>
                  <input id="doc-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} placeholder="doctor@example.invalid" />
                </div>
                <div>
                  <label htmlFor="doc-city" className={labelCls}>City *</label>
                  <input id="doc-city" required value={city} onChange={(e) => setCity(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="doc-state" className={labelCls}>State *</label>
                  <input id="doc-state" required value={stateName} onChange={(e) => setStateName(e.target.value)} className={inputCls} />
                </div>
              </div>
            </fieldset>

            <fieldset className="space-y-4">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                2. Professional Credentials
              </legend>
              <div className="grid sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor="doc-qual" className={labelCls}>Medical qualification *</label>
                  <input id="doc-qual" required value={qualification} onChange={(e) => setQualification(e.target.value)} className={inputCls} placeholder="MBBS, MD" />
                </div>
                <div>
                  <label htmlFor="doc-spec" className={labelCls}>Specialization *</label>
                  <input id="doc-spec" required value={specialization} onChange={(e) => setSpecialization(e.target.value)} className={inputCls} placeholder="Cardiology / General Medicine" />
                </div>
                <div>
                  <label htmlFor="doc-regno" className={labelCls}>Medical registration number *</label>
                  <input id="doc-regno" required value={regNo} onChange={(e) => setRegNo(e.target.value)} className={inputCls} placeholder="DEMO-TSMC-XXXX" />
                </div>
                <div>
                  <label htmlFor="doc-council" className={labelCls}>Registration council / authority *</label>
                  <input id="doc-council" required value={council} onChange={(e) => setCouncil(e.target.value)} className={inputCls} placeholder="Academic Demo Council" />
                </div>
                <div>
                  <label htmlFor="doc-hosp" className={labelCls}>Hospital or clinic name *</label>
                  <input id="doc-hosp" required value={hospitalName} onChange={(e) => setHospitalName(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="doc-dept" className={labelCls}>Department *</label>
                  <input id="doc-dept" required value={department} onChange={(e) => setDepartment(e.target.value)} className={inputCls} placeholder="CARDIOLOGY / GENERAL" />
                </div>
                <div>
                  <label htmlFor="doc-exp" className={labelCls}>Years of experience *</label>
                  <input id="doc-exp" type="number" min={0} max={80} required value={yearsExp} onChange={(e) => setYearsExp(e.target.value)} className={inputCls} />
                </div>
                <div>
                  <label htmlFor="doc-avail" className={labelCls}>Availability / consultation info (optional)</label>
                  <input id="doc-avail" value={availabilityNotes} onChange={(e) => setAvailabilityNotes(e.target.value)} className={inputCls} placeholder="Mon–Fri 09:00–13:00" />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="doc-addr" className={labelCls}>Professional address *</label>
                  <textarea id="doc-addr" required rows={2} value={profAddress} onChange={(e) => setProfAddress(e.target.value)} className={inputCls} />
                </div>
              </div>
            </fieldset>

            <fieldset className="space-y-2">
              <legend className="text-sm font-bold text-[#123B75] border-b border-[#E2E8F0] pb-1.5 w-full">
                3. Supporting Proof Document (Optional, Private)
              </legend>
              <label className="flex items-center justify-between gap-3 rounded-xl border border-dashed border-[#CBD5E1] bg-[#F5F8FC] px-4 py-3.5 cursor-pointer hover:border-[#1463DF]">
                <span className="flex items-center gap-2.5 text-xs text-[#334155]">
                  <Upload className="h-4 w-4 text-[#1463DF]" aria-hidden="true" />
                  <span>
                    {proofFile
                      ? `${proofFile.name} (${(proofFile.size / 1024).toFixed(1)} KB)`
                      : 'Upload qualification or registration proof (PDF, PNG, JPG — max 5 MB)'}
                  </span>
                </span>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  className="sr-only"
                  onChange={(e) => setProofFile(e.target.files?.[0] ?? null)}
                />
                <span className="text-xs font-semibold text-[#1463DF]">Choose file</span>
              </label>
              <p className="text-[11px] text-[#64748B]">
                Uploaded files are stored privately and accessible only to authenticated administrators.
              </p>
            </fieldset>

            <label className="flex items-start gap-2.5 rounded-xl border border-blue-200 bg-[#EAF3FF] p-3.5 text-xs text-[#123B75] cursor-pointer">
              <input
                type="checkbox"
                checked={privacyAck}
                onChange={(e) => setPrivacyAck(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-[#1463DF]"
              />
              <span>
                I acknowledge this academic prototype submission does not create a doctor login account
                and will undergo administrative review only (no live medical council lookup). *
              </span>
            </label>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={submitting}
                className="rounded-lg bg-[#1463DF] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#104EB5] disabled:opacity-60"
              >
                {submitting ? 'Submitting...' : 'Submit for Verification'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </PublicLayout>
  )
}
