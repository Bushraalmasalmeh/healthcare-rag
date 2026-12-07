// Admin: staff accounts, invite codes and password-reset requests.
import { useCallback, useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, ApiError, type Invite, type ResetRequest, type Role, type User } from '../lib/api'
import { ago, useApp } from '../lib/store'
import { Icon, ease } from '../lib/ui'

function CopyCode({ code }: { code: string }) {
  const { t } = useApp()
  const [done, setDone] = useState(false)
  return (
    <span className="code-chip"><span className="mono" dir="ltr">{code}</span>
      <button className="icon-btn sm" aria-label={t('Copy')} onClick={async () => { try { await navigator.clipboard.writeText(code); setDone(true); setTimeout(() => setDone(false), 1500) } catch { /* blocked */ } }}>
        <Icon name={done ? 'check' : 'copy'} size={14} /></button></span>
  )
}

export default function Users() {
  const { t, user: me, lang } = useApp()
  const [users, setUsers] = useState<User[]>([])
  const [invites, setInvites] = useState<Invite[]>([])
  const [resets, setResets] = useState<ResetRequest[]>([])
  const [error, setError] = useState('')
  const [modal, setModal] = useState(false)
  const [role, setRole] = useState<Role>('staff')
  const [made, setMade] = useState<string | null>(null)
  const [resetCode, setResetCode] = useState<{ id: number; code: string; hours: number } | null>(null)

  const load = useCallback(async () => {
    try { const [u, i, r] = await Promise.all([api.users(), api.invites(), api.resets()]); setUsers(u); setInvites(i); setResets(r) }
    catch (e) { setError(e instanceof ApiError ? e.message : 'Could not load.') }
  }, [])
  useEffect(() => { load() }, [load])
  const act = async (work: () => Promise<unknown>) => { setError(''); try { await work(); await load() } catch (e) { setError(e instanceof ApiError ? e.message : 'That did not work.') } }

  const open = invites.filter((i) => i.state === 'valid')
  const date = (s: number) => new Date(s * 1000).toLocaleDateString(lang, { day: 'numeric', month: 'short' })

  return (
    <div>
      <div className="page-head">
        <div><h1>{t('Users')}</h1><p>{t('Invite staff with a code, choose what they can do, and turn accounts off.')}</p></div>
        <button className="btn primary" onClick={() => { setMade(null); setRole('staff'); setModal(true) }}><Icon name="plus" /> {t('Invite someone')}</button>
      </div>
      {error && <div className="note bad" role="alert">{error}</div>}
      <div className="kpis">
        <div className="card kpi"><span>{t('Accounts')}</span><b>{users.length}</b><small>{users.filter((u) => u.active).length} {t('active')}</small></div>
        <div className="card kpi"><span>{t('Admins')}</span><b>{users.filter((u) => u.role === 'admin' && u.active).length}</b><small>{t('full access')}</small></div>
        <div className="card kpi"><span>{t('Open invites')}</span><b>{open.length}</b><small>{t('codes not used yet')}</small></div>
        <div className={`card kpi${resets.some((r) => r.status === 'waiting') ? ' attention' : ''}`}><span>{t('Reset requests')}</span><b>{resets.filter((r) => r.status === 'waiting').length}</b><small>{t('waiting for you')}</small></div>
      </div>

      {resets.length > 0 && (
        <div className="card section">
          <h3>{t('Password reset requests')}</h3>
          <p className="hint">{t('Approve a request to get a one-time code, then give it to the person yourself. Nothing is emailed.')}</p>
          {resets.map((r) => (
            <div className="up-row" key={r.id}><Icon name="key" /><div><b>{r.name}</b><span className="hint" dir="ltr">{r.email} · {ago(r.created * 1000, lang)}</span></div>
              {resetCode?.id === r.id ? <CopyCode code={resetCode.code} /> : <span className={`pill ${r.status === 'waiting' ? 'warn' : 'info'}`}>{t(r.status === 'waiting' ? 'Waiting' : 'Code given')}</span>}
              <button className="btn sm" onClick={() => act(async () => { const c = await api.approveReset(r.id); setResetCode({ id: r.id, ...c }) })}>{t(r.status === 'waiting' ? 'Approve' : 'New code')}</button>
              <button className="btn sm quiet" onClick={() => act(() => api.dismissReset(r.id))}>{t('Dismiss')}</button></div>
          ))}
          {resetCode && <div className="note warn">{t('This code is shown once and works for')} {resetCode.hours} {t('hours.')}</div>}
        </div>
      )}

      <div className="card section table-card">
        <table>
          <thead><tr><th>{t('Member')}</th><th>{t('Role')}</th><th>{t('Status')}</th><th>{t('Last sign-in')}</th><th /></tr></thead>
          <tbody>{users.map((u) => (
            <tr key={u.id} className={u.active ? '' : 'off'}>
              <td><div className="member"><span className="avatar sm">{u.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()}</span><div><b>{u.name}{u.id === me?.id ? ` (${t('you')})` : ''}</b><span className="hint" dir="ltr">{u.email}</span></div></div></td>
              <td><select className="mini-select" value={u.role} aria-label={t('Role')} onChange={(e) => act(() => api.patchUser(u.id, { role: e.target.value as Role }))}><option value="staff">{t('Staff')}</option><option value="admin">{t('Admin')}</option></select></td>
              <td><span className={`pill ${u.active ? 'ok' : 'neu'}`}>{t(u.active ? 'Active' : 'Turned off')}</span></td>
              <td className="hint">{u.last_seen ? ago(u.last_seen * 1000, lang) : '–'}</td>
              <td style={{ textAlign: 'end' }}><button className={`btn sm ${u.active ? 'danger' : ''}`} onClick={() => act(() => api.patchUser(u.id, { active: !u.active }))}>{t(u.active ? 'Turn off' : 'Turn on')}</button></td>
            </tr>
          ))}</tbody>
        </table>
      </div>

      <div className="card section">
        <h3>{t('Invite codes')}</h3>
        {invites.length === 0 ? <p className="hint" style={{ marginTop: 8 }}>{t('No codes yet. Make one to add a colleague.')}</p> : invites.map((i) => (
          <div className="up-row" key={i.code}><Icon name="key" />
            <div>{i.state === 'valid' ? <CopyCode code={i.code} /> : <b className="mono" dir="ltr" style={{ opacity: .6 }}>{i.code}</b>}<span className="hint">{t(i.role === 'admin' ? 'Admin' : 'Staff')} · {t('expires')} {date(i.expires)}</span></div>
            <span className={`pill ${i.state === 'valid' ? 'ok' : 'neu'}`}>{t({ valid: 'Not used yet', used: 'Used', expired: 'Expired' }[i.state])}</span>
            {i.state !== 'used' && <button className="btn sm quiet" onClick={() => act(() => api.deleteInvite(i.code))}>{t('Remove')}</button>}</div>
        ))}
      </div>

      <AnimatePresence>
        {modal && (
          <motion.div className="scrim-modal" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setModal(false)}>
            <motion.div className="modal" role="dialog" aria-modal="true" aria-label={t('Invite someone')} onClick={(e) => e.stopPropagation()}
              initial={{ opacity: 0, y: 24, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 12 }} transition={{ duration: 0.32, ease }}>
              <div className="modal-head"><span className="keytile"><Icon name="users" size={22} /></span><div><h2>{t('Invite someone')}</h2><p className="hint">{t('They get a code, set their own password, and it expires in 7 days.')}</p></div>
                <button className="icon-btn sm" onClick={() => setModal(false)} aria-label={t('Close')}><Icon name="x" size={14} /></button></div>
              {made ? (
                <div className="stack-gap">
                  <div className="made"><span className="tag">[ {t('Invite code')} ]</span><CopyCode code={made} /></div>
                  <div className="note">{t('Give this code to your colleague in person or by phone. On the sign-in page they choose “Join with invite code”.')}</div>
                  <button className="btn primary block" onClick={() => setModal(false)}>{t('Done')}</button>
                </div>
              ) : (
                <div className="stack-gap">
                  <span className="label">{t('Role')}</span>
                  <div className="role-pick">
                    {(['staff', 'admin'] as Role[]).map((r) => (
                      <button key={r} aria-pressed={role === r} onClick={() => setRole(r)}><b>{t(r === 'admin' ? 'Admin' : 'Staff')}</b>
                        <span>{t(r === 'admin' ? 'Everything staff can do, plus the dashboard and managing users.' : 'Ask questions, see sources, upload documents.')}</span></button>
                    ))}
                  </div>
                  <button className="btn primary block" onClick={() => act(async () => setMade((await api.newInvite(role)).code))}>{t('Make invite code')}</button>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
