// Ask a question and read the answer next to its sources.
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, askStream, ApiError, docUrl, mineUrl, type Answer, type Citation, type DocInfo, type UploadResult } from '../lib/api'
import { ago, loadHistory, saveToHistory, useApp, type HistoryItem } from '../lib/store'
import { Icon, ease } from '../lib/ui'

type Phase = { kind: 'idle' } | { kind: 'asking'; question: string; text: string; notice: string | null } | { kind: 'done'; answer: Answer } | { kind: 'error'; question: string; message: string }
const MATCH = { strong: ['ok', 'Strong match'], partial: ['warn', 'Partial match'], weak: ['bad', 'Weak match'] } as const
const DIGITS = '٠١٢٣٤٥٦٧٨٩'
const toInt = (s: string) => parseInt(s.replace(/[٠-٩]/g, (d) => String(DIGITS.indexOf(d))), 10)

/** The answer as sentences; each knows which sources it cites. A marker on its own line belongs to the sentence before it. */
function sentences(text: string) {
  const out: { text: string; cites: number[] }[] = []
  for (const raw of text.split(/(?<=[.!?؟。])\s+|\n+/)) {
    const cites: number[] = []
    const clean = raw.replace(/\s*\[([\d٠-٩]+)\]/g, (_, n) => { cites.push(toInt(n)); return '' }).trim()
    if (clean && /[\p{L}\p{N}]/u.test(clean)) out.push({ text: clean, cites: [...new Set(cites)] })
    else if (out.length) out[out.length - 1].cites = [...new Set([...out[out.length - 1].cites, ...cites])]
  }
  return out
}

const words = (s: string) => new Set(s.toLowerCase().match(/[\p{L}\p{N}/.,]+/gu)?.filter((w) => w.length > 2) ?? [])
/** Split a source passage into lines and mark the one or two lines closest to the answer sentence (by shared words). */
function closestLine(excerpt: string, sentence: string) {
  const lines = excerpt.split(/\n+/).map((l) => l.trim()).filter(Boolean)
  const want = words(sentence)
  const score = (text: string) => { const have = words(text); let hit = 0; want.forEach((w) => { if (have.has(w)) hit++ }); return want.size ? hit / want.size : 0 }
  let from = -1, to = -1, best = 0
  lines.forEach((line, i) => {
    const one = score(line)
    if (one > best) { best = one; from = i; to = i }
    if (i + 1 < lines.length) { const two = score(`${line} ${lines[i + 1]}`); if (two > best + 0.15) { best = two; from = i; to = i + 1 } }
  })
  return best >= 0.5 ? { lines, from, to } : { lines, from: -1, to: -1 }
}

function AskBox({ onAsk, busy, compact, filter, setFilter, onFiles }: {
  onAsk: (q: string) => void; busy: boolean; compact?: boolean; filter: '' | 'ar' | 'en'; setFilter: (f: '' | 'ar' | 'en') => void; onFiles: (f: File[]) => void
}) {
  const { t, lang, user, accounts } = useApp()
  const mine = accounts && !!user      // signed in: files added here are private to this person
  const [q, setQ] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const submit = (e: FormEvent) => { e.preventDefault(); if (q.trim() && !busy) { onAsk(q.trim()); setQ('') } }
  return (
    <form className={`askbox${compact ? ' compact' : ''}`} onSubmit={submit}>
      <div className="askrow">
        <Icon name="search" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t(compact ? 'Ask a follow-up or a new question…' : 'Ask a question…  اكتب سؤالك…')} aria-label={t('Your question')} maxLength={2000} dir="auto" />
        <button className="go" disabled={busy || !q.trim()} aria-label={t('Ask')}>{busy ? <span className="spin" /> : <Icon name="arrow" flip={lang === 'ar'} />}</button>
      </div>
      {!compact && (
        <div className="askopts">
          <label className="chip"><Icon name="layers" size={15} />
            <select value={filter} onChange={(e) => setFilter(e.target.value as '' | 'ar' | 'en')} aria-label={t('Answer from')}>
              <option value="">{t('All documents')}</option><option value="en">{t('English documents')}</option><option value="ar">{t('Arabic documents')}</option>
            </select></label>
          <button type="button" className="chip" onClick={() => file.current?.click()}><Icon name="up" size={15} /> {t(mine ? 'Upload a file only for me' : 'Upload a PDF')}</button>
          <input ref={file} type="file" accept=".pdf,.docx,.txt,.md" multiple hidden onChange={(e) => { if (e.target.files?.length) onFiles([...e.target.files]); e.target.value = '' }} />
        </div>
      )}
    </form>
  )
}

function Evidence({ answer, active, setActive, sentence }: { answer: Answer; active: number; setActive: (n: number) => void; sentence: string }) {
  const { t } = useApp()
  const mark = useRef<HTMLSpanElement>(null)
  const c: Citation | undefined = answer.citations.find((x) => x.number === active) ?? answer.citations[0]
  const cands = answer.details?.candidates ?? []
  const { lines, from, to } = useMemo(() => closestLine(c?.excerpt ?? '', sentence), [c, sentence])
  useEffect(() => { mark.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }) }, [from, c])
  return (
    <aside className="evidence">
      {c && (
        <div className="card">
          <div className="ev-head"><h3>{t('Evidence')}</h3>
            <div className="ev-tabs" role="tablist">{answer.citations.map((x) => (
              <button key={x.number} role="tab" aria-selected={x.number === c.number} onClick={() => setActive(x.number)}><span className="num">{x.number}</span> {t('Source')}</button>
            ))}</div></div>
          <AnimatePresence mode="wait">
            <motion.div key={c.number} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -12 }} transition={{ duration: 0.18, ease }}>
              <div className="ev-file"><span className="fi"><Icon name="file" size={22} /></span>
                <div><b dir="auto">{c.title || c.source}</b><span className="mono" dir="ltr">{c.source} · {t(c.pages.includes('-') ? 'Pages' : 'Page')} {c.pages}</span>
                  <a className="doc-open" href={c.private && c.doc_id ? mineUrl(c.doc_id, c.source, c.pages) : docUrl(c.source, c.pages)} target="_blank" rel="noopener">{t('Open at this page')}</a>
                  {c.private && <span className="pill neu" style={{ justifySelf: 'start' }}>{t('From my documents')}</span>}</div></div>
              <div className="ev-match"><span className={`pill ${MATCH[c.match][0]}`}>{t(MATCH[c.match][1])}</span>
                <div className="meter" aria-hidden="true"><motion.i initial={{ width: 0 }} animate={{ width: `${Math.round(c.relevance * 100)}%` }} transition={{ duration: 0.5, ease }} /></div>
                <span className="mono small">{Math.round(c.relevance * 100)}%</span></div>
              <div className="tag" style={{ marginTop: 16 }}>[ {t('Supporting text')} ]</div>
              <blockquote className="excerpt" dir="auto" lang={c.language || undefined}>{lines.map((line, i) => (
                from >= 0 && i >= from && i <= to
                  ? <span key={i} className="hl" ref={i === from ? mark : undefined}>{line} </span> : <span key={i}>{line} </span>))}</blockquote>
              {from >= 0 && <p className="tip" style={{ marginTop: 8 }}>{t('The marked line is the closest to the sentence you picked.')}</p>}
            </motion.div>
          </AnimatePresence>
        </div>
      )}
      {cands.length > 0 && (
        <div className="card">
          <div className="ev-head"><h3>{t('Passages checked')}</h3><span className="mono small">{cands.filter((x) => x.used).length} / {cands.length} {t('used')}</span></div>
          {cands.map((x, i) => (
            <div className="cand" key={i}>
              <div><span className="mono" dir="ltr">{x.source} · p.{x.pages}</span><span className={`small ${x.used ? 'used' : ''}`}>{t(x.used ? 'Used' : 'Not used')}</span></div>
              <div className="meter thin"><i style={{ width: `${Math.max(3, Math.round((x.rerank ?? x.vector) * 100))}%`, background: x.used ? 'var(--teal)' : 'var(--border-strong)' }} /></div>
            </div>
          ))}
        </div>
      )}
    </aside>
  )
}

function AnswerView({ answer, onNew }: { answer: Answer; onNew: () => void }) {
  const { t } = useApp()
  const [active, setActive] = useState(answer.citations[0]?.number ?? 0)
  const [picked, setPicked] = useState(0)
  const [copied, setCopied] = useState(false)
  const parts = useMemo(() => sentences(answer.answer), [answer.answer])
  const best = answer.citations.reduce<Citation | null>((b, c) => (!b || c.relevance > b.relevance ? c : b), null)
  const rtl = answer.language === 'ar'
  const pick = (i: number) => { if (parts[i]?.cites[0]) { setPicked(i); setActive(parts[i].cites[0]) } }
  const shown = parts[picked]?.cites.includes(active) ? picked : parts.findIndex((p) => p.cites.includes(active))
  const copy = async () => {
    const sources = answer.citations.map((c) => `[${c.number}] ${c.source}, ${t('page')} ${c.pages}`).join('\n')
    try { await navigator.clipboard.writeText(`${answer.question}\n\n${answer.answer}\n\n${sources}`); setCopied(true); setTimeout(() => setCopied(false), 1800) } catch { /* clipboard blocked */ }
  }
  return (
    <div className={`answer-grid${answer.citations.length ? '' : ' single'}`}>
      <div>
        {answer.safety_notice && (
          <motion.div className="emergency" role="alert" initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} dir="auto">
            <Icon name="phone" size={22} /><div>{answer.safety_notice}</div></motion.div>
        )}
        <div className="card answer" dir={rtl ? 'rtl' : 'ltr'} lang={answer.language}>
          <h1 dir="auto">{answer.question}</h1>
          <div className="meta" dir="ltr">
            {answer.refused ? <span className="pill neu">{t('Not covered')}</span> : best && <span className={`pill ${MATCH[best.match][0]}`}>{t(MATCH[best.match][1])}</span>}
            <span className="pill neu">{answer.citations.length} {t(answer.citations.length === 1 ? 'source' : 'sources')}</span>
            <span className="pill neu">{answer.language === 'ar' ? 'العربية' : 'English'}</span>
            <span className="mono small"><Icon name="clock" size={13} /> {answer.seconds}s</span>
          </div>
          {answer.refused ? (
            <div className="refused"><b>{t('Your documents don’t cover this.')}</b><p dir="auto">{answer.answer}</p></div>
          ) : (
            <div className="sents">{parts.map((s, i) => (
              <motion.button key={i} type="button" className={`sent${s.cites.includes(active) && i === shown ? ' on' : s.cites.includes(active) ? ' soft' : ''}${s.cites.length ? '' : ' plain'}`}
                initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25, delay: Math.min(i, 8) * 0.035, ease }}
                onClick={() => pick(i)} onMouseEnter={() => pick(i)} disabled={!s.cites.length}>
                <span>{s.text}</span><span className="cites">{s.cites.map((n) => <span className="num" key={n}>{n}</span>)}</span>
              </motion.button>
            ))}</div>
          )}
          {!answer.refused && answer.citations.length > 0 && <p className="tip"><Icon name="eye" size={14} /> {t('Point at a sentence to see where it came from.')}</p>}
          {answer.warnings.map((w) => <div className="note warn" key={w} dir="auto"><Icon name="alert" size={15} /> {w}</div>)}
          <div className="actions" dir="ltr">
            <button className="btn sm" onClick={copy}><Icon name={copied ? 'check' : 'copy'} size={15} /> {t(copied ? 'Copied' : 'Copy with sources')}</button>
            <button className="btn sm quiet" onClick={onNew}><Icon name="plus" size={15} /> {t('New question')}</button>
          </div>
          <div className="disclaimer" dir="auto"><Icon name="shield" size={15} /> {answer.disclaimer}</div>
        </div>
      </div>
      {answer.citations.length > 0 && <Evidence answer={answer} active={active} setActive={setActive} sentence={parts[shown]?.text ?? ''} />}
    </div>
  )
}

export default function Ask() {
  const { t, user, lang, accounts } = useApp()
  const [params, setParams] = useSearchParams()
  const [phase, setPhase] = useState<Phase>({ kind: 'idle' })
  const [filter, setFilter] = useState<'' | 'ar' | 'en'>('')
  const [docs, setDocs] = useState<DocInfo[] | null>(null)
  const [recent, setRecent] = useState<HistoryItem[]>([])
  const [upload, setUpload] = useState<{ busy: boolean; results: UploadResult[]; error: string }>({ busy: false, results: [], error: '' })
  const abort = useRef<AbortController | null>(null)

  const refresh = useCallback(() => { api.documents().then(setDocs).catch(() => setDocs([])); setRecent(loadHistory(user).slice(0, 4)) }, [user])
  useEffect(refresh, [refresh])
  useEffect(() => {   // open a saved answer from History
    const id = params.get('h')
    if (!id) return
    const item = loadHistory(user).find((h) => h.id === id)
    if (item) setPhase({ kind: 'done', answer: item.answer })
  }, [params, user])
  useEffect(() => () => abort.current?.abort(), [])

  const ask = async (question: string) => {
    abort.current?.abort()
    const ctl = new AbortController(); abort.current = ctl
    if (params.get('h')) setParams({}, { replace: true })
    setPhase({ kind: 'asking', question, text: '', notice: null })
    try {
      const answer = await askStream(question, filter || null, {
        onToken: (tok) => setPhase((p) => (p.kind === 'asking' ? { ...p, text: p.text + tok } : p)),
        onNotice: (notice) => setPhase((p) => (p.kind === 'asking' ? { ...p, notice } : p)),
      }, ctl.signal)
      saveToHistory(user, answer)
      setPhase({ kind: 'done', answer }); refresh()
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
      setPhase({ kind: 'error', question, message: e instanceof ApiError ? e.message : t('Something went wrong. Try again.') })
    }
  }
  const stop = () => { abort.current?.abort(); setPhase({ kind: 'idle' }) }
  const reset = () => { if (params.get('h')) setParams({}, { replace: true }); setPhase({ kind: 'idle' }) }
  const onFiles = async (files: File[]) => {
    setUpload({ busy: true, results: [], error: '' })
    const shared = !accounts      // with accounts on, files added from this page are private to the person
    try { const r = await (shared ? api.upload(files) : api.uploadMine(files)); setUpload({ busy: false, results: r.results, error: '' }); refresh() }
    catch (e) { setUpload({ busy: false, results: [], error: e instanceof ApiError ? e.message : t('The upload failed. Try again.') }) }
  }

  const hour = new Date().getHours()
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'
  const pages = docs?.reduce((n, d) => n + d.pages, 0) ?? 0
  const langs = new Set(docs?.map((d) => d.language)).size
  const busy = phase.kind === 'asking'

  if (phase.kind === 'idle') {
    return (
      <div className="ask-home">
        <div>
          <motion.section className="ask-hero" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease }}>
            <h1>{t(greeting)}{user ? `, ${user.name.split(' ')[0]}` : ''}</h1>
            <p>{t('Ask about anything in your documents, or drop in a new PDF and ask about it.')}</p>
            <AskBox onAsk={ask} busy={busy} filter={filter} setFilter={setFilter} onFiles={onFiles} />
          </motion.section>
          <AnimatePresence>
            {(upload.busy || upload.results.length > 0 || upload.error) && (
              <motion.div className="card upload-state" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
                {upload.busy && <div className="row"><span className="spin" /> {t(!accounts ? 'Reading the file and adding it to your documents. This can take a minute.' : 'Reading the file and adding it to My documents. Only you can ask about it; it is not added to the clinic documents.')}</div>}
                {upload.error && <div className="err">{upload.error}</div>}
                {upload.results.map((r) => (
                  <div className="row" key={r.filename}><Icon name="file" /><b dir="ltr">{r.filename}</b>
                    <span className={`pill ${r.status === 'added' ? 'ok' : r.status === 'duplicate' ? 'neu' : 'bad'}`}>{t({ added: 'Added', duplicate: 'Already there', rejected: 'Not added' }[r.status])}</span>
                    <span className="hint">{r.message}</span></div>
                ))}
              </motion.div>
            )}
          </AnimatePresence>
          {docs && docs.length === 0 && (
            <div className="card empty"><span className="keytile"><Icon name="up" size={22} /></span><h3>{t('Add your first document')}</h3>
              <p>{t(user?.role === 'staff' ? 'There are no documents yet. Ask your admin to add some.' : 'Marjaa can only answer from documents you upload. Start with one PDF.')}</p></div>
          )}
          {recent.length > 0 && (
            <section className="card recent">
              <div className="ev-head"><h3>{t('Your recent questions')}</h3><Link to="/app/history" className="link">{t('View history')}</Link></div>
              {recent.map((h, i) => (
                <motion.div key={h.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
                  <Link to={`/app/ask?h=${h.id}`} className="recent-row"><Icon name="history" size={16} /><span dir="auto">{h.answer.question}</span>
                    <span className={`pill ${h.answer.refused ? 'neu' : 'ok'}`}>{t(h.answer.refused ? 'Not covered' : 'Answered')}</span><small>{ago(h.at, lang)}</small></Link>
                </motion.div>
              ))}
            </section>
          )}
        </div>
        <aside className="ask-side">
          <div className="card">
            <div className="ev-head"><h3>{t('Your documents')}</h3><Link to="/app/library" className="link">{t('See all')}</Link></div>
            <div className="trio"><div><b>{docs?.length ?? '–'}</b><span>{t('Documents')}</span></div><div><b>{docs ? pages : '–'}</b><span>{t('Pages')}</span></div><div><b>{docs ? langs : '–'}</b><span>{t('Languages')}</span></div></div>
          </div>
          <div className="card">
            <h3>{t('How answers work')}</h3>
            <ol className="how-list">
              <li><span className="num">1</span><div><b>{t('Finds the passages')}</b>{t('Searches your documents for the parts that match.')}</div></li>
              <li><span className="num">2</span><div><b>{t('Writes from them only')}</b>{t('No outside knowledge is added.')}</div></li>
              <li><span className="num">3</span><div><b>{t('Shows the evidence')}</b>{t('File name, page and supporting text for every source.')}</div></li>
            </ol>
          </div>
          <div className="note bad"><Icon name="phone" size={15} /> {t('In an emergency, call your local emergency number. This assistant is not for urgent care.')}</div>
        </aside>
      </div>
    )
  }

  return (
    <div className="ask-run">
      <AskBox onAsk={ask} busy={busy} compact filter={filter} setFilter={setFilter} onFiles={onFiles} />
      {phase.kind === 'asking' && (
        <div className="card answer" aria-live="polite">
          <h1 dir="auto">{phase.question}</h1>
          {phase.notice && <div className="emergency" role="alert" dir="auto"><Icon name="phone" size={22} /><div>{phase.notice}</div></div>}
          <div className="progress"><span className="spin" /> {t(phase.text ? 'Writing the answer from your documents…' : 'Finding the passages that match…')}</div>
          {phase.text && <p className="stream" dir="auto">{phase.text}<span className="caret" /></p>}
          <button className="btn sm" onClick={stop}><Icon name="stop" size={15} /> {t('Stop')}</button>
        </div>
      )}
      {phase.kind === 'error' && (
        <div className="card answer">
          <span className="keytile bad"><Icon name="alert" size={22} /></span>
          <h1>{t('The answer couldn’t be written')}</h1>
          <p className="hint" dir="auto">{phase.message}</p>
          <div className="actions"><button className="btn primary sm" onClick={() => ask(phase.question)}>{t('Try again')}</button><button className="btn sm quiet" onClick={reset}>{t('Back')}</button></div>
        </div>
      )}
      {phase.kind === 'done' && <AnswerView key={phase.answer.question + phase.answer.seconds} answer={phase.answer} onNew={reset} />}
    </div>
  )
}
