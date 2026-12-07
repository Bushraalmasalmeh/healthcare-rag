// The documents Marjaa answers from, and adding more.
import { useCallback, useEffect, useRef, useState, type DragEvent } from 'react'
import { motion } from 'motion/react'
import { api, ApiError, type DocInfo, type UploadResult } from '../lib/api'
import { useApp } from '../lib/store'
import { Icon } from '../lib/ui'

export default function Library() {
  const { t } = useApp()
  const [docs, setDocs] = useState<DocInfo[] | null>(null)
  const [passages, setPassages] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [results, setResults] = useState<UploadResult[]>([])
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const [filter, setFilter] = useState<'all' | 'ar' | 'en' | 'check'>('all')
  const input = useRef<HTMLInputElement>(null)

  const load = useCallback(() => {
    api.documents().then(setDocs).catch((e) => { setDocs([]); setError(e.message) })
    api.health().then((h) => setPassages(h.passages)).catch(() => undefined)
  }, [])
  useEffect(load, [load])

  const send = async (files: File[]) => {
    if (!files.length || busy) return
    setBusy(true); setError(''); setResults([])
    try { setResults((await api.upload(files)).results); load() }
    catch (e) { setError(e instanceof ApiError ? e.message : t('The upload failed. Try again.')) }
    setBusy(false)
  }
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); send([...e.dataTransfer.files]) }
  const shown = (docs ?? []).filter((d) => filter === 'all' || (filter === 'check' ? d.warnings.length > 0 : d.language === filter))
  const count = (l: string) => (docs ?? []).filter((d) => d.language === l).length
  const needCheck = (docs ?? []).filter((d) => d.warnings.length).length

  return (
    <div>
      <div className="page-head">
        <div><h1>{t('Documents')}</h1><p>{t('Marjaa answers only from these files. New files can be cited as soon as they finish loading.')}</p></div>
        <button className="btn primary" onClick={() => input.current?.click()} disabled={busy}><Icon name="up" /> {t('Upload documents')}</button>
        <input ref={input} type="file" accept=".pdf,.docx,.txt,.md" multiple hidden onChange={(e) => { send([...(e.target.files ?? [])]); e.target.value = '' }} />
      </div>
      <div className="kpis">
        <div className="card kpi"><span>{t('Documents')}</span><b>{docs?.length ?? '–'}</b></div>
        <div className="card kpi"><span>{t('Pages')}</span><b>{docs ? docs.reduce((n, d) => n + d.pages, 0) : '–'}</b></div>
        <div className="card kpi"><span>{t('Passages indexed')}</span><b>{passages ?? '–'}</b></div>
        <div className="card kpi"><span>{t('Languages')}</span><b className="mono">{count('ar')} AR · {count('en')} EN</b></div>
      </div>
      <div className="lib-grid">
        <button className={`drop${over ? ' over' : ''}`} onClick={() => input.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop} disabled={busy}>
          {busy ? <span className="spin" /> : <Icon name="up" size={26} />}
          <b>{t(busy ? 'Reading and indexing…' : 'Drop files here or browse')}</b>
          <small>{t(busy ? 'This can take a minute. Questions wait until it finishes.' : 'PDF, Word, TXT or Markdown · Arabic or English · up to 50 MB each')}</small>
        </button>
        <div className="card">
          <h3>{t('Last upload')}</h3>
          {error && <div className="err" style={{ marginTop: 10 }}>{error}</div>}
          {!results.length && !error && <p className="hint" style={{ marginTop: 10 }}>{t('Files you add show up here with what happened to each one.')}</p>}
          {results.map((r) => (
            <div className="up-row" key={r.filename}><Icon name="file" /><div><b dir="ltr">{r.filename}</b><span className="hint">{r.message}{r.warnings.length ? ` ${r.warnings.join(' ')}` : ''}</span></div>
              <span className={`pill ${r.status === 'added' ? 'ok' : r.status === 'duplicate' ? 'neu' : 'bad'}`}>{t({ added: 'Added', duplicate: 'Already there', rejected: 'Not added' }[r.status])}</span></div>
          ))}
          <div className="note" style={{ marginTop: 12 }}>{t('Scanned PDFs (pictures of pages) have no text to read yet and are refused.')}</div>
        </div>
      </div>
      <div className="toolbar"><div className="chips" role="group">
        {([['all', `${t('All')} ${docs?.length ?? 0}`], ['ar', `${t('Arabic')} ${count('ar')}`], ['en', `${t('English')} ${count('en')}`], ['check', `${t('Needs a check')} ${needCheck}`]] as const).map(([k, label]) => (
          <button key={k} className="chip" aria-pressed={filter === k} onClick={() => setFilter(k)}>{label}</button>))}
      </div></div>
      {docs === null ? <div className="card empty"><span className="spin" /></div> : shown.length === 0 ? (
        <div className="card empty"><span className="keytile"><Icon name="book" size={22} /></span><h3>{t(docs.length ? 'Nothing in this filter' : 'No documents yet')}</h3><p>{t(docs.length ? 'Pick another filter.' : 'Upload a PDF to start asking questions.')}</p></div>
      ) : (
        <div className="doc-grid">{shown.map((d, i) => (
          <motion.article className="card doc" key={d.source} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * 0.035 }}>
            <div className="doc-top"><span className="fi"><Icon name="file" size={22} /></span><span className={`pill ${d.warnings.length ? 'warn' : 'ok'}`}>{t(d.warnings.length ? 'Needs a check' : 'Ready')}</span></div>
            <h3 dir="auto">{d.title || d.source}</h3>
            <span className="mono small" dir="ltr">{d.source}</span>
            <div className="doc-meta"><span className="pill neu">{d.language === 'ar' ? 'العربية' : 'English'}</span><span className="mono small">{d.pages} {t(d.pages === 1 ? 'page' : 'pages')}</span></div>
            {d.warnings.map((w) => <div className="note warn" key={w}>{w}</div>)}
          </motion.article>
        ))}</div>
      )}
    </div>
  )
}
