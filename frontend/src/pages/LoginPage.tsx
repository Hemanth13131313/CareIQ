import { FormEvent, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Lock, ShieldAlert } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'

interface DemoAccount {
  username: string
  label: string
}

export function LoginPage() {
  const { auth, login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([])
  const [demoMode, setDemoMode] = useState(false)

  useEffect(() => {
    if (auth) {
      navigate('/', { replace: true })
    }
  }, [auth, navigate])

  useEffect(() => {
    apiRequest<{ demo_mode: boolean; accounts: DemoAccount[] }>('/api/v1/auth/demo-accounts')
      .then((res) => {
        setDemoMode(res.demo_mode)
        setDemoAccounts(res.accounts)
      })
      .catch(() => {})
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login(username.trim(), password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#f4f6f9] flex flex-col">
      <div className="bg-navy-900 text-slate-100 text-xs px-4 py-2 flex items-center justify-center gap-2">
        <ShieldAlert className="h-4 w-4 text-teal-400 shrink-0" aria-hidden="true" />
        <span>
          ACADEMIC PROTOTYPE — SYNTHETIC DATA ONLY • Do not enter real patient records.
        </span>
      </div>

      <div className="flex-1 flex items-center justify-center p-4">
        <div className="w-full max-w-4xl grid md:grid-cols-2 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="bg-navy-800 text-white p-8 flex flex-col justify-between">
            <div>
              <div className="inline-flex items-center gap-2.5">
                <div className="h-10 w-10 rounded-xl bg-teal-600 flex items-center justify-center font-bold">
                  CIQ
                </div>
                <div>
                  <h1 className="text-xl font-bold tracking-tight">CareIQ</h1>
                  <p className="text-xs text-slate-300">Smart Healthcare Decision-Support</p>
                </div>
              </div>
              <p className="mt-6 text-sm text-slate-200 leading-relaxed">
                Unified academic platform connecting five operational modules around a single
                synthetic patient identity:
              </p>
              <ul className="mt-4 space-y-2 text-xs text-slate-200">
                <li>• <strong>PS-001:</strong> Smart Referral &amp; Counter-Referral</li>
                <li>• <strong>PS-002:</strong> Bed Allocation Intelligence &amp; 7-Day Forecast</li>
                <li>• <strong>PS-003:</strong> Report Discrepancy &amp; Before You Act Check</li>
                <li>• <strong>PS9:</strong> Discharge Readiness Checker</li>
                <li>• <strong>PS10:</strong> Infection Control Surveillance</li>
              </ul>
            </div>
            <p className="mt-8 text-[11px] text-slate-300 border-t border-navy-700 pt-4">
              Clinicians always make the final call. AI outputs are drafts grounded in extracted
              evidence — never autonomous medical orders.
            </p>
          </div>

          <div className="p-8">
            <h2 className="text-lg font-semibold text-navy-900 flex items-center gap-2">
              <Lock className="h-4 w-4 text-teal-700" aria-hidden="true" />
              Sign in to CareIQ
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Use your assigned hospital role account (loopback local session).
            </p>

            {error && (
              <div
                role="alert"
                className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
              >
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <div>
                <label htmlFor="username" className="block text-xs font-medium text-slate-700">
                  Username
                </label>
                <input
                  id="username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:ring-1 focus:ring-teal-600"
                  placeholder="e.g. dr.sender"
                />
              </div>
              <div>
                <label htmlFor="password" className="block text-xs font-medium text-slate-700">
                  Password
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:ring-1 focus:ring-teal-600"
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-60"
              >
                {submitting ? 'Signing in...' : 'Sign in'}
              </button>
            </form>

            {demoMode && demoAccounts.length > 0 && (
              <div className="mt-6 border-t border-slate-200 pt-4">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  Fictional Demo Accounts (Click to fill username)
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  Passwords are documented in <code>README.md</code> (never auto-embedded outside local demo guide).
                </p>
                <div className="mt-2 grid grid-cols-1 gap-1.5">
                  {demoAccounts.map((acc) => (
                    <button
                      key={acc.username}
                      type="button"
                      onClick={() => setUsername(acc.username)}
                      className="text-left rounded-md border border-slate-200 px-2.5 py-1.5 text-xs hover:border-teal-500 hover:bg-teal-50"
                    >
                      <span className="font-semibold text-navy-900">{acc.username}</span>
                      <span className="text-slate-600"> — {acc.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
