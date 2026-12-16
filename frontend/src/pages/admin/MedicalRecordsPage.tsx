import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, FileSearch, FileStack, Users } from 'lucide-react'
import { apiRequest } from '../../api/client'

interface PatientRow {
  id: string
  mrn: string
  full_name: string
  age: number
  sex: string
  origin_hospital_id: string
}

export function MedicalRecordsPage() {
  const [patients, setPatients] = useState<PatientRow[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiRequest<{ items?: PatientRow[]; patients?: PatientRow[] }>('/api/v1/patients')
      .then((res) => setPatients(res.items ?? res.patients ?? []))
      .catch(() => setPatients([]))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <FileStack className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          Medical Records &amp; Document Extraction Hub
        </h1>
        <p className="text-xs text-[#64748B] mt-0.5">
          Select a synthetic patient chart to upload PDF/image/text reports, run source-cited extraction, or inspect PS-003 record discrepancies.
        </p>
      </div>

      <div className="grid sm:grid-cols-2 gap-4">
        <Link to="/admin/record-review" className="rounded-xl border border-[#E2E8F0] bg-white p-5 hover:border-[#1463DF] flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center">
              <FileSearch className="h-5 w-5" />
            </div>
            <div>
              <div className="font-bold text-sm text-[#14243A]">Open PS-003 Discrepancy Review</div>
              <div className="text-xs text-[#64748B]">Compare conflicting labs, allergies, medications &amp; scans.</div>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-[#64748B]" />
        </Link>
        <Link to="/admin/patients" className="rounded-xl border border-[#E2E8F0] bg-white p-5 hover:border-[#1463DF] flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-lg bg-[#EAF3FF] text-[#1463DF] inline-flex items-center justify-center">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <div className="font-bold text-sm text-[#14243A]">Browse All Synthetic Patients</div>
              <div className="text-xs text-[#64748B]">Upload reports, notes, and observations inside each chart.</div>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-[#64748B]" />
        </Link>
      </div>

      <div className="rounded-xl border border-[#E2E8F0] bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#F5F8FC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px]">
            <tr>
              <th className="px-4 py-3 font-semibold">Patient</th>
              <th className="px-4 py-3 font-semibold">MRN</th>
              <th className="px-4 py-3 font-semibold">Demographics</th>
              <th className="px-4 py-3 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0]">
            {loading ? (
              <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">Loading charts...</td></tr>
            ) : patients.length === 0 ? (
              <tr><td colSpan={4} className="px-4 py-8 text-center text-[#64748B]">No patient charts found.</td></tr>
            ) : (
              patients.map((p) => (
                <tr key={p.id} className="hover:bg-[#F5F8FC]">
                  <td className="px-4 py-3 font-semibold text-[#14243A]">{p.full_name}</td>
                  <td className="px-4 py-3 tabular-nums text-[#64748B]">{p.mrn}</td>
                  <td className="px-4 py-3">{p.age}y / {p.sex}</td>
                  <td className="px-4 py-3 flex gap-3">
                    <Link to={`/admin/patients/${p.id}`} className="font-semibold text-[#1463DF] hover:underline">Upload &amp; Extract</Link>
                    <Link to={`/admin/record-review/${p.id}`} className="font-semibold text-[#123B75] hover:underline">Check Discrepancies</Link>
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
