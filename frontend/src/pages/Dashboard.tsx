// Usage numbers for admins. Everything here comes from the privacy-safe logs: counts and timings, no question text.
import { useEffect, useState } from 'react'
import { motion } from 'motion/react'
import { api, type Health, type Stats } from '../lib/api'
import { useApp } from '../lib/store'
import { Icon, ease } from '../lib/ui'

const RANGES = [7, 30, 90]
const CHANNELS: Record<string, string> = { web: 'Web page', api: 'API', ui: 'Streamlit chat', chat: 'Streamlit chat' }
const WARNINGS: Record<string, string> = {
  no_relevant_passage: 'No passage was relevant enough', uncited_answer: 'The answer cited no source', low_confidence: 'Low confidence: check the source',
  number_not_in_sources: 'A number in the answer was not in the sources', wrong_language: 'An Arabic answer came out mostly not in Arabic',
  unexpected_script: 'Unexpected characters in the answer', invalid_citation: 'The answer cited a source that does not exist',
}

function Bar({ label, value, total, color }: { label: string; value: number; total: number; color: string }) {
  const pct = total ? Math.round((100 * value) / total) : 0
  return (
    <div className="hbar"><div><span>{label}</span><span className="mono small">{value} · {pct}%</span></div>
      <div className="meter"><motion.i initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.6, ease }} style={{ background: color }} /></div></div>
  )
}

function Ring({ parts }: { parts: { value: number; color: string }[] }) {
  const total = parts.reduce((n, p) => n + p.value, 0) || 1
  const R = 54, C = 2 * Math.PI * R
  let offset = 0
  return (
    <svg viewBox="0 0 140 140" width="140" height="140" role="img" aria-label="Answer quality">
      <circle cx="70" cy="70" r={R} fill="none" stroke="var(--raised)" strokeWidth="16" />
      {parts.map((p, i) => {
        const len = (p.value / total) * C
        const el = <motion.circle key={i} cx="70" cy="70" r={R} fill="none" stroke={p.color} strokeWidth="16" strokeDasharray={`${Math.max(0, len - 2)} ${C}`}
          strokeDashoffset={-offset} transform="rotate(-90 70 70)" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.15 * i, duration: 0.4 }} />
        offset += len
        return el
      })}
    </svg>
  )
}

function Days({ byDay, days }: { byDay: Record<string, number>; days: number }) {
  const list = Array.from({ length: days }, (_, i) => {
    const d = new Date(); d.setUTCDate(d.getUTCDate() - (days - 1 - i))
    const key = d.toISOString().slice(0, 10)
    return { key, n: byDay[key] ?? 0 }
  })
  const max = Math.max(1, ...list.map((d) => d.n))
  return (
    <div className="days" role="img" aria-label="Questions per day">
      <div className="days-bars">
        {list.map((d, i) => (
          <motion.i key={d.key} title={`${d.key}: ${d.n}`} initial={{ height: 0 }} animate={{ height: `${Math.max(d.n ? 4 : 1, (100 * d.n) / max)}%` }}
            transition={{ duration: 0.5, delay: Math.min(0.6, i * 0.012), ease }} style={{ opacity: d.n ? 1 : 0.35 }} />
        ))}
      </div>
      <div className="days-axis mono small"><span>{list[0].key}</span><span>max {max}</span><span>{list[list.length - 1].key}</span></div>
    </div>
  )
}

export default function Dashboard() {
  const { t, user } = useApp()
  const [days, setDays] = useState(30)
  const [stats, setStats] = useState<Stats | null>(null)
  const [health, setHealth] = useState<Health | null>(null)
  const [users, setUsers] = useState<number | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    setStats(null); setError('')
    api.stats(days).then(setStats).catch((e) => setError(e.message))
    api.health().then(setHealth).catch(() => undefined)
    api.users().then((u) => setUsers(u.filter((x) => x.active).length)).catch(() => setUsers(null))
  }, [days])

  const n = stats?.questions ?? 0
  const refused = Math.round(((stats?.refused_pct ?? 0) / 100) * n)
  const answered = n - refused
  const flagged = Math.round(((stats?.answers_with_warning_pct ?? 0) / 100) * answered)
  const clean = answered - flagged
  const langs = stats?.by_language ?? {}
  const channels = stats?.by_channel ?? {}
  const warnings = Object.entries(stats?.warning_counts ?? {})

  return (
    <div>
      <div className="page-head">
        <div><h1>{t('Dashboard')}{user ? ` · ${user.name.split(' ')[0]}` : ''}</h1><p>{t('How the assistant was used. Counts and timings only: question text is never stored on the server.')}</p></div>
        <div className="seg3" role="group">{RANGES.map((d) => <button key={d} aria-pressed={days === d} onClick={() => setDays(d)}>{d} {t('days')}</button>)}</div>
      </div>
      {error && <div className="note bad">{error}</div>}
      {!!stats?.sample && <div className="note" role="status" style={{ marginBottom: 14 }}>{t('Includes sample data')}: {stats.sample} {t('made-up questions from the demo script. Remove them with: python scripts/seed_demo.py --clear')}</div>}
      <div className="kpis">
        <div className="card kpi"><span>{t('Questions')}</span><b>{stats ? n : '–'}</b><small>{t('in the last')} {days} {t('days')}</small></div>
        <div className="card kpi"><span>{t('Typical answer time')}</span><b>{stats?.seconds_median != null ? `${stats.seconds_median} s` : '–'}</b><small>{stats?.seconds_p95 != null ? `${t('slowest 5%')}: ${stats.seconds_p95} s` : t('no answers yet')}</small></div>
        <div className="card kpi"><span>{t('Not covered')}</span><b>{stats && n ? `${stats.refused_pct}%` : '–'}</b><small>{t('questions the documents could not answer')}</small></div>
        <div className="card kpi"><span>{t('Staff accounts')}</span><b>{users ?? '–'}</b><small>{t('active')}</small></div>
      </div>
      {stats && n === 0 ? (
        <div className="card empty"><span className="keytile"><Icon name="grid" size={22} /></span><h3>{t('No questions in this period')}</h3><p>{t('Numbers appear here after people start asking.')}</p></div>
      ) : stats && (
        <div className="dash-grid">
          <div className="card wide3">
            <h3>{t('Questions per day')}</h3><p className="hint">{t('How busy each day was')}</p>
            <Days byDay={stats.by_day ?? {}} days={days} />
          </div>
          <div className="card">
            <h3>{t('Answer quality')}</h3><p className="hint">{t('How well the documents covered each question')}</p>
            <div className="ring-row">
              <div className="ring"><Ring parts={[{ value: clean, color: 'var(--ok)' }, { value: flagged, color: 'var(--warn)' }, { value: refused, color: 'var(--border-strong)' }]} />
                <div className="ring-mid"><b>{n ? Math.round((100 * clean) / n) : 0}%</b><span>{t('clean')}</span></div></div>
              <ul className="legend">
                <li><i style={{ background: 'var(--ok)' }} />{t('Answered, no warning')}<b>{clean}</b></li>
                <li><i style={{ background: 'var(--warn)' }} />{t('Answered with a warning')}<b>{flagged}</b></li>
                <li><i style={{ background: 'var(--border-strong)' }} />{t('Not covered')}<b>{refused}</b></li>
              </ul>
            </div>
          </div>
          <div className="card">
            <h3>{t('Language of the question')}</h3><p className="hint">{t('Arabic and English')}</p>
            <div className="stack-gap">
              <Bar label="العربية" value={langs.ar ?? 0} total={n} color="var(--teal)" />
              <Bar label="English" value={langs.en ?? 0} total={n} color="#6366F1" />
            </div>
            <h3 style={{ marginTop: 22 }}>{t('Where questions came from')}</h3>
            <div className="stack-gap">{Object.entries(channels).map(([k, v]) => <Bar key={k} label={t(CHANNELS[k] ?? k)} value={v} total={n} color="var(--navy)" />)}</div>
          </div>
          <div className="card">
            <h3>{t('Emergency notices')}</h3><p className="hint">{t('Questions that looked urgent and got the emergency notice')}</p>
            <div className="bignum"><b style={{ color: stats.emergencies ? 'var(--bad)' : undefined }}>{stats.emergencies ?? 0}</b><Icon name="phone" size={22} /></div>
            <h3 style={{ marginTop: 22 }}>{t('Repeated questions')}</h3><p className="hint">{t('Asked more than once (matched by a private fingerprint, not the text)')}</p>
            <div className="bignum"><b>{stats.repeated_questions ?? 0}</b></div>
          </div>
          <div className="card wide">
            <h3>{t('Warnings shown on answers')}</h3>
            {warnings.length === 0 ? <p className="hint" style={{ marginTop: 10 }}>{t('None in this period.')}</p> : (
              <table><thead><tr><th>{t('Warning')}</th><th style={{ width: 90 }}>{t('Times')}</th></tr></thead>
                <tbody>{warnings.map(([w, c]) => <tr key={w}><td dir="auto">{t(WARNINGS[w] ?? w.replace(/_/g, ' '))}</td><td className="mono">{c}</td></tr>)}</tbody></table>
            )}
          </div>
          <div className="card">
            <h3>{t('System')}</h3>
            <dl className="sys">
              <dt>{t('Status')}</dt><dd><span className={`pill ${health?.status === 'ok' ? 'ok' : 'warn'}`}>{health?.status ?? '–'}</span></dd>
              <dt>{t('Documents')}</dt><dd className="mono">{health?.documents ?? '–'}</dd>
              <dt>{t('Passages')}</dt><dd className="mono">{health?.passages ?? '–'}</dd>
              <dt>{t('Answer model')}</dt><dd className="mono">{health?.llm ?? '–'}</dd>
              <dt>{t('Search model')}</dt><dd className="mono">{health?.embedding_model ?? '–'}</dd>
              <dt>{t('Re-ranker')}</dt><dd className="mono">{health?.reranker ?? t('off')}</dd>
            </dl>
          </div>
        </div>
      )}
    </div>
  )
}
