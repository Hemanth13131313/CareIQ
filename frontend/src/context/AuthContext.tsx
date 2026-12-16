import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react'
import {
  ApiError,
  apiRequest,
  registerConnectivityListener,
  setCsrfToken,
} from '../api/client'
import { clearAllOfflineDrafts, listOfflineDrafts } from '../lib/offlineQueue'
import { AiStatus, AuthMe } from '../lib/types'

interface AuthContextValue {
  auth: AuthMe | null
  aiStatus: AiStatus | null
  loading: boolean
  backendReachable: boolean
  browserOnline: boolean
  pendingOfflineDraftCount: number
  refreshPendingDrafts: () => Promise<void>
  login: (username: string, password: string) => Promise<AuthMe>
  logout: () => Promise<void>
  refreshAuth: () => Promise<void>
  hasRole: (...roles: string[]) => boolean
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [auth, setAuth] = useState<AuthMe | null>(null)
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [backendReachable, setBackendReachable] = useState(true)
  const [browserOnline, setBrowserOnline] = useState(navigator.onLine)
  const [pendingOfflineDraftCount, setPendingOfflineDraftCount] = useState(0)

  const refreshPendingDrafts = useCallback(async () => {
    const items = await listOfflineDrafts()
    setPendingOfflineDraftCount(items.length)
  }, [])

  const loadAiStatus = useCallback(async () => {
    try {
      const status = await apiRequest<AiStatus>('/api/v1/ai/status')
      setAiStatus(status)
    } catch {
      setAiStatus(null)
    }
  }, [])

  const refreshAuth = useCallback(async () => {
    try {
      const me = await apiRequest<AuthMe>('/api/v1/auth/me')
      setAuth(me)
      setCsrfToken(me.csrf_token)
      await loadAiStatus()
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await clearAllOfflineDrafts()
        setPendingOfflineDraftCount(0)
        setAuth(null)
        setCsrfToken(null)
        setAiStatus(null)
      }
    } finally {
      setLoading(false)
    }
  }, [loadAiStatus])

  useEffect(() => {
    registerConnectivityListener((reachable) => setBackendReachable(reachable))
    const onOnline = () => setBrowserOnline(true)
    const onOffline = () => setBrowserOnline(false)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    void refreshAuth()
    void refreshPendingDrafts()
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [refreshAuth, refreshPendingDrafts])

  const login = useCallback(
    async (username: string, password: string): Promise<AuthMe> => {
      const me = await apiRequest<AuthMe>('/api/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      })
      setAuth(me)
      setCsrfToken(me.csrf_token)
      await loadAiStatus()
      await refreshPendingDrafts()
      return me
    },
    [loadAiStatus, refreshPendingDrafts],
  )

  const logout = useCallback(async () => {
    try {
      await apiRequest('/api/v1/auth/logout', { method: 'POST' })
    } catch {
      // Clear client state even if server unreachable
    }
    await clearAllOfflineDrafts()
    setPendingOfflineDraftCount(0)
    setCsrfToken(null)
    setAuth(null)
    setAiStatus(null)
  }, [])

  const hasRole = useCallback(
    (...roles: string[]) => {
      if (!auth) return false
      if (auth.role_names.includes('admin')) return true
      return roles.some((r) => auth.role_names.includes(r))
    },
    [auth],
  )

  return (
    <AuthContext.Provider
      value={{
        auth,
        aiStatus,
        loading,
        backendReachable,
        browserOnline,
        pendingOfflineDraftCount,
        refreshPendingDrafts,
        login,
        logout,
        refreshAuth,
        hasRole,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
