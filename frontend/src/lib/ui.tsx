// Small shared pieces: the Marjaa seal, line icons, theme and language switches.
import { useId, type ReactNode } from 'react'
import { useApp } from './store'

/** The Marjaa seal: مرجع in square Kufic with a check mark (meem, reh, jeem with its dot, ain). */
export function Seal({ size = 36, ink = '#fff', accent = '#5FD3CD', dots = '#FFE07A' }: { size?: number; ink?: string; accent?: string; dots?: string }) {
  const id = useId()
  return (
    <svg width={size} height={size} viewBox="0 0 512 512" role="img" aria-label="Marjaa" style={{ flex: 'none' }}>
      <defs>
        <mask id={id} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
          <rect width="512" height="512" fill="#fff" />
          <path d="M54 102 94 140 166 48" fill="none" stroke="#000" strokeWidth="72" strokeLinecap="round" strokeLinejoin="round" />
        </mask>
      </defs>
      <g fill="none" stroke={ink} strokeWidth="26" mask={`url(#${id})`}><rect x="58" y="58" width="396" height="396" rx="54" /></g>
      <g fill="none" stroke={ink} strokeWidth="32" strokeLinecap="square" strokeLinejoin="miter">
        <path d="M400 290V222H336V290H400H296V350H258" /><path d="M176 206H240V290H112" /><path d="M160 232H112V354H172" />
      </g>
      <g fill={dots}><rect x="200" y="326" width="24" height="24" rx="3" /></g>
      <path d="M54 102 94 140 166 48" fill="none" stroke={accent} strokeWidth="30" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function SealTile({ size = 40 }: { size?: number }) {
  return <span style={{ display: 'grid', placeItems: 'center', width: size, height: size, borderRadius: size * 0.3, background: '#0B1B33', flex: 'none' }}><Seal size={size * 0.68} /></span>
}

const PATHS: Record<string, ReactNode> = {
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  back: <path d="M19 12H5M11 6l-6 6 6 6" />,
  file: <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5M9 13h6M9 17h4" /></>,
  up: <path d="M12 16V4M7 9l5-5 5 5M5 20h14" />,
  chat: <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  shield: <><path d="M12 3l8 3v6c0 4.6-3.2 8-8 9-4.8-1-8-4.4-8-9V6z" /><path d="M9 12l2.2 2.2L15 10" /></>,
  stop: <><circle cx="12" cy="12" r="9" /><path d="M5.6 5.6l12.8 12.8" /></>,
  layers: <><path d="M12 3l9 5-9 5-9-5z" /><path d="M3 13l9 5 9-5" /></>,
  server: <><rect x="3" y="4" width="18" height="7" rx="2" /><rect x="3" y="13" width="18" height="7" rx="2" /><path d="M7 7.5h.01M7 16.5h.01" /></>,
  theme: <><circle cx="12" cy="12" r="9" /><path d="M12 3a9 9 0 0 0 0 18z" fill="currentColor" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></>,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="M3 7l9 6 9-6" /></>,
  lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
  key: <><circle cx="8" cy="15" r="4" /><path d="M11 12l9-9M16 7l3 3" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  users: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.2a6.5 6.5 0 0 1 3.5 5.8" /></>,
  eye: <><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z" /><circle cx="12" cy="12" r="3" /></>,
  eyeOff: <><path d="M3 3l18 18M10.6 5.1A10.4 10.4 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3 3.9M6.5 6.6A16.600 16.600 0 0 0 2 12s3.600 7 10 7a10 10 0 0 0 4.200-.9" /><path d="M9.900 9.900a3 3 0 0 0 4.200 4.200" /></>,
  history: <><path d="M3 12a9 9 0 1 0 3-6.700L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
  grid: <><rect x="3" y="3" width="7" height="7" rx="1.500" /><rect x="14" y="3" width="7" height="7" rx="1.500" /><rect x="3" y="14" width="7" height="7" rx="1.500" /><rect x="14" y="14" width="7" height="7" rx="1.500" /></>,
  book: <><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z" /><path d="M4 21V5M9 8h6" /></>,
  gear: <><circle cx="12" cy="12" r="3" /><path d="M19 12a7 7 0 0 0-.1-1.300l2-1.500-2-3.400-2.300 1a7 7 0 0 0-2.200-1.300L14 3h-4l-.4 2.500a7 7 0 0 0-2.200 1.300l-2.300-1-2 3.400 2 1.500a7 7 0 0 0 0 2.600l-2 1.500 2 3.400 2.300-1a7 7 0 0 0 2.200 1.300L10 21h4l.4-2.500a7 7 0 0 0 2.200-1.300l2.300 1 2-3.400-2-1.500c.1-.4.1-.9.1-1.300z" /></>,
  out: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" /></>,
  copy: <><rect x="9" y="9" width="12" height="12" rx="2" /><path d="M5 15V5a2 2 0 0 1 2-2h10" /></>,
  alert: <><path d="M12 3l10 18H2z" /><path d="M12 10v5M12 18h.01" /></>,
  phone: <path d="M5 4h4l2 5-2.500 1.500a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />,
  x: <path d="M6 6l12 12M18 6L6 18" />,
  plus: <path d="M12 5v14M5 12h14" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  trash: <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6M12 7.500h.01" /></>,
}
export type IconName = keyof typeof PATHS
export function Icon({ name, size = 18, flip }: { name: string; size?: number; flip?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden="true" style={{ flex: 'none', transform: flip ? 'scaleX(-1)' : undefined }}>{PATHS[name]}</svg>
  )
}

export function ThemeToggle({ className = 'icon-btn' }: { className?: string }) {
  const { theme, toggleTheme, t } = useApp()
  return <button className={className} onClick={toggleTheme} aria-label={t(theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme')} title={t('Theme')}><Icon name="theme" /></button>
}

export function LangSwitch() {
  const { lang, setLang } = useApp()
  return (
    <div className="lang" role="group" aria-label="Language">
      <button aria-pressed={lang === 'en'} onClick={() => setLang('en')}>EN</button>
      <button aria-pressed={lang === 'ar'} onClick={() => setLang('ar')} className="ar" lang="ar">ع</button>
    </div>
  )
}

export const ease = [0.2, 0, 0, 1] as const
