import { Link } from 'react-router-dom'
import { ArrowRight, Info, Stethoscope, UserPlus } from 'lucide-react'
import { PublicLayout } from './PublicLayout'

export function RegisterChoicePage() {
  return (
    <PublicLayout>
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-8">
        <div className="text-center space-y-2">
          <h1 className="text-2xl sm:text-3xl font-bold text-[#14243A]">Choose Registration Type</h1>
          <p className="text-sm text-[#64748B] max-w-xl mx-auto">
            Select the appropriate public registration form below. Submissions are reviewed by CareIQ
            administrators within this academic prototype.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-6">
          <Link
            to="/register/patient"
            className="group rounded-2xl border border-[#E2E8F0] bg-white p-7 hover:border-[#1463DF] hover:shadow-sm transition-all flex flex-col justify-between gap-6"
          >
            <div className="space-y-4">
              <div className="h-12 w-12 rounded-xl bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center">
                <UserPlus className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-lg font-bold text-[#14243A]">
                  Patient / General Public Registration
                </h2>
                <p className="text-sm text-[#64748B] leading-relaxed">
                  Register your details or submit a healthcare assistance request.
                </p>
              </div>
              <ul className="text-xs text-[#64748B] space-y-1.5 list-disc pl-4">
                <li>Generates a unique registration reference number</li>
                <li>Family members may share the same mobile number</li>
                <li>No sensitive medical documents required on public form</li>
              </ul>
            </div>
            <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#1463DF] group-hover:translate-x-0.5 transition-transform">
              <span>Continue to Patient Registration</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </div>
          </Link>

          <Link
            to="/register/doctor"
            className="group rounded-2xl border border-[#E2E8F0] bg-white p-7 hover:border-[#1463DF] hover:shadow-sm transition-all flex flex-col justify-between gap-6"
          >
            <div className="space-y-4">
              <div className="h-12 w-12 rounded-xl bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center">
                <Stethoscope className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-lg font-bold text-[#14243A]">Doctor Registration</h2>
                <p className="text-sm text-[#64748B] leading-relaxed">
                  Register your professional information for verification and inclusion in the CareIQ
                  healthcare network.
                </p>
              </div>
              <ul className="text-xs text-[#64748B] space-y-1.5 list-disc pl-4">
                <li>Optional private qualification proof upload (PDF/PNG/JPG)</li>
                <li>Enters Pending Verification for administrative review</li>
                <li>Not connected to an official medical council registry</li>
              </ul>
            </div>
            <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#1463DF] group-hover:translate-x-0.5 transition-transform">
              <span>Continue to Doctor Registration</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </div>
          </Link>
        </div>

        <div className="rounded-xl border border-blue-200 bg-[#EAF3FF] px-4 py-3 text-xs text-[#123B75] flex items-start gap-2.5">
          <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#1463DF]" aria-hidden="true" />
          <span>
            <strong>Important:</strong> Public registrations are data submission workflows only. They do
            <strong> not </strong> automatically create login accounts, passwords, or dashboard access.
            Only authorized CareIQ administrators can sign in.
          </span>
        </div>
      </div>
    </PublicLayout>
  )
}
