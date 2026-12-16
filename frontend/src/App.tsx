import { ReactNode } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { useAuth } from './context/AuthContext'
import { PublicStatusPage } from './pages/PublicStatusPage'
import { PublicLandingPage } from './pages/public/PublicLandingPage'
import { RegisterChoicePage } from './pages/public/RegisterChoicePage'
import { PatientRegisterPage } from './pages/public/PatientRegisterPage'
import { DoctorRegisterPage } from './pages/public/DoctorRegisterPage'
import { RegistrationSuccessPage } from './pages/public/RegistrationSuccessPage'
import { PublicEmergencyPage } from './pages/public/PublicEmergencyPage'
import { ContactPage } from './pages/public/ContactPage'
import { AdminLoginPage } from './pages/public/AdminLoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { PatientRegistrationsPage } from './pages/admin/PatientRegistrationsPage'
import { DoctorRegistrationsPage } from './pages/admin/DoctorRegistrationsPage'
import { DoctorsDirectoryPage } from './pages/admin/DoctorsDirectoryPage'
import { AmbulancesPage } from './pages/admin/AmbulancesPage'
import { EmergencyCasesPage } from './pages/admin/EmergencyCasesPage'
import { NotificationsPage } from './pages/admin/NotificationsPage'
import { MedicalRecordsPage } from './pages/admin/MedicalRecordsPage'
import { AuditLogsPage } from './pages/admin/AuditLogsPage'
import { HospitalsPage } from './pages/admin/HospitalsPage'
import { AgentCenterPage } from './pages/admin/AgentCenterPage'
import { AILabPage } from './pages/admin/AILabPage'
import { DatasetRegistryPage } from './pages/admin/DatasetRegistryPage'
import { ModelRegistryPage } from './pages/admin/ModelRegistryPage'
import { EvaluationCenterPage } from './pages/admin/EvaluationCenterPage'
import { DemoCenterPage } from './pages/admin/DemoCenterPage'
import { SystemHealthPage } from './pages/admin/SystemHealthPage'
import { PatientsPage } from './pages/PatientsPage'
import { PatientDetailPage } from './pages/PatientDetailPage'
import { ReferralsPage } from './pages/ReferralsPage'
import { NewReferralPage } from './pages/NewReferralPage'
import { ReferralDetailPage } from './pages/ReferralDetailPage'
import { BedsPage } from './pages/BedsPage'
import { BedForecastPage } from './pages/BedForecastPage'
import { RecordReviewPage } from './pages/RecordReviewPage'
import { DischargeWorklistPage } from './pages/DischargeWorklistPage'
import { DischargeDetailPage } from './pages/DischargeDetailPage'
import { InfectionPage } from './pages/InfectionPage'
import { InfectionClusterPage } from './pages/InfectionClusterPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'

function ProtectedAdmin({ children }: { children: ReactNode }) {
  const { auth, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F5F8FC] text-sm text-[#64748B]">
        Verifying administrator session...
      </div>
    )
  }
  if (!auth) {
    return <Navigate to="/admin/login" replace />
  }
  return <AppShell>{children}</AppShell>
}

export default function App() {
  return (
    <Routes>
      {/* Public Unauthenticated Portal (CR-02 / CR-05) */}
      <Route path="/" element={<PublicLandingPage />} />
      <Route path="/register" element={<RegisterChoicePage />} />
      <Route path="/register/patient" element={<PatientRegisterPage />} />
      <Route path="/register/doctor" element={<DoctorRegisterPage />} />
      <Route path="/registration-success" element={<RegistrationSuccessPage />} />
      <Route path="/emergency" element={<PublicEmergencyPage />} />
      <Route path="/contact" element={<ContactPage />} />
      <Route path="/status/:token" element={<PublicStatusPage />} />

      {/* Admin-Only Authentication (CR-03) */}
      <Route path="/admin/login" element={<AdminLoginPage />} />
      <Route path="/login" element={<Navigate to="/admin/login" replace />} />

      {/* Protected Administrator ERP Routes */}
      <Route path="/admin" element={<ProtectedAdmin><OverviewPage /></ProtectedAdmin>} />
      <Route path="/admin/registrations/patients" element={<ProtectedAdmin><PatientRegistrationsPage /></ProtectedAdmin>} />
      <Route path="/admin/registrations/doctors" element={<ProtectedAdmin><DoctorRegistrationsPage /></ProtectedAdmin>} />
      <Route path="/admin/doctors" element={<ProtectedAdmin><DoctorsDirectoryPage /></ProtectedAdmin>} />
      <Route path="/admin/ambulances" element={<ProtectedAdmin><AmbulancesPage /></ProtectedAdmin>} />
      <Route path="/admin/emergency" element={<ProtectedAdmin><EmergencyCasesPage /></ProtectedAdmin>} />
      <Route path="/admin/notifications" element={<ProtectedAdmin><NotificationsPage /></ProtectedAdmin>} />
      <Route path="/admin/medical-records" element={<ProtectedAdmin><MedicalRecordsPage /></ProtectedAdmin>} />
      <Route path="/admin/audit-logs" element={<ProtectedAdmin><AuditLogsPage /></ProtectedAdmin>} />
      <Route path="/admin/hospitals" element={<ProtectedAdmin><HospitalsPage /></ProtectedAdmin>} />
      <Route path="/admin/agents" element={<ProtectedAdmin><AgentCenterPage /></ProtectedAdmin>} />
      <Route path="/admin/ai-lab" element={<ProtectedAdmin><AILabPage /></ProtectedAdmin>} />
      <Route path="/admin/datasets" element={<ProtectedAdmin><DatasetRegistryPage /></ProtectedAdmin>} />
      <Route path="/admin/models" element={<ProtectedAdmin><ModelRegistryPage /></ProtectedAdmin>} />
      <Route path="/admin/evaluations" element={<ProtectedAdmin><EvaluationCenterPage /></ProtectedAdmin>} />
      <Route path="/admin/demo-center" element={<ProtectedAdmin><DemoCenterPage /></ProtectedAdmin>} />
      <Route path="/admin/system-health" element={<ProtectedAdmin><SystemHealthPage /></ProtectedAdmin>} />

      {/* Preserved CareIQ Core Modules (PS-001, PS-002, PS-003, PS9, PS10) */}
      <Route path="/admin/patients" element={<ProtectedAdmin><PatientsPage /></ProtectedAdmin>} />
      <Route path="/admin/patients/:patientId" element={<ProtectedAdmin><PatientDetailPage /></ProtectedAdmin>} />

      <Route path="/admin/referrals" element={<ProtectedAdmin><ReferralsPage /></ProtectedAdmin>} />
      <Route path="/admin/referrals/new" element={<ProtectedAdmin><NewReferralPage /></ProtectedAdmin>} />
      <Route path="/admin/referrals/:referralId" element={<ProtectedAdmin><ReferralDetailPage /></ProtectedAdmin>} />

      <Route path="/admin/beds" element={<ProtectedAdmin><BedsPage /></ProtectedAdmin>} />
      <Route path="/admin/beds/forecast" element={<ProtectedAdmin><BedForecastPage /></ProtectedAdmin>} />

      <Route path="/admin/record-review" element={<ProtectedAdmin><RecordReviewPage /></ProtectedAdmin>} />
      <Route path="/admin/record-review/:patientId" element={<ProtectedAdmin><RecordReviewPage /></ProtectedAdmin>} />

      <Route path="/admin/discharge" element={<ProtectedAdmin><DischargeWorklistPage /></ProtectedAdmin>} />
      <Route path="/admin/discharge/:encounterId" element={<ProtectedAdmin><DischargeDetailPage /></ProtectedAdmin>} />

      <Route path="/admin/infection" element={<ProtectedAdmin><InfectionPage /></ProtectedAdmin>} />
      <Route path="/admin/infection/clusters/:clusterId" element={<ProtectedAdmin><InfectionClusterPage /></ProtectedAdmin>} />

      <Route path="/admin/reports" element={<ProtectedAdmin><ReportsPage /></ProtectedAdmin>} />
      <Route path="/admin/settings" element={<ProtectedAdmin><SettingsPage /></ProtectedAdmin>} />

      {/* Clean legacy redirects (unauthenticated hits to protected routes redirect to /admin/login via ProtectedAdmin) */}
      <Route path="/patients/*" element={<Navigate to="/admin/patients" replace />} />
      <Route path="/referrals/*" element={<Navigate to="/admin/referrals" replace />} />
      <Route path="/beds/*" element={<Navigate to="/admin/beds" replace />} />
      <Route path="/record-review/*" element={<Navigate to="/admin/record-review" replace />} />
      <Route path="/discharge/*" element={<Navigate to="/admin/discharge" replace />} />
      <Route path="/infection/*" element={<Navigate to="/admin/infection" replace />} />
      <Route path="/reports" element={<Navigate to="/admin/reports" replace />} />
      <Route path="/settings" element={<Navigate to="/admin/settings" replace />} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
