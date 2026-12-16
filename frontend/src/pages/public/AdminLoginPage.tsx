import { FormEvent, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, Eye, EyeOff, Lock, ShieldAlert } from 'lucide-react'
import { ApiError } from '../../api/client'
import { useAuth } from '../../context/AuthContext'

export function AdminLoginPage() {
  const { auth, login } = useAuth()
  const navigate = useNavigate()
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (auth) {
      navigate('/admin', { replace: true })
    }
  }, [auth, navigate])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!identifier.trim() || !password) {
      setError('Enter both your administrator email/username and password.')
      return
    }
    setSubmitting(true)
    try {
      await login(identifier.trim(), password)
      navigate('/admin', { replace: true })
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to sign in right now. Verify the CareIQ backend is running.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#F5F8FC] flex flex-col justify-between">
      <div className="bg-[#123B75] text-white text-xs px-4 py-2 text-center">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <ShieldAlert className="h-3.5 w-3.5 text-[#93C5FD]" aria-hidden="true" />
          CareIQ Academic Prototype — Authorized Administrator Access Only • Synthetic Data Only
        </span>
      </div>

      <div className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-md space-y-5">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#1463DF] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Return to CareIQ Public Portal
          </Link>

          <div className="rounded-2xl border border-[#E2E8F0] bg-white p-8 shadow-xs space-y-6">
            <div className="flex items-center gap-3">
              <div className="h-11 w-11 rounded-xl bg-[#1463DF] text-white flex items-center justify-center font-bold text-base shadow-xs">
                CIQ
              </div>
              <div>
                <h1 className="text-xl font-bold text-[#123B75]">Administrator Login</h1>
                <p className="text-xs text-[#64748B]">Protected CareIQ Healthcare ERP Console</p>
              </div>
            </div>

            <div className="rounded-lg border border-blue-200 bg-[#EAF3FF] px-3.5 py-2.5 text-xs text-[#123B75]">
              Public patient and doctor registrations do <strong>not</strong> create login accounts.
              Only pre-provisioned administrators may sign in.
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-[#FEF2F2] px-3.5 py-2.5 text-xs font-medium text-[#DC2626]"
              >
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label htmlFor="admin-id" className="block text-xs font-semibold text-[#334155] mb-1">
                  Administrator email or username
                </label>
                <input
                  id="admin-id"
                  type="text"
                  autoComplete="username"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="admin.careiq or admin@demo.careiq.local"
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2.5 text-sm text-[#14243A] placeholder:text-[#94A3B8] focus:border-[#1463DF]"
                />
              </div>

              <div>
                <label htmlFor="admin-pw" className="block text-xs font-semibold text-[#334155] mb-1">
                  Password
                </label>
                <div className="relative">
                  <input
                    id="admin-pw"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter administrator password"
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white pl-3.5 pr-10 py-2.5 text-sm text-[#14243A] placeholder:text-[#94A3B8] focus:border-[#1463DF]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((s) => !s)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[#64748B] hover:text-[#14243A]"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#1463DF] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#104EB5] disabled:opacity-60 transition-colors"
              >
                <Lock className="h-4 w-4" aria-hidden="true" />
                <span>{submitting ? 'Signing in...' : 'Sign In to Admin Console'}</span>
              </button>
            </form>

            <div className="text-[11px] text-[#64748B] text-center border-t border-[#E2E8F0] pt-4">
              Local academic demo administrator setup is documented in <span className="font-semibold">README.md</span>.
              No public administrator sign-up is available.
            </div>
          </div>
        </div>
      </div>

      <div className="py-4 text-center text-[11px] text-[#64748B]">
        CareIQ Healthcare ERP • Academic Prototype
      </div>
    </div>
  )
}
