import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Search, UserPlus } from 'lucide-react'
import { ApiError, apiRequest } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { StatusChip } from '../components/StatusChip'

interface PatientRow {
  id: string
  mrn: string
  full_name: string
  age: number
  sex: string
  preferred_language: string
  known_allergies: string[]
  medical_history: string[]
  origin_hospital_id: string
  updated_at_utc: string
}

export function PatientsPage() {
  const { hasRole } = useAuth()
  const [patients, setPatients] = useState<PatientRow[]>([])
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showCreate, setShowCreate] = useState(false)

  // Intake form state
  const [fullName, setFullName] = useState('')
  const [age, setAge] = useState('45')
  const [sex, setSex] = useState('M')
  const [lang, setLang] = useState('en')
  const [allergies, setAllergies] = useState('')
  const [history, setHistory] = useState('')
  const [complaint, setComplaint] = useState('')
  const [synthConfirmed, setSynthConfirmed] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const canCreate = hasRole('sending_clinician', 'receiving_clinician')

  const loadPatients = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const qs = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
      const res = await apiRequest<{ items: PatientRow[] }>(`/api/v1/patients${qs}`)
      setPatients(res.items)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to fetch patients.')
    } finally {
      setLoading(false)
    }
  }, [search])

  useEffect(() => {
    void loadPatients()
  }, [loadPatients])

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await apiRequest('/api/v1/patients', {
        method: 'POST',
        body: JSON.stringify({
          full_name: fullName,
          age: Number(age),
          sex,
          preferred_language: lang,
          known_allergies: allergies
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          medical_history: history
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          chief_complaint: complaint || 'Initial clinical assessment',
          is_synthetic_confirmed: synthConfirmed,
        }),
      })
      setShowCreate(false)
      setFullName('')
      setAllergies('')
      setHistory('')
      setComplaint('')
      setSynthConfirmed(false)
      await loadPatients()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create patient.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Synthetic Patients Registry</h1>
          <p className="text-sm text-slate-600">
            Shared identity linked across referrals, beds, discrepancies, discharge, and surveillance.
          </p>
        </div>
        {canCreate && (
          <button
            type="button"
            onClick={() => setShowCreate((s) => !s)}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Synthetic Patient
          </button>
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {showCreate && (
        <form
          onSubmit={handleCreate}
          className="rounded-xl border border-teal-200 bg-white p-5 shadow-xs space-y-4"
        >
          <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-teal-700" aria-hidden="true" />
            Create Fictional Patient Record
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div>
              <label htmlFor="pat-name" className="block text-xs font-medium text-slate-700">
                Full Name (Fictional) *
              </label>
              <input
                id="pat-name"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="e.g. Demo Patient Venkat"
              />
            </div>
            <div>
              <label htmlFor="pat-age" className="block text-xs font-medium text-slate-700">
                Age *
              </label>
              <input
                id="pat-age"
                type="number"
                min={0}
                max={130}
                required
                value={age}
                onChange={(e) => setAge(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="pat-sex" className="block text-xs font-medium text-slate-700">
                Sex *
              </label>
              <select
                id="pat-sex"
                value={sex}
                onChange={(e) => setSex(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="M">Male</option>
                <option value="F">Female</option>
                <option value="O">Other</option>
                <option value="UNKNOWN">Unknown</option>
              </select>
            </div>
            <div>
              <label htmlFor="pat-lang" className="block text-xs font-medium text-slate-700">
                Family Status Language
              </label>
              <select
                id="pat-lang"
                value={lang}
                onChange={(e) => setLang(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="en">English</option>
                <option value="te">Telugu (తెలుగు)</option>
              </select>
            </div>
            <div>
              <label htmlFor="pat-allergies" className="block text-xs font-medium text-slate-700">
                Known Allergies (comma-separated)
              </label>
              <input
                id="pat-allergies"
                value={allergies}
                onChange={(e) => setAllergies(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="e.g. Penicillin"
              />
            </div>
            <div>
              <label htmlFor="pat-history" className="block text-xs font-medium text-slate-700">
                Medical History (comma-separated)
              </label>
              <input
                id="pat-history"
                value={history}
                onChange={(e) => setHistory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="e.g. Hypertension, Diabetes"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="pat-cc" className="block text-xs font-medium text-slate-700">
                Chief Complaint
              </label>
              <input
                id="pat-cc"
                value={complaint}
                onChange={(e) => setComplaint(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="e.g. Chest discomfort and shortness of breath"
              />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              required
              checked={synthConfirmed}
              onChange={(e) => setSynthConfirmed(e.target.checked)}
              className="rounded border-slate-300 text-teal-700"
            />
            I confirm this record contains exclusively fictional/synthetic academic data (no real PHI).
          </label>
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
            >
              {submitting ? 'Saving...' : 'Save Patient'}
            </button>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 max-w-md">
        <Search className="h-4 w-4 text-slate-400" aria-hidden="true" />
        <label htmlFor="patient-search" className="sr-only">
          Search patients
        </label>
        <input
          id="patient-search"
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by fictional name or MRN..."
          className="w-full text-sm outline-none"
        />
      </div>

      <div className="rounded-xl border border-slate-200 bg-white overflow-x-auto shadow-xs">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-600">
            <tr>
              <th className="px-4 py-3">Patient</th>
              <th className="px-4 py-3">MRN</th>
              <th className="px-4 py-3">Age / Sex</th>
              <th className="px-4 py-3">Allergies</th>
              <th className="px-4 py-3">Language</th>
              <th className="px-4 py-3">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  Loading patients...
                </td>
              </tr>
            ) : patients.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                  No synthetic patients match your search and hospital scope.
                </td>
              </tr>
            ) : (
              patients.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-navy-900">{p.full_name}</td>
                  <td className="px-4 py-3 tabular-nums text-slate-600">{p.mrn}</td>
                  <td className="px-4 py-3 tabular-nums">
                    {p.age} / {p.sex}
                  </td>
                  <td className="px-4 py-3">
                    {p.known_allergies.length > 0 ? (
                      <StatusChip status="CRITICAL" label={p.known_allergies.join(', ')} />
                    ) : (
                      <span className="text-xs text-slate-500">None recorded</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs uppercase">{p.preferred_language}</td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/admin/patients/${p.id}`}
                      className="text-teal-700 font-medium hover:underline text-xs"
                    >
                      Open Profile
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
