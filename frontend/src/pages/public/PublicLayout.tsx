import { ReactNode, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { Lock, Menu, ShieldAlert, Siren, X } from 'lucide-react'

const PUBLIC_LINKS = [
  { to: '/', label: 'Home', end: true },
  { to: '/register', label: 'Register' },
  { to: '/contact', label: 'Contact' },
]

export function PublicLayout({ children }: { children: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F8FC] text-[#14243A]">
      {/* Academic prototype disclaimer strip */}
      <div className="bg-[#123B75] text-white text-xs px-4 py-1.5">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <ShieldAlert className="h-3.5 w-3.5 text-[#93C5FD] shrink-0" aria-hidden="true" />
            ACADEMIC PROTOTYPE — Synthetic demonstration data only. Not for real clinical use or live emergency dispatch.
          </span>
          <span className="text-[11px] text-blue-100">
            Real emergency? Call official services (112 / 108 in India).
          </span>
        </div>
      </div>

      {/* Main Public Header */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#E2E8F0]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5 shrink-0">
            <div className="h-9 w-9 rounded-lg bg-[#1463DF] text-white flex items-center justify-center font-bold text-sm shadow-xs">
              CIQ
            </div>
            <div>
              <div className="text-base font-bold text-[#123B75] leading-tight">CareIQ</div>
              <div className="text-[11px] text-[#64748B] leading-tight">Healthcare Intelligence Portal</div>
            </div>
          </Link>

          <nav aria-label="Public navigation" className="hidden md:flex items-center gap-1">
            {PUBLIC_LINKS.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-[#EAF3FF] text-[#1463DF]'
                      : 'text-[#334155] hover:bg-[#F5F8FC] hover:text-[#14243A]'
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="hidden md:flex items-center gap-2.5">
            <Link
              to="/emergency"
              className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-[#FEF2F2] px-3.5 py-2 text-sm font-semibold text-[#DC2626] hover:bg-red-100 transition-colors"
            >
              <Siren className="h-4 w-4" aria-hidden="true" />
              <span>Emergency Assistance</span>
            </Link>
            <Link
              to="/admin/login"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#1463DF] px-3.5 py-2 text-sm font-semibold text-white hover:bg-[#104EB5] transition-colors"
            >
              <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Admin Login</span>
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            aria-label="Toggle public menu"
            className="md:hidden rounded-lg p-2 text-[#334155] hover:bg-[#F5F8FC]"
          >
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {menuOpen && (
          <div className="md:hidden border-t border-[#E2E8F0] bg-white px-4 py-3 space-y-2">
            {PUBLIC_LINKS.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setMenuOpen(false)}
                className="block rounded-lg px-3 py-2 text-sm font-medium text-[#14243A] hover:bg-[#F5F8FC]"
              >
                {item.label}
              </Link>
            ))}
            <Link
              to="/emergency"
              onClick={() => setMenuOpen(false)}
              className="flex items-center gap-2 rounded-lg bg-[#FEF2F2] border border-red-200 px-3 py-2 text-sm font-semibold text-[#DC2626]"
            >
              <Siren className="h-4 w-4" aria-hidden="true" />
              Emergency Assistance
            </Link>
            <Link
              to="/admin/login"
              onClick={() => setMenuOpen(false)}
              className="flex items-center gap-2 rounded-lg bg-[#1463DF] px-3 py-2 text-sm font-semibold text-white"
            >
              <Lock className="h-4 w-4" aria-hidden="true" />
              Admin Login
            </Link>
          </div>
        )}
      </header>

      <main className="flex-1">{children}</main>

      <footer className="bg-white border-t border-[#E2E8F0] mt-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-4 text-xs text-[#64748B]">
          <div className="space-y-1 max-w-2xl">
            <div className="font-semibold text-[#123B75]">CareIQ — Academic Healthcare Intelligence Prototype</div>
            <p>
              This platform uses strictly fictional synthetic records for academic demonstration. Public
              registrations do not create login credentials, doctor entries are administratively reviewed
              (not connected to an official medical council registry), and emergency form submissions do not
              guarantee ambulance dispatch.
            </p>
          </div>
          <div className="flex flex-wrap gap-4 font-medium text-[#334155]">
            <Link to="/register/patient" className="hover:text-[#1463DF]">Patient Registration</Link>
            <Link to="/register/doctor" className="hover:text-[#1463DF]">Doctor Registration</Link>
            <Link to="/emergency" className="hover:text-[#DC2626]">Emergency</Link>
            <Link to="/contact" className="hover:text-[#1463DF]">Contact</Link>
            <Link to="/admin/login" className="hover:text-[#1463DF]">Admin Login</Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
