// The frame around every signed-in screen: sidebar, top bar, page transition.
import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, type Health } from '../lib/api'
import { useApp } from '../lib/store'
import { Icon, LangSwitch, Seal, ThemeToggle, ease } from '../lib/ui'
import '../styles/app.css'

const TITLES: Record<string, [string, string]> = {
  ask: ['Workspace', 'Ask'], history: ['Workspace', 'History'], library: ['Workspace', 'Documents'],
  dashboard: ['Admin', 'Dashboard'], users: ['Admin', 'Users'], settings: ['Account', 'Settings'],
}

export default function Shell() {
  const { t, user, signOut, accounts, lang } = useApp()
  const nav = useNavigate()
  const { pathname } = useLocation()
  const page = pathname.split('/')[2] ?? 'ask'
  const [open, setOpen] = useState(false)
  const [health, setHealth] = useState<Health | null>(null)
  useEffect(() => { setOpen(false) }, [pathname])
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth(null)) }, [pathname])

  const admin = !accounts || user?.role === 'admin'
  const item = (to: string, icon: string, label: string) => (
    <NavLink to={`/app/${to}`} className={({ isActive }) => `nav-item${isActive ? ' on' : ''}`}><Icon name={icon} />{t(label)}</NavLink>
  )
  const [group, title] = TITLES[page] ?? TITLES.ask
  const initials = (user?.name ?? 'Local').split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()

  return (
    <div className={`shell${open ? ' open' : ''}`}>
      <aside className="side" aria-label={t('Main menu')}>
        <NavLink to="/" className="side-brand"><Seal size={36} /><div><b>Marjaa</b><small>{t('Health answers with proof')}</small></div></NavLink>
        <div className="side-label">{t('Workspace')}</div>
        {item('ask', 'chat', 'Ask')}{item('history', 'history', 'History')}{item('library', 'book', 'Documents')}
        {admin && <><div className="side-label">{t('Admin')}</div>{item('dashboard', 'grid', 'Dashboard')}{accounts && item('users', 'users', 'Users')}</>}
        <div className="side-fill" />
        <div className="side-note"><b><Icon name="shield" size={16} /> {t('Private by design')}</b>{t('Runs on this computer. Your questions are not stored as text on the server.')}</div>
        {item('settings', 'gear', 'Settings')}
        <div className="side-user">
          <span className="avatar">{initials}</span>
          <div><b>{user?.name ?? t('This computer')}</b><small>{user ? t(user.role === 'admin' ? 'Admin' : 'Staff') : t('No sign-in')}</small></div>
          {user && <button className="side-out" onClick={async () => { await signOut(); nav('/signin') }} aria-label={t('Sign out')} title={t('Sign out')}><Icon name="out" flip={lang === 'ar'} /></button>}
        </div>
      </aside>
      <button className="scrim" aria-label={t('Close menu')} onClick={() => setOpen(false)} />

      <div className="main">
        <header className="top">
          <button className="icon-btn menu-btn" onClick={() => setOpen(true)} aria-label={t('Open menu')}><Icon name="menu" /></button>
          <div className="top-title"><small>{t(group)}</small><b>{t(title)}</b></div>
          <div className="top-right"><LangSwitch /><ThemeToggle /></div>
        </header>
        {health && health.problems.length > 0 && <div className="banner" role="status"><Icon name="alert" /> {health.problems.map(t).join(' ')}</div>}
        <AnimatePresence mode="wait">
          <motion.main key={page} className="page" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2, ease }}>
            <Outlet />
          </motion.main>
        </AnimatePresence>
      </div>
    </div>
  )
}
