import { useEffect, useState } from 'react'
import { BarChart3 } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiRequest } from '../../api/client'

interface HeartModelMetrics {
  precision: number
  sensitivity_recall: number
  specificity: number
  f1: number
  roc_auc: number
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number }
  roc_curve: { fpr: number; tpr: number }[]
}

interface EvalPayload {
  core_eval: Record<string, any> | null
  bed_forecast_ml: {
    persistence_baseline: { mae: number; rmse: number }
    ridge_model: { mae: number; rmse: number }
    series: { day: number; actual: number; persistence: number; ridge_pred: number }[]
    split: { train_n: number; test_n: number }
  } | null
  heart_disease_ml: {
    dataset: { name: string; n_samples: number; license: string }
    split: { train_n: number; test_n: number }
    selected_model: string
    models: Record<string, HeartModelMetrics>
    limitations: string[]
  } | null
  honesty_notice: string
}

export function EvaluationCenterPage() {
  const [data, setData] = useState<EvalPayload | null>(null)

  useEffect(() => {
    apiRequest<EvalPayload>('/api/v1/intelligence/evaluations')
      .then((r) => setData(r))
      .catch(() => {})
  }, [])

  const heartBest = data?.heart_disease_ml?.models[data.heart_disease_ml.selected_model]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-[#14243A] flex items-center gap-2">
          <BarChart3 className="h-5 w-5 text-[#1463DF]" aria-hidden="true" />
          Model Evaluation Center
        </h1>
        <p className="text-xs text-[#64748B]">{data?.honesty_notice ?? 'Loading evaluation artifacts...'}</p>
      </div>

      {/* UCI Heart Disease Evaluation */}
      {data?.heart_disease_ml && heartBest && (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          <div>
            <h2 className="text-sm font-bold text-[#123B75]">
              Research Track B — {data.heart_disease_ml.dataset.name} (n={data.heart_disease_ml.dataset.n_samples}, Train={data.heart_disease_ml.split.train_n} / Test={data.heart_disease_ml.split.test_n})
            </h2>
            <p className="text-[11px] text-[#64748B]">Selected model: <strong>{data.heart_disease_ml.selected_model}</strong> • License: {data.heart_disease_ml.dataset.license}</p>
          </div>

          <div className="grid lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 overflow-x-auto">
              <table className="w-full text-left text-xs border border-[#E2E8F0]">
                <thead className="bg-[#F5F8FC] text-[#64748B] uppercase text-[10px]">
                  <tr>
                    <th className="px-3 py-2">Model</th>
                    <th className="px-3 py-2">Precision</th>
                    <th className="px-3 py-2">Sensitivity</th>
                    <th className="px-3 py-2">Specificity</th>
                    <th className="px-3 py-2">F1</th>
                    <th className="px-3 py-2">ROC-AUC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] tabular-nums">
                  {Object.entries(data.heart_disease_ml.models).map(([name, m]) => (
                    <tr key={name} className={name === data.heart_disease_ml!.selected_model ? 'bg-[#EAF3FF]/50 font-semibold' : ''}>
                      <td className="px-3 py-2">{name}</td>
                      <td className="px-3 py-2">{m.precision}</td>
                      <td className="px-3 py-2">{m.sensitivity_recall}</td>
                      <td className="px-3 py-2">{m.specificity}</td>
                      <td className="px-3 py-2">{m.f1}</td>
                      <td className="px-3 py-2">{m.roc_auc}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="mt-4 grid grid-cols-2 gap-2 max-w-xs text-xs text-center">
                <div className="rounded bg-emerald-50 border border-emerald-200 p-3"><strong>TN: {heartBest.confusion_matrix.tn}</strong><div className="text-[10px] text-[#64748B]">True Neg</div></div>
                <div className="rounded bg-amber-50 border border-amber-200 p-3"><strong>FP: {heartBest.confusion_matrix.fp}</strong><div className="text-[10px] text-[#64748B]">False Pos</div></div>
                <div className="rounded bg-red-50 border border-red-200 p-3"><strong>FN: {heartBest.confusion_matrix.fn}</strong><div className="text-[10px] text-[#64748B]">False Neg</div></div>
                <div className="rounded bg-[#EAF3FF] border border-blue-200 p-3"><strong>TP: {heartBest.confusion_matrix.tp}</strong><div className="text-[10px] text-[#64748B]">True Pos</div></div>
              </div>
            </div>

            <div className="lg:col-span-5 h-60">
              <div className="text-xs font-semibold text-[#334155] mb-1">ROC Curve ({data.heart_disease_ml.selected_model})</div>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={heartBest.roc_curve}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="fpr" type="number" domain={[0, 1]} tick={{ fontSize: 10 }} />
                  <YAxis type="number" domain={[0, 1]} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="tpr" stroke="#1463DF" strokeWidth={2} dot={false} name="TPR" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Bed Forecasting Actual vs Baseline vs Ridge */}
      {data?.bed_forecast_ml && (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-4">
          <div className="flex flex-wrap justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-[#123B75]">PS-002 Bed Demand Forecast — Chronological Holdout (Train={data.bed_forecast_ml.split.train_n} / Test={data.bed_forecast_ml.split.test_n})</h2>
              <p className="text-[11px] text-[#64748B]">Synthetic 90-day ICU series (seed=2026) — strict no-shuffle split.</p>
            </div>
            <div className="flex gap-3 text-xs tabular-nums">
              <span className="rounded bg-slate-100 px-2.5 py-1">Persistence MAE: <strong>{data.bed_forecast_ml.persistence_baseline.mae}</strong> / RMSE: <strong>{data.bed_forecast_ml.persistence_baseline.rmse}</strong></span>
              <span className="rounded bg-[#EAF3FF] text-[#123B75] px-2.5 py-1">Ridge MAE: <strong>{data.bed_forecast_ml.ridge_model.mae}</strong> / RMSE: <strong>{data.bed_forecast_ml.ridge_model.rmse}</strong></span>
            </div>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.bed_forecast_ml.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="day" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="actual" stroke="#123B75" strokeWidth={2} name="Actual (synthetic)" />
                <Line type="monotone" dataKey="ridge_pred" stroke="#1463DF" strokeWidth={2} name="Ridge Pred" />
                <Line type="monotone" dataKey="persistence" stroke="#D97706" strokeDasharray="4 4" name="Persistence Baseline" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Core Eval JSON Snapshot */}
      {data?.core_eval && (
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-5 space-y-2 text-xs">
          <h2 className="text-sm font-bold text-[#123B75]">Core Module Evaluation (`evaluation/results.json`)</h2>
          <pre className="rounded-lg bg-[#F5F8FC] border border-[#E2E8F0] p-3 text-[11px] overflow-x-auto max-h-80">
            {JSON.stringify(data.core_eval, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}
