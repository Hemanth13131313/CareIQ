import { Link, useLocation } from 'react-router-dom'
import { CheckCircle2, Info, Siren } from 'lucide-react'
import { PublicLayout } from './PublicLayout'

interface SuccessState {
  registration_type?: 'PATIENT' | 'DOCTOR' | 'EMERGENCY'
  reference_code?: string
  case_code?: string
  status?: string
  created_at_utc?: string
  duplicate_replay?: boolean
  note?: string
  warning?: string
}

export function RegistrationSuccessPage() {
  const location = useLocation()
  const state = (location.state ?? {}) as SuccessState
  const code = state.reference_code ?? state.case_code
  const isEmergency = state.registration_type === 'EMERGENCY'

  return (
    <PublicLayout>
      <div className="max-w-xl mx-auto px-4 sm:px-6 py-14">
        <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 space-y-5 text-center">
          <div
            className={`mx-auto h-14 w-14 rounded-full inline-flex items-center justify-center ${
              isEmergency ? 'bg-[#FEF2F2] text-[#DC2626]' : 'bg-emerald-50 text-[#16A34A]'
            }`}
          >
            {isEmergency ? (
              <Siren className="h-7 w-7" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-7 w-7" aria-hidden="true" />
            )}
          </div>

          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold text-[#14243A]">
              {isEmergency ? 'Emergency Request Logged' : 'Registration Submitted'}
            </h1>
            <p className="text-sm text-[#64748B]">
              {state.duplicate_replay
                ? 'This submission was already recorded under the reference number below.'
                : 'Your submission has been saved for administrative review.'}
            </p>
          </div>

          {code ? (
            <div className="rounded-xl border border-[#E2E8F0] bg-[#F5F8FC] p-4 space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                Reference Number
              </div>
              <div className="text-2xl font-bold text-[#123B75] tabular-nums">{code}</div>
              {state.status && (
                <div className="text-xs font-medium text-[#334155]">
                  Current Status: <span className="font-semibold">{state.status.replace(/_/g, ' ')}</span>
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
              No recent submission details were found in this browser tab.
            </div>
          )}

          {state.warning && (
            <div className="rounded-xl border border-red-200 bg-[#FEF2F2] p-3.5 text-xs text-[#DC2626] text-left">
              {state.warning}
            </div>
          )}

          <div className="rounded-xl border border-blue-200 bg-[#EAF3FF] p-3.5 text-xs text-[#123B75] text-left flex items-start gap-2">
            <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#1463DF]" aria-hidden="true" />
            <span>
              {state.note ??
                'No login account or password was created. Please save your reference number for administrative follow-up.'}
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <Link
              to="/"
              className="rounded-lg bg-[#1463DF] px-4 py-2 text-sm font-semibold text-white hover:bg-[#104EB5]"
            >
              Return Home
            </Link>
            <Link
              to="/register"
              className="rounded-lg border border-[#E2E8F0] bg-white px-4 py-2 text-sm font-semibold text-[#14243A] hover:bg-[#F5F8FC]"
            >
              Submit Another Registration
            </Link>
          </div>
        </div>
      </div>
    </PublicLayout>
  )
}
