// Sign in, join with an invite code, reset a password: one screen.
// The navy panel slides between "sign in" and "join"; the sign-in card flips over for "reset".
import { useEffect, useState, type FormEvent } from 'react'
import { motion } from 'motion/react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError } from '../lib/api'
import { useApp } from '../lib/store'
import { Icon, LangSwitch, Seal, ThemeToggle, ease } from '../lib/ui'
import '../styles/auth.css'

type Mode = 'signin' | 'join' | 'reset'
const slide = { duration: 0.6, ease }

function Password({ value, onChange, id, autoComplete }: { value: string; onChange: (v: string) => void; id: string; autoComplete: string }) {
  const { t } = useApp()
  const [show, setShow] = useState(false)
  return (
    <div className="input">
      <Icon name="lock" />
      <input id={id} type={show ? 'text' : 'password'} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={autoComplete} required dir="ltr" />
      <button type="button" onClick={() => setShow(!show)} aria-label={t(show ? 'Hide password' : 'Show password')} style={{ display: 'grid', padding: 6 }}>
        <Icon name={show ? 'eyeOff' : 'eye'} />
      </button>
    </div>
  )
}

export default function Auth() {
  const { t, lang, user, setUser, accounts, needsFirstAdmin, ready } = useApp()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [mode, setMode] = useState<Mode>(params.get('join') !== null ? 'join' : 'signin')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // sign in
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  // join
  const [code, setCode] = useState(params.get('join') ?? '')
  const [codeState, setCodeState] = useState<'idle' | 'checking' | 'valid' | 'used' | 'expired' | 'unknown'>('idle')
  const [jEmail, setJEmail] = useState('')
  const [jName, setJName] = useState('')
  const [jPassword, setJPassword] = useState('')
  const [jLang, setJLang] = useState<'en' | 'ar'>(lang)
  // reset
  const [rEmail, setREmail] = useState('')
  const [rStage, setRStage] = useState<'ask' | 'sent' | 'code'>('ask')
  const [rCode, setRCode] = useState('')
  const [rPassword, setRPassword] = useState('')

  useEffect(() => { if (ready && (user || !accounts)) nav('/app/ask', { replace: true }) }, [ready, user, accounts, nav])
  useEffect(() => { if (ready && needsFirstAdmin) setMode('join') }, [ready, needsFirstAdmin])

  // check the invite code as it is typed
  useEffect(() => {
    const c = code.trim()
    if (c.length < 12) { setCodeState('idle'); return }
    setCodeState('checking')
    const timer = setTimeout(async () => {
      try { setCodeState((await api.checkInvite(c)).state) } catch { setCodeState('idle') }
    }, 300)
    return () => clearTimeout(timer)
  }, [code])

  const go = (m: Mode) => { setError(''); setMode(m) }
  const run = async (work: () => Promise<void>) => {
    setBusy(true); setError('')
    try { await work() } catch (e) { setError(e instanceof ApiError ? t(e.message) : t('Something went wrong. Try again.')) }
    setBusy(false)
  }
  const signIn = (e: FormEvent) => { e.preventDefault(); run(async () => { setUser(await api.login(email, password, remember)) }) }
  const join = (e: FormEvent) => { e.preventDefault(); run(async () => { setUser(await api.join({ code, email: jEmail, name: jName, password: jPassword, language: jLang })) }) }
  const askReset = (e: FormEvent) => { e.preventDefault(); run(async () => { await api.resetRequest(rEmail); setRStage('sent') }) }
  const doReset = (e: FormEvent) => {
    e.preventDefault()
    run(async () => {
      await api.reset(rEmail, rCode, rPassword)
      setEmail(rEmail); setPassword(''); setRStage('ask'); setRCode(''); setRPassword('')
      setNotice(t('Your password is changed. Sign in with the new one.')); setMode('signin')
    })
  }

  const rules = [
    { ok: jPassword.length >= 12, label: t('12+ characters') },
    { ok: /\d/.test(jPassword), label: t('A number') },
    { ok: /[^A-Za-z0-9]/.test(jPassword), label: t('A symbol (optional)') },
  ]
  const strength = rules.filter((r) => r.ok).length + (jPassword.length >= 16 ? 1 : 0)
  const joining = mode === 'join'
  const dir = lang === 'ar' ? 'rtl' : 'ltr'

  return (
    <div className={`auth m-${mode}`}>
      <div className="auth-blob a" /><div className="auth-blob b" />
      <header className="auth-top" dir="ltr">
        <Link to="/" className="mono auth-home"><Icon name="back" size={14} /> marjaa.local</Link>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}><LangSwitch /><ThemeToggle /></div>
      </header>

      <main className="auth-stage" dir="ltr">
        {/* left half: sign in (front) and reset (back) on one flipping card */}
        <section className="auth-half left" aria-hidden={joining} inert={joining}>
          <motion.div className="flip" animate={{ rotateY: mode === 'reset' ? 180 : 0 }} transition={slide}>
            <form className="face front" onSubmit={signIn} dir={dir} inert={mode !== 'signin'}>
              <h1>{t('Welcome back')}</h1>
              <p className="sub">{t('Sign in to ask your clinic’s health documents.')}</p>
              {notice && <div className="note ok" role="status">{notice}</div>}
              <div className="field"><label htmlFor="si-email">{t('Email')}</label>
                <div className="input"><Icon name="mail" /><input id="si-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required dir="ltr" /></div></div>
              <div className="field"><label htmlFor="si-pw">{t('Password')}</label><Password id="si-pw" value={password} onChange={setPassword} autoComplete="current-password" /></div>
              <div className="row">
                <label className="check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> {t('Keep me signed in')}</label>
                <button type="button" className="link" onClick={() => go('reset')}>{t('Forgot password?')}</button>
              </div>
              {error && mode === 'signin' && <div className="err" role="alert">{error}</div>}
              <button className="btn primary block" disabled={busy}>{busy ? <span className="spin" /> : <>{t('Sign in')} <Icon name="arrow" flip={lang === 'ar'} /></>}</button>
              <p className="fine mono">{t('For clinic staff only. Accounts are created by your admin.')}</p>
              <button type="button" className="link only-small" onClick={() => go('join')}>{t('Join with invite code')}</button>
            </form>

            <div className="face back" dir={dir} inert={mode !== 'reset'}>
              <button type="button" className="link" onClick={() => go('signin')} style={{ display: 'inline-flex', gap: 6, alignItems: 'center' }}><Icon name="back" size={14} flip={lang === 'ar'} /> {t('Back to sign in')}</button>
              <span className="keytile"><Icon name="key" size={22} /></span>
              <h1>{t('Reset your password')}</h1>
              {rStage === 'ask' && (
                <form onSubmit={askReset} className="stack">
                  <p className="sub">{t('Enter your email. Your admin gets a request and gives you a one-time code.')}</p>
                  <div className="field"><label htmlFor="rs-email">{t('Email')}</label>
                    <div className="input"><Icon name="mail" /><input id="rs-email" type="email" value={rEmail} onChange={(e) => setREmail(e.target.value)} required dir="ltr" /></div></div>
                  {error && mode === 'reset' && <div className="err" role="alert">{error}</div>}
                  <button className="btn primary block" disabled={busy}>{busy ? <span className="spin" /> : t('Request a reset')}</button>
                  <button type="button" className="link" onClick={() => setRStage('code')}>{t('I already have a code')}</button>
                  <div className="note">{t('Nothing is emailed. Marjaa runs on your clinic’s own computer with no mail server.')}</div>
                </form>
              )}
              {rStage === 'sent' && (
                <div className="stack">
                  <div className="note ok" role="status">{t('If this email has an account, your admin now sees the request. Ask them for the one-time code.')}</div>
                  <button className="btn primary block" onClick={() => setRStage('code')}>{t('I have the code')}</button>
                </div>
              )}
              {rStage === 'code' && (
                <form onSubmit={doReset} className="stack">
                  <div className="field"><label htmlFor="rc-email">{t('Email')}</label>
                    <div className="input"><Icon name="mail" /><input id="rc-email" type="email" value={rEmail} onChange={(e) => setREmail(e.target.value)} required dir="ltr" /></div></div>
                  <div className="field"><label htmlFor="rc-code">{t('One-time code')}</label>
                    <div className="input"><Icon name="key" /><input id="rc-code" className="mono" value={rCode} onChange={(e) => setRCode(e.target.value.toUpperCase())} placeholder="RS-XXXX-XXXX" required dir="ltr" /></div></div>
                  <div className="field"><label htmlFor="rc-pw">{t('New password')}</label><Password id="rc-pw" value={rPassword} onChange={setRPassword} autoComplete="new-password" />
                    <span className="hint">{t('At least 12 characters, with a number.')}</span></div>
                  {error && mode === 'reset' && <div className="err" role="alert">{error}</div>}
                  <button className="btn primary block" disabled={busy}>{busy ? <span className="spin" /> : t('Change password')}</button>
                </form>
              )}
            </div>
          </motion.div>
        </section>

        {/* right half: join with an invite code */}
        <section className="auth-half right" aria-hidden={!joining} inert={!joining}>
          <form className="face" onSubmit={join} dir={dir}>
            <h1>{t('Join with your invite')}</h1>
            <p className="sub">{needsFirstAdmin ? t('First start: the admin invite code is in the file data/first-admin-invite.txt on this computer.') : t('Your admin gave you a code.')}</p>
            <div className="field"><label htmlFor="jn-code">{t('Invite code')}</label>
              <div className={`input code ${codeState}`}><Icon name="key" />
                <input id="jn-code" className="mono" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="DL-XXXX-XXXX" required dir="ltr" autoComplete="off" />
                {codeState === 'checking' && <span className="spin" />}
                {codeState === 'valid' && <span className="pill ok"><Icon name="check" size={12} /> {t('Valid')}</span>}
                {(codeState === 'used' || codeState === 'expired' || codeState === 'unknown') && <span className="pill bad">{t({ used: 'Already used', expired: 'Expired', unknown: 'Not recognised' }[codeState])}</span>}
              </div></div>
            <div className="two">
              <div className="field"><label htmlFor="jn-name">{t('Your name')}</label>
                <div className="input"><Icon name="user" /><input id="jn-name" value={jName} onChange={(e) => setJName(e.target.value)} autoComplete="name" required /></div></div>
              <div className="field"><label htmlFor="jn-email">{t('Email')}</label>
                <div className="input"><Icon name="mail" /><input id="jn-email" type="email" value={jEmail} onChange={(e) => setJEmail(e.target.value)} autoComplete="username" required dir="ltr" /></div></div>
            </div>
            <div className="field"><label htmlFor="jn-pw">{t('New password')}</label><Password id="jn-pw" value={jPassword} onChange={setJPassword} autoComplete="new-password" />
              <div className="bars" aria-hidden="true">{[0, 1, 2, 3].map((i) => <i key={i} className={i < strength ? 'on' : ''} />)}</div>
              <div className="rules">{rules.map((r) => <span key={r.label} className={r.ok ? 'ok' : ''}>{r.ok ? '✓' : '·'} {r.label}</span>)}</div></div>
            <div className="field"><span className="label">{t('Language')}</span>
              <div className="seg" role="group">
                <button type="button" aria-pressed={jLang === 'en'} onClick={() => setJLang('en')}>English</button>
                <button type="button" aria-pressed={jLang === 'ar'} onClick={() => setJLang('ar')} className="ar">العربية</button>
              </div></div>
            {error && joining && <div className="err" role="alert">{error}</div>}
            <button className="btn primary block" disabled={busy || codeState !== 'valid'}>{busy ? <span className="spin" /> : <>{t('Create account')} <Icon name="arrow" flip={lang === 'ar'} /></>}</button>
            <button type="button" className="link only-small" onClick={() => go('signin')}>{t('Sign in')}</button>
          </form>
        </section>

        {/* the sliding navy panel */}
        <motion.aside className="auth-panel" initial={false} animate={{ x: joining ? '-100%' : '0%' }} transition={slide}>
          <div className="glow" />
          <div className="brand"><Seal size={40} /><b>Marjaa</b></div>
          <motion.div key={joining ? 'b' : 'a'} className="panel-body" dir={dir} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, delay: 0.25, ease }}>
            {joining ? (
              <>
                <div className="tag light">[ {t('Three steps')} ]</div>
                <h2>{t('Welcome to Marjaa.')} <span className="ar teal">مرجع</span></h2>
                <ol className="steps">
                  <li><span className="mono">01</span>{t('Enter the code your admin gave you')}</li>
                  <li><span className="mono">02</span>{t('Set a password')}</li>
                  <li><span className="mono">03</span>{t('Add a guideline and ask your first health question')}</li>
                </ol>
              </>
            ) : (
              <>
                <div className="tag light">[ {t('Health answers with proof')} ]</div>
                <h2>{t('Health answers from your clinic’s own guidelines.')}</h2>
                <motion.div className="mini" animate={{ y: [0, -6, 0] }} transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }} dir="ltr">
                  <b>What is normal blood pressure?</b>
                  <div className="s"><span>For most people, normal is below 120/80 mm Hg.</span><span className="num">1</span></div>
                  <div className="f mono"><span>high-blood-pressure.pdf · p.2</span><span className="pill ok">Strong match</span></div>
                </motion.div>
              </>
            )}
          </motion.div>
          <div className="panel-foot" dir={dir}>
            <span>{joining ? t('Already have an account?') : t('New here?')}</span>
            <button className="btn ghost pillbtn" onClick={() => go(joining ? 'signin' : 'join')}>{joining ? t('Sign in') : t('Join with invite code')} <Icon name="arrow" flip={lang === 'ar'} /></button>
          </div>
        </motion.aside>
      </main>
    </div>
  )
}
