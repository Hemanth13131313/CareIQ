import { FormEvent, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BedDouble, FlaskConical, HeartPulse } from 'lucide-react'
import { ApiError, apiRequest } from '../../api/client'

interface VersionOption {
  version_key: string
  artifact_path: string
  exists: boolean
  sha256: string | null
  display_name: string
}

export function AILabPage() {
  const [heartVersions, setHeartVersions] = useState<VersionOption[]>([])
  const [bedVersions, setBedVersions] = useState<VersionOption[]>([])
  const [heartVer, setHeartVer] = useState<string>('v1')
  const [bedVer, setBedVer] = useState<string>('v1')
  const [thresholdMode, setThresholdMode] = useState<'default' | 'youden' | 'screening_sens85'>('default')

  const [heartForm, setHeartForm] = useState<Record<string, string>>({
    age: '58', sex: '1', cp: '2', trestbps: '140', chol: '245', fbs: '0', restecg: '1',
    thalach: '132', exang: '1', oldpeak: '1.8', slope: '2', ca: '1', thal: '7',
  })
  const [heartRes, setHeartRes] = useState<{
    model_version: string
    model_name: string
    artifact_path: string
    artifact_sha256: string
    threshold_used: number
    threshold_mode: string
    clean_impossible_zeros_applied: boolean
    missing_features_supplied: string[]
    positive_probability: number
    predicted_class: number
    interpretation: string
    disclaimer: string
  } | null>(null)

  const [bedForm, setBedForm] = useState({
    current_occ: 12, planned_adm: 2, emergencies: 2, expected_disch: 1, capacity: 16, is_weekend: false,
  })
  const [bedRes, setBedRes] = useState<{
    model_version: string
    model_id: string
    artifact_path: string
    artifact_sha256: string
    raw_predicted_demand: number
    predicted_next_day_occupancy: number
    projected_shortage_unclamped: number
    disclaimer: string
  } | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    apiRequest<{
      active_versions?: { heart: string; bed: string }
      available_heart_versions?: VersionOption[]
      available_bed_versions?: VersionOption[]
    }>('/api/v1/intelligence/models')
      .then((r) => {
        if (r.active_versions) {
          setHeartVer(r.active_versions.heart)
          setBedVer(r.active_versions.bed)
        }
        setHeartVersions(r.available_heart_versions ?? [])
        setBedVersions(r.available_bed_versions ?? [])
      })
      .catch(() => {})
  }, [])

  const runHeart = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    try {
      const payload: Record<string, unknown> = {
        model_version: heartVer,
        threshold_mode: thresholdMode,
      }
      for (const [k, v] of Object.entries(heartForm)) {
        payload[k] = v.trim() === '' ? null : Number(v)
      }
      const res = await apiRequest('/api/v1/intelligence/lab/heart-predict', { method: 'POST', body: JSON.stringify(payload) })
      setHeartRes(res)
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Heart model prediction failed.')
    }
  }

  const runBed = async (e: FormEvent) => {
    e.preventDefault()
    setErr(null)
    try {
      const res = await apiRequest('/api/v1/intelligence/lab/bed-ridge-predict', {
        method: 'POST',
        body: JSON.stringify({ ...bedForm, model_version: bedVer }),
      })
      setBedRes(res)
    } catch (e2) {
      setErr(e2 instanceof ApiError ? e2.message : 'Bed forecast prediction failed.')
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <FlaskConical className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          AI Intelligence Lab (Versioned Live ML Inference)
        </h1>
        <p className="text-xs text-[#64748B]">
          Execute real trained ML pipelines directly on modified inputs with rollback-safe version selection. Displays exact active artifact &amp; SHA-256. For document extraction &amp; discrepancy testing, visit <Link to="/admin/medical-records" className="text-[#1463DF] underline font-semibold">Medical Records</Link>.
        </p>
      </div>

      {err && <div role="alert" className="rounded-lg border border-red-200 bg-[#FEF2F2] px-4 py-2.5 text-xs font-medium text-[#DC2626]">{err}</div>}

      <div className="grid lg:grid-cols-2 gap-5">
        {/* Heart Disease ML Inference */}
        <form onSubmit={runHeart} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4 text-xs">
          <div className="flex items-center gap-2 font-bold text-sm text-[#123B75]">
            <HeartPulse className="h-4.5 w-4.5 text-[#1463DF]" />
            Research Track B: UCI Heart Disease Model
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <label>
              <span className="text-[10px] font-semibold text-[#64748B] uppercase">Model Version (Rollback)</span>
              <select value={heartVer} onChange={(e) => setHeartVer(e.target.value)} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2 py-1.5 bg-white">
                {heartVersions.length > 0 ? heartVersions.map((v) => (
                  <option key={v.version_key} value={v.version_key} disabled={!v.exists}>
                    {v.version_key.toUpperCase()} — {v.exists ? v.artifact_path : 'missing'}
                  </option>
                )) : <option value={heartVer}>{heartVer.toUpperCase()}</option>}
              </select>
            </label>
            <label>
              <span className="text-[10px] font-semibold text-[#64748B] uppercase">Decision Threshold</span>
              <select value={thresholdMode} onChange={(e) => setThresholdMode(e.target.value as 'default' | 'youden' | 'screening_sens85')} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2 py-1.5 bg-white">
                <option value="default">Model Default</option>
                <option value="youden">Youden J (v3 nested)</option>
                <option value="screening_sens85">Screening Sens ≥85% (v3 nested)</option>
              </select>
            </label>
          </div>
          <p className="text-[10px] text-[#64748B]">Leave optional lab fields (e.g., <code>ca</code>, <code>thal</code>, <code>slope</code>) blank to test missing-value imputation on v2/v3.</p>
          <div className="grid grid-cols-3 gap-2.5">
            {Object.entries(heartForm).map(([k, v]) => (
              <label key={k} className="block">
                <span className="text-[10px] font-semibold text-[#64748B] uppercase">{k}</span>
                <input
                  type="number"
                  step="any"
                  value={v}
                  onChange={(e) => setHeartForm({ ...heartForm, [k]: e.target.value })}
                  className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2 py-1.5 tabular-nums"
                />
              </label>
            ))}
          </div>
          <button type="submit" className="rounded-lg bg-[#1463DF] px-4 py-2 font-semibold text-white hover:bg-[#104EB5]">
            Run Real Model Inference
          </button>
          {heartRes && (
            <div className="rounded-lg border border-blue-200 bg-[#EAF3FF] p-3 space-y-1">
              <div className="font-bold text-[#123B75]">
                [{heartRes.model_version.toUpperCase()}] {heartRes.model_name} • P(positive) = {(heartRes.positive_probability * 100).toFixed(1)}% (thr {heartRes.threshold_used})
              </div>
              <div>Class: <strong>{heartRes.predicted_class === 1 ? 'Elevated (1)' : 'Lower (0)'}</strong> — {heartRes.interpretation}</div>
              <div className="font-mono text-[10px] text-[#334155]">
                {heartRes.artifact_path} • SHA-256: {heartRes.artifact_sha256.slice(0, 16)}…
                {heartRes.clean_impossible_zeros_applied ? ' • Zero-cleaned' : ''}
                {heartRes.missing_features_supplied.length > 0 ? ` • Imputed: ${heartRes.missing_features_supplied.join(', ')}` : ''}
              </div>
              <div className="text-[10px] text-[#64748B]">{heartRes.disclaimer}</div>
            </div>
          )}
        </form>

        {/* Bed Forecast Ridge ML Inference */}
        <form onSubmit={runBed} className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4 text-xs">
          <div className="flex items-center gap-2 font-bold text-sm text-[#123B75]">
            <BedDouble className="h-4.5 w-4.5 text-[#1463DF]" />
            PS-002 Ridge Next-Day ICU Occupancy Model
          </div>
          <label className="block">
            <span className="text-[10px] font-semibold text-[#64748B] uppercase">Model Version (Rollback)</span>
            <select value={bedVer} onChange={(e) => setBedVer(e.target.value)} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2 py-1.5 bg-white">
              {bedVersions.length > 0 ? bedVersions.map((v) => (
                <option key={v.version_key} value={v.version_key} disabled={!v.exists}>
                  {v.version_key.toUpperCase()} — {v.exists ? v.artifact_path : 'missing'}
                </option>
              )) : <option value={bedVer}>{bedVer.toUpperCase()}</option>}
            </select>
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label><span className="text-[10px] font-semibold text-[#64748B]">Current Occupied</span><input type="number" value={bedForm.current_occ} onChange={(e) => setBedForm({ ...bedForm, current_occ: Number(e.target.value) })} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2.5 py-1.5" /></label>
            <label><span className="text-[10px] font-semibold text-[#64748B]">Planned Admissions</span><input type="number" value={bedForm.planned_adm} onChange={(e) => setBedForm({ ...bedForm, planned_adm: Number(e.target.value) })} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2.5 py-1.5" /></label>
            <label><span className="text-[10px] font-semibold text-[#64748B]">Expected Emergencies</span><input type="number" value={bedForm.emergencies} onChange={(e) => setBedForm({ ...bedForm, emergencies: Number(e.target.value) })} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2.5 py-1.5" /></label>
            <label><span className="text-[10px] font-semibold text-[#64748B]">Expected Discharges</span><input type="number" value={bedForm.expected_disch} onChange={(e) => setBedForm({ ...bedForm, expected_disch: Number(e.target.value) })} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2.5 py-1.5" /></label>
            <label><span className="text-[10px] font-semibold text-[#64748B]">Usable Capacity</span><input type="number" value={bedForm.capacity} onChange={(e) => setBedForm({ ...bedForm, capacity: Number(e.target.value) })} className="w-full mt-0.5 rounded border border-[#E2E8F0] px-2.5 py-1.5" /></label>
            <label className="inline-flex items-center gap-2 pt-4"><input type="checkbox" checked={bedForm.is_weekend} onChange={(e) => setBedForm({ ...bedForm, is_weekend: e.target.checked })} /> Weekend indicator</label>
          </div>
          <button type="submit" className="rounded-lg bg-[#1463DF] px-4 py-2 font-semibold text-white hover:bg-[#104EB5]">
            Predict Next-Day Occupancy
          </button>
          {bedRes && (
            <div className="rounded-lg border border-blue-200 bg-[#EAF3FF] p-3 space-y-1">
              <div className="font-bold text-[#123B75]">[{bedRes.model_version.toUpperCase()}] Predicted Occupancy: {bedRes.predicted_next_day_occupancy} beds (raw: {bedRes.raw_predicted_demand}, shortage: {bedRes.projected_shortage_unclamped})</div>
              <div className="font-mono text-[10px] text-[#334155]">{bedRes.artifact_path} • SHA-256: {bedRes.artifact_sha256.slice(0, 16)}…</div>
              <div className="text-[10px] text-[#64748B]">{bedRes.disclaimer}</div>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
