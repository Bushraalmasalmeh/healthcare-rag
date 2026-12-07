// App-wide state: who is signed in, theme, interface language, and the private question history.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, type Answer, type User } from './api'
import { AR } from './ar'

type Theme = 'light' | 'dark'
type Lang = 'en' | 'ar'
interface Ctx {
  user: User | null; ready: boolean; accounts: boolean; needsFirstAdmin: boolean
  setUser: (u: User | null) => void; signOut: () => Promise<void>
  theme: Theme; toggleTheme: () => void
  lang: Lang; setLang: (l: Lang) => void; t: (english: string) => string
  big: boolean; setBig: (b: boolean) => void
}
const AppCtx = createContext<Ctx>(null as unknown as Ctx)
export const useApp = () => useContext(AppCtx)

const read = (key: string) => { try { return localStorage.getItem(key) } catch { return null } }
const write = (key: string, value: string) => { try { localStorage.setItem(key, value) } catch { /* private mode */ } }

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const [accounts, setAccounts] = useState(true)
  const [needsFirstAdmin, setNeedsFirstAdmin] = useState(false)
  const [theme, setTheme] = useState<Theme>(() => (read('marjaa.theme') as Theme) ?? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const [lang, setLangState] = useState<Lang>(() => (read('marjaa.lang') as Lang) ?? 'en')
  const [big, setBigState] = useState(() => read('marjaa.big') === '1')

  useEffect(() => {
    (async () => {
      try {
        const c = await api.config()
        setAccounts(c.accounts); setNeedsFirstAdmin(c.needs_first_admin)
        if (c.accounts) setUser(await api.me())
      } catch { /* not signed in, or the server is still starting */ }
      setReady(true)
    })()
  }, [])
  useEffect(() => { document.documentElement.classList.toggle('dark', theme === 'dark'); write('marjaa.theme', theme) }, [theme])
  useEffect(() => { document.documentElement.classList.toggle('big', big) }, [big])
  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr' }, [lang])

  const setLang = useCallback((l: Lang) => { setLangState(l); write('marjaa.lang', l) }, [])
  const setBig = useCallback((b: boolean) => { setBigState(b); write('marjaa.big', b ? '1' : '0') }, [])
  const signOut = useCallback(async () => { try { await api.logout() } finally { setUser(null) } }, [])
  const value = useMemo<Ctx>(() => ({
    user, ready, accounts, needsFirstAdmin, setUser, signOut,
    theme, toggleTheme: () => setTheme((x) => (x === 'dark' ? 'light' : 'dark')),
    lang, setLang, t: (english: string) => (lang === 'ar' ? AR[english] ?? english : english),
    big, setBig,
  }), [user, ready, accounts, needsFirstAdmin, signOut, theme, lang, setLang, big, setBig])
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>
}

// ---- question history: kept in this browser only, per account, never sent anywhere ----
export interface HistoryItem { id: string; at: number; answer: Answer }
const HISTORY_MAX = 200
const historyKey = (user: User | null) => `marjaa.history.${user?.id ?? 'local'}`

export function loadHistory(user: User | null): HistoryItem[] {
  try { return JSON.parse(read(historyKey(user)) ?? '[]') } catch { return [] }
}
export function saveToHistory(user: User | null, answer: Answer): HistoryItem {
  const item = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, at: Date.now(), answer }
  write(historyKey(user), JSON.stringify([item, ...loadHistory(user)].slice(0, HISTORY_MAX)))
  return item
}
export function clearHistory(user: User | null) { try { localStorage.removeItem(historyKey(user)) } catch { /* ignore */ } }
export function removeFromHistory(user: User | null, id: string) {
  write(historyKey(user), JSON.stringify(loadHistory(user).filter((h) => h.id !== id)))
}

export function ago(ms: number, lang: Lang = 'en'): string {
  const s = Math.max(0, (Date.now() - ms) / 1000)
  const f = new Intl.RelativeTimeFormat(lang, { numeric: 'auto' })
  if (s < 60) return f.format(0, 'minute')
  if (s < 3600) return f.format(-Math.round(s / 60), 'minute')
  if (s < 86400) return f.format(-Math.round(s / 3600), 'hour')
  return f.format(-Math.round(s / 86400), 'day')
}
