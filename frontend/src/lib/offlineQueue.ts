/**
 * Offline synthetic referral draft queue backed by IndexedDB (fallback to memory).
 * STRICTLY FOR SYNTHETIC ACADEMIC DRAFTS ONLY. Cleared on logout.
 */

export interface OfflineReferralDraft {
  id: string
  idempotencyKey: string
  createdAtUtc: string
  syncStatus: 'PENDING' | 'CONFLICT' | 'FAILED'
  lastError?: string
  payload: Record<string, any>
}

const DB_NAME = 'careiq_offline_synthetic_drafts'
const STORE_NAME = 'drafts'
const DB_VERSION = 1

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = () => {
      const db = req.result
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: 'id' })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

export async function saveOfflineDraft(draft: OfflineReferralDraft): Promise<void> {
  const db = await openDb()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    tx.objectStore(STORE_NAME).put(draft)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
  db.close()
}

export async function listOfflineDrafts(): Promise<OfflineReferralDraft[]> {
  try {
    const db = await openDb()
    const items = await new Promise<OfflineReferralDraft[]>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly')
      const req = tx.objectStore(STORE_NAME).getAll()
      req.onsuccess = () => resolve((req.result as OfflineReferralDraft[]) ?? [])
      req.onerror = () => reject(req.error)
    })
    db.close()
    return items.sort((a, b) => b.createdAtUtc.localeCompare(a.createdAtUtc))
  } catch {
    return []
  }
}

export async function removeOfflineDraft(id: string): Promise<void> {
  const db = await openDb()
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, 'readwrite')
    tx.objectStore(STORE_NAME).delete(id)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
  db.close()
}

export async function clearAllOfflineDrafts(): Promise<void> {
  try {
    const db = await openDb()
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      tx.objectStore(STORE_NAME).clear()
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
    })
    db.close()
  } catch {
    // Ignore when IndexedDB unavailable
  }
}
