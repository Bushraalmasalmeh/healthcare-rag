// Your own settings: profile, language and display, password, private history.
import { useState, type FormEvent } from 'react'
import { api, ApiError } from '../lib/api'
import { clearHistory, loadHistory, useApp } from '../lib/store'
import { Icon } from '../lib/ui'

export default function Settings() {
  const { t, user, setUser, lang, setLang, theme, toggleTheme, big, setBig, accounts } = useApp()
  const [name, setName] = useState(user?.name ?? '')
  const [saved, setSaved] = useState('')
  const [error, setError] = useState('')
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [count, setCount] = useState(() => loadHistory(user).length)
  const flash = (m: string) => { setSaved(m); setError(''); setTimeout(() => setSaved(''), 2500) }
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : t('That did not work.'))

  const saveProfile = async (e: FormEvent) => { e.preventDefault(); try { setUser(await api.updateMe({ name })); flash(t('Saved')) } catch (x) { fail(x) } }
  const changePw = async (e: FormEvent) => {
    e.preventDefault()
    try { await api.changePassword(current, next); setCurrent(''); setNext(''); flash(t('Password changed. Other devices were signed out.')) } catch (x) { fail(x) }
  }
  const pickLang = async (l: 'en' | 'ar') => { setLang(l); if (user) { try { setUser(await api.updateMe({ language: l })) } catch { /* keep local choice */ } } }
  const download = () => {
    const blob = new Blob([JSON.stringify(loadHistory(user), null, 2)], { type: 'application/json' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'marjaa-history.json'; a.click(); URL.revokeObjectURL(a.href)
  }

  return (
    <div className="narrow settings">
      <div className="page-head"><div><h1>{t('Settings')}</h1><p>{t('These apply to you only.')}</p></div>
        {saved && <span className="pill ok" role="status"><Icon name="check" size={12} /> {saved}</span>}</div>
      {error && <div className="note bad" role="alert">{error}</div>}

      {user && (
        <form className="card section" onSubmit={saveProfile}>
          <h3>{t('Profile')}</h3>
          <div className="two">
            <div className="field"><label htmlFor="st-name">{t('Full name')}</label><div className="input"><input id="st-name" value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} /></div></div>
            <div className="field"><label htmlFor="st-email">{t('Email')}</label><div className="input"><input id="st-email" value={user.email} disabled dir="ltr" /></div><span className="hint">{t('Only an admin can change your email.')}</span></div>
          </div>
          <div><button className="btn sm primary" disabled={name.trim() === user.name}>{t('Save')}</button></div>
        </form>
      )}

      <div className="card section">
        <h3>{t('Language and display')}</h3>
        <div className="set-row"><div><b>{t('Interface language')}</b><span className="hint">{t('Arabic switches the whole screen to right-to-left.')}</span></div>
          <div className="seg3"><button aria-pressed={lang === 'en'} onClick={() => pickLang('en')}>English</button><button aria-pressed={lang === 'ar'} onClick={() => pickLang('ar')} className="ar">العربية</button></div></div>
        <div className="set-row"><div><b>{t('Theme')}</b><span className="hint">{t('Light or dark. Saved in this browser.')}</span></div>
          <div className="seg3"><button aria-pressed={theme === 'light'} onClick={() => theme === 'dark' && toggleTheme()}>{t('Light')}</button><button aria-pressed={theme === 'dark'} onClick={() => theme === 'light' && toggleTheme()}>{t('Dark')}</button></div></div>
        <div className="set-row"><div><b>{t('Text size')}</b><span className="hint">{t('Makes answers and sources easier to read.')}</span></div>
          <div className="seg3"><button aria-pressed={!big} onClick={() => setBig(false)}>A</button><button aria-pressed={big} onClick={() => setBig(true)} style={{ fontSize: '1.15rem' }}>A</button></div></div>
        <div className="note">{t('Answers come in the language you ask in.')}</div>
      </div>

      {user && accounts && (
        <form className="card section" onSubmit={changePw}>
          <h3>{t('Password and sign-in')}</h3>
          <div className="two">
            <div className="field"><label htmlFor="st-cur">{t('Current password')}</label><div className="input"><Icon name="lock" /><input id="st-cur" type="password" value={current} onChange={(e) => setCurrent(e.target.value)} autoComplete="current-password" required dir="ltr" /></div></div>
            <div className="field"><label htmlFor="st-new">{t('New password')}</label><div className="input"><Icon name="lock" /><input id="st-new" type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" required dir="ltr" /></div><span className="hint">{t('At least 12 characters, with a number.')}</span></div>
          </div>
          <div className="row"><button className="btn sm primary">{t('Change password')}</button>
            <button type="button" className="btn sm" onClick={async () => { try { await api.logoutOthers(); flash(t('Other devices were signed out.')) } catch (x) { fail(x) } }}>{t('Sign out other devices')}</button></div>
        </form>
      )}

      <div className="card section">
        <h3>{t('Privacy and your data')}</h3>
        <div className="set-row"><div><b>{t('Your question history')}</b><span className="hint">{count} {t('questions, kept in this browser only.')}</span></div>
          <div className="row"><button className="btn sm" onClick={download} disabled={!count}>{t('Download')}</button>
            <button className="btn sm danger" disabled={!count} onClick={() => { clearHistory(user); setCount(0); flash(t('History cleared')) }}>{t('Clear')}</button></div></div>
        <div className="note"><Icon name="shield" size={14} /> {t('The server keeps counts and timings for the dashboard, never the text of your questions.')}</div>
      </div>
    </div>
  )
}
