export interface HospitalRef {
  id: string
  code: string
  name: string
  level: 'LOCAL' | 'DISTRICT' | 'SPECIALIST'
}

export interface RoleAssignment {
  role: string
  hospital_id: string
  hospital: HospitalRef | null
}

export interface AuthMe {
  user: {
    id: string
    username: string
    display_name: string
    email: string
    department_code: string | null
    is_demo_account: boolean
  }
  roles: RoleAssignment[]
  role_names: string[]
  hospital_ids: string[]
  primary_hospital_id: string
  csrf_token: string
  demo_mode: boolean
  demo_reference_date: string
  admin_only_mode?: boolean
  academic_admin_operated_workflows?: boolean
}

export interface AiStatus {
  provider: string
  model_id: string
  configured: boolean
  active_mode: 'LIVE' | 'MANUAL_TEMPLATE'
  ocr_available: boolean
  ocr_note: string
  timeout_seconds: number
  max_retries: number
  synthetic_data_only: boolean
}

export interface Department {
  id: string
  code: string
  name: string
}

export interface Ward {
  id: string
  code: string
  name: string
  bed_type: string
  department_id: string
  floor: string
  protected_emergency_count: number
  protected_isolation_count: number
}

export interface HospitalFull extends HospitalRef {
  address: string
  distance_km_from_rural: number
  has_emergency: boolean
  has_icu: boolean
  has_isolation: boolean
  is_demo: boolean
  last_updated_utc: string
  departments: Department[]
  wards: Ward[]
}
