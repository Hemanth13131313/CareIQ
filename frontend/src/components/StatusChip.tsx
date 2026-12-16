import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Info,
  ShieldAlert,
  Siren,
  Sparkles,
  Wrench,
} from 'lucide-react'

type Tone = 'critical' | 'high' | 'moderate' | 'good' | 'neutral'

const STATUS_TONE: Record<string, Tone> = {
  CRITICAL: 'critical',
  SHORTAGE: 'critical',
  URGENT: 'critical',
  URGENT_REVIEW: 'critical',
  ATTENTION_REQUIRED: 'critical',
  REJECTED: 'critical',
  FAILED: 'critical',
  BLOCKED: 'critical',
  AMBULANCE_UNAVAILABLE: 'critical',
  HOSPITAL_UNABLE_TO_ACCEPT: 'critical',
  UNAVAILABLE: 'critical',

  HIGH: 'high',
  HIGH_PRIORITY: 'high',
  WATCH: 'high',
  REVIEW_NEEDED: 'high',
  NEEDS_INFO: 'high',
  NEEDS_REVIEW: 'high',
  NEEDS_INVESTIGATION: 'high',
  FOLLOW_UP_NEEDED: 'high',
  ADDITIONAL_INFO_REQUIRED: 'high',
  PENDING: 'high',
  PENDING_REVIEW: 'high',
  PENDING_VERIFICATION: 'high',
  OPEN: 'high',
  REOPENED: 'high',
  IN_PROGRESS: 'high',
  CREATED: 'high',
  ON_TRIP: 'high',
  BUSY: 'high',
  CANCELLED: 'neutral',

  MODERATE: 'moderate',
  MONITOR: 'moderate',
  MONITORING: 'moderate',
  CLEANING: 'moderate',
  RESERVED: 'moderate',
  ASSIGNED: 'moderate',
  AMBULANCE_ASSIGNED: 'moderate',
  HOSPITAL_IDENTIFIED: 'moderate',
  TRANSFER_STARTED: 'moderate',
  IN_REVIEW: 'moderate',
  UNDER_REVIEW: 'moderate',
  REVIEWED: 'moderate',
  SENT: 'moderate',
  READY_FOR_REVIEW: 'moderate',
  ON_CALL: 'moderate',
  OCCUPIED: 'moderate',
  ADMITTED: 'moderate',
  DISCHARGE_READY: 'moderate',
  REFERRED: 'moderate',

  DRAFT: 'neutral',
  MAINTENANCE: 'neutral',
  UNDER_MAINTENANCE: 'neutral',
  UNKNOWN: 'neutral',
  ON_LEAVE: 'neutral',
  NOT_REQUIRED: 'neutral',
  TRANSFER_NOT_REQUIRED: 'neutral',
  NOT_FLAGGED: 'neutral',
  DISMISSED: 'neutral',

  ROUTINE: 'good',
  LOW: 'good',
  GOOD: 'good',
  AVAILABLE: 'good',
  VERIFIED: 'good',
  ADMIN_REVIEWED_ACADEMIC: 'good',
  COMPLETED: 'good',
  RESOLVED: 'good',
  ACCEPTED: 'good',
  HOSPITAL_ACCEPTED: 'good',
  ARRIVED: 'good',
  PATIENT_ARRIVED: 'good',
  TREATMENT_COMPLETE: 'good',
  COUNTER_REFERRAL_SENT: 'good',
  CLOSED: 'good',
  FINALIZED: 'good',
  APPROVED: 'good',
  CONFIRMED: 'good',
  CORRECTED: 'good',
  SUCCEEDED: 'good',
  BOOKED: 'good',
  DISCHARGED: 'good',
  LIVE: 'good',
  MANUAL_TEMPLATE: 'high',
  TEST_MOCK: 'neutral',
}

const TONE_CLASSES: Record<Tone, string> = {
  critical: 'bg-[#FEF2F2] text-[#DC2626] border-red-200',
  high: 'bg-amber-50 text-[#B45309] border-amber-200',
  moderate: 'bg-[#EAF3FF] text-[#123B75] border-blue-200',
  good: 'bg-emerald-50 text-[#15803D] border-emerald-200',
  neutral: 'bg-slate-100 text-[#475569] border-[#E2E8F0]',
}

export function StatusChip({
  status,
  label,
  className = '',
  emergencyIcon = false,
}: {
  status: string
  label?: string
  className?: string
  emergencyIcon?: boolean
}) {
  const key = (status || '').toUpperCase()
  const tone = STATUS_TONE[key] ?? 'neutral'
  const text =
    label ??
    (key === 'ADMIN_REVIEWED_ACADEMIC'
      ? 'Admin Reviewed (Academic)'
      : key.replace(/_/g, ' '))

  const Icon = emergencyIcon
    ? Siren
    : tone === 'critical'
      ? AlertOctagon
      : tone === 'high'
        ? AlertTriangle
        : tone === 'good'
          ? CheckCircle2
          : key === 'MAINTENANCE' || key === 'UNDER_MAINTENANCE'
            ? Wrench
            : key === 'CLEANING' ||
                key === 'RESERVED' ||
                key === 'TRANSFER_STARTED' ||
                key === 'ON_TRIP' ||
                key === 'ASSIGNED'
              ? Clock
              : Info

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium tracking-tight whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{text}</span>
    </span>
  )
}

export function ProvenanceBadge({
  mode,
  modelId,
}: {
  mode: string
  modelId?: string
}) {
  const upper = (mode || 'MANUAL_TEMPLATE').toUpperCase()
  if (upper === 'LIVE') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md border border-blue-200 bg-[#EAF3FF] px-2.5 py-1 text-xs font-medium text-[#123B75]">
        <Sparkles className="h-3.5 w-3.5 text-[#1463DF]" aria-hidden="true" />
        <span>LIVE AI{modelId ? ` • ${modelId}` : ''} (Draft)</span>
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-[#B45309]">
      <ShieldAlert className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
      <span>
        {upper === 'TEST_MOCK' ? 'TEST MOCK (Non-live)' : 'MANUAL / TEMPLATE (Not AI)'}
      </span>
    </span>
  )
}
