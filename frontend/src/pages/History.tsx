// Your own questions, kept in this browser only.
import { useMemo, useState } from 'react'
import { motion } from 'motion/react'
import { Link } from 'react-router-dom'
import { ago, clearHistory, loadHistory, removeFromHistory, useApp } from '../lib/store'
import { Icon } from '../lib/ui'

type Filter = 'all' | 'answered' | 'refused' | 'ar' | 'en'
const FILTERS: [Filter, string][] = [['all', 'All'], ['answered', 'Answered'], ['refused', 'Not covered'], ['ar', 'Arabic'], ['en', 'English']]

export default function History() {
  const { t, user, lang } = useApp()
  const [items, setItems] = useState(() => loadHistory(user))
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [confirm, setConfirm] = useState(false)
  const shown = useMemo(() => items.filter((h) => {
    const a = h.answer
    if (q && !a.question.toLowerCase().includes(q.toLowerCase())) return false
    return filter === 'all' || (filter === 'answered' && !a.refused) || (filter === 'refused' && a.refused) || a.language === filter
  }), [items, q, filter])

  return (
    <div className="narrow">
      <div className="page-head">
        <div><h1>{t('Your questions')}</h1><p>{items.length} {t('saved in this browser. Open one to see the answer and its sources again.')}</p></div>
        {items.length > 0 && (confirm
          ? <div className="row"><span className="hint">{t('Delete all of them?')}</span><button className="btn sm danger" onClick={() => { clearHistory(user); setItems([]); setConfirm(false) }}>{t('Yes, delete')}</button><button className="btn sm quiet" onClick={() => setConfirm(false)}>{t('Cancel')}</button></div>
          : <button className="btn sm danger" onClick={() => setConfirm(true)}><Icon name="trash" size={15} /> {t('Clear history')}</button>)}
      </div>
      <div className="toolbar">
        <div className="input grow"><Icon name="search" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('Search your questions')} aria-label={t('Search your questions')} dir="auto" /></div>
        <div className="chips" role="group">{FILTERS.map(([k, label]) => <button key={k} className="chip" aria-pressed={filter === k} onClick={() => setFilter(k)}>{t(label)}</button>)}</div>
      </div>
      {shown.length === 0 ? (
        <div className="card empty"><span className="keytile"><Icon name="history" size={22} /></span><h3>{t(items.length ? 'Nothing matches' : 'No questions yet')}</h3>
          <p>{t(items.length ? 'Try another word or filter.' : 'Questions you ask appear here so you can see their answers and sources again. Only you can see them.')}</p>
          {!items.length && <Link className="btn primary sm" to="/app/ask">{t('Ask a question')}</Link>}</div>
      ) : (
        <div className="card list">{shown.map((h, i) => (
          <motion.div className="list-row" key={h.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * 0.035 }}>
            <Link to={`/app/ask?h=${h.id}`} className="list-main"><Icon name="chat" size={16} /><span dir="auto">{h.answer.question}</span></Link>
            <span className={`pill ${h.answer.refused ? 'neu' : 'ok'}`}>{t(h.answer.refused ? 'Not covered' : 'Answered')}</span>
            <span className="pill neu">{h.answer.citations.length} {t(h.answer.citations.length === 1 ? 'source' : 'sources')}</span>
            <small>{ago(h.at, lang)}</small>
            <button className="icon-btn sm" aria-label={t('Delete')} onClick={() => { removeFromHistory(user, h.id); setItems(loadHistory(user)) }}><Icon name="x" size={14} /></button>
          </motion.div>
        ))}</div>
      )}
      <div className="note"><Icon name="lock" size={14} /> {t('History lives in this browser only. It is not sent to the server and other staff cannot see it. Clearing your browser data removes it.')}</div>
    </div>
  )
}
