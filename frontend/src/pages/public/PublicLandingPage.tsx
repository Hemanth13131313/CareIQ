import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  BedDouble,
  ClipboardCheck,
  FileSearch,
  Send,
  ShieldCheck,
  Siren,
  Stethoscope,
  UserPlus,
} from 'lucide-react'
import { PublicLayout } from './PublicLayout'

const CAPABILITIES = [
  {
    code: 'PS-001',
    title: 'Smart Referral & Transfer',
    desc: 'Structured patient summaries, rule-guided priority recommendations, hospital capability matching, and counter-referral tracking.',
    icon: Send,
  },
  {
    code: 'PS-002',
    title: 'Bed Allocation Intelligence',
    desc: 'Department-level bed tracking, atomic reservation controls, and transparent 1-day / 7-day demand forecasting.',
    icon: BedDouble,
  },
  {
    code: 'PS-003',
    title: 'Report Discrepancy Detector',
    desc: 'Source-cited extraction and deterministic comparison across uploaded clinical documents with mandatory human review.',
    icon: FileSearch,
  },
  {
    code: 'PS9',
    title: 'Discharge Readiness',
    desc: 'Hard-gated investigation, medication, instruction, and follow-up checklists with bilingual draft summaries.',
    icon: ClipboardCheck,
  },
  {
    code: 'PS10',
    title: 'Infection Surveillance',
    desc: 'Ward-level event monitoring and explainable temporal cluster detection for early human investigation.',
    icon: Activity,
  },
  {
    code: 'CR-05',
    title: 'Emergency & Directory Intake',
    desc: 'Dedicated emergency request workflow, authorized ambulance contact directory, and admin-reviewed registrations.',
    icon: Siren,
  },
]

export function PublicLandingPage() {
  return (
    <PublicLayout>
      {/* Hero Section */}
      <section className="bg-white border-b border-[#E2E8F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14 lg:py-20 grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-[#EAF3FF] px-3 py-1 text-xs font-semibold text-[#123B75]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#1463DF]" aria-hidden="true" />
              CareIQ Healthcare Intelligence &amp; Hospital Coordination Platform
            </span>
            <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-bold tracking-tight text-[#14243A] leading-tight">
              Coordinated hospital referrals, bed intelligence, and safe clinical handoffs.
            </h1>
            <p className="text-base text-[#64748B] max-w-2xl leading-relaxed">
              Submit a public patient assistance registration, register as a healthcare professional for
              administrative directory review, or view authorized demonstration emergency contact
              information. Clinical data and hospital operations remain strictly restricted to authorized
              administrators.
            </p>
            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to="/register/patient"
                className="inline-flex items-center gap-2 rounded-lg bg-[#1463DF] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#104EB5] transition-colors"
              >
                <UserPlus className="h-4 w-4" aria-hidden="true" />
                <span>Patient Registration</span>
              </Link>
              <Link
                to="/register/doctor"
                className="inline-flex items-center gap-2 rounded-lg border border-[#1463DF] bg-white px-5 py-2.5 text-sm font-semibold text-[#1463DF] hover:bg-[#EAF3FF] transition-colors"
              >
                <Stethoscope className="h-4 w-4" aria-hidden="true" />
                <span>Doctor Registration</span>
              </Link>
              <Link
                to="/emergency"
                className="inline-flex items-center gap-2 rounded-lg border border-red-200 bg-[#FEF2F2] px-5 py-2.5 text-sm font-semibold text-[#DC2626] hover:bg-red-100 transition-colors"
              >
                <Siren className="h-4 w-4" aria-hidden="true" />
                <span>Emergency Assistance</span>
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="rounded-2xl border border-[#E2E8F0] bg-[#F5F8FC] p-6 space-y-4">
              <div className="text-sm font-bold text-[#123B75]">Public Services</div>
              <Link
                to="/register/patient"
                className="block rounded-xl border border-[#E2E8F0] bg-white p-4 hover:border-[#1463DF] transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 font-semibold text-sm text-[#14243A]">
                    <UserPlus className="h-4 w-4 text-[#1463DF]" aria-hidden="true" />
                    Patient / General Public
                  </span>
                  <ArrowRight className="h-4 w-4 text-[#64748B]" aria-hidden="true" />
                </div>
                <p className="text-xs text-[#64748B] mt-1.5">
                  Register details or request healthcare assistance. Reviewed by an administrator — no login created.
                </p>
              </Link>

              <Link
                to="/register/doctor"
                className="block rounded-xl border border-[#E2E8F0] bg-white p-4 hover:border-[#1463DF] transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 font-semibold text-sm text-[#14243A]">
                    <Stethoscope className="h-4 w-4 text-[#1463DF]" aria-hidden="true" />
                    Doctor Network Registration
                  </span>
                  <ArrowRight className="h-4 w-4 text-[#64748B]" aria-hidden="true" />
                </div>
                <p className="text-xs text-[#64748B] mt-1.5">
                  Submit professional credentials for administrative directory verification (academic prototype).
                </p>
              </Link>

              <Link
                to="/emergency"
                className="block rounded-xl border border-red-200 bg-[#FEF2F2] p-4 hover:border-[#DC2626] transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 font-semibold text-sm text-[#DC2626]">
                    <Siren className="h-4 w-4" aria-hidden="true" />
                    Emergency Contact &amp; Request
                  </span>
                  <ArrowRight className="h-4 w-4 text-[#DC2626]" aria-hidden="true" />
                </div>
                <p className="text-xs text-red-800/90 mt-1.5">
                  View official emergency guidance (112 / 108) and submit a logged assistance request.
                </p>
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities Grid */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-14 space-y-8">
        <div className="space-y-2 max-w-2xl">
          <h2 className="text-2xl font-bold text-[#14243A]">Integrated CareIQ Modules</h2>
          <p className="text-sm text-[#64748B]">
            Authorized hospital administrators operate all five core CareIQ clinical modules alongside
            public registration intake, ambulance directory coordination, and emergency case tracking.
          </p>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {CAPABILITIES.map((c) => {
            const Icon = c.icon
            return (
              <div
                key={c.code}
                className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <div
                    className={`h-9 w-9 rounded-lg inline-flex items-center justify-center ${
                      c.code === 'CR-05'
                        ? 'bg-[#FEF2F2] text-[#DC2626]'
                        : 'bg-[#EAF3FF] text-[#1463DF]'
                    }`}
                  >
                    <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                  </div>
                  <span className="text-[11px] font-semibold text-[#64748B]">{c.code}</span>
                </div>
                <h3 className="text-sm font-bold text-[#14243A]">{c.title}</h3>
                <p className="text-xs text-[#64748B] leading-relaxed">{c.desc}</p>
              </div>
            )
          })}
        </div>
      </section>
    </PublicLayout>
  )
}
