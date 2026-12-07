// Public landing page. Richer motion than the app, but nothing heavy: no 3D, no video.
import { useRef, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Link } from 'react-router-dom'
import { useApp } from '../lib/store'
import { Icon, Seal, SealTile, ThemeToggle, ease } from '../lib/ui'
import '../styles/landing.css'

function Reveal({ children, className, delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  return (
    <motion.div className={className} initial={{ opacity: 0, y: 30 }} whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '0px 0px -12% 0px' }} transition={{ duration: 0.6, delay, ease }}>{children}</motion.div>
  )
}
const panel = { initial: { opacity: 0, y: 12 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: -8 }, transition: { duration: 0.28, ease } }
const rise = (i: number) => ({ initial: { opacity: 0, y: 26 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.6, delay: 0.08 * i, ease } })

function Marker({ children, delay = 0.5 }: { children: ReactNode; delay?: number }) {
  return (
    <span className="mk">
      <motion.i initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ duration: 0.8, delay, ease }} />
      {children}
    </span>
  )
}

const MARQUEE = ['Answers from your own guidelines', 'Arabic and English', 'Every answer shows its page', 'Says so when the documents are silent', 'Urgent symptoms get a safety notice', 'Stays inside the clinic']
const STEPS = [
  { n: '01', title: 'Upload', text: 'Add the guidelines, protocols and patient leaflets your clinic already uses, as PDFs.' },
  { n: '02', title: 'Ask', text: 'Type a health question in Arabic or English, the way you would ask a colleague.' },
  { n: '03', title: 'Verify', text: 'Read the answer next to its source before you rely on it: file, page and the supporting text.' },
]
const FileSrc = ({ name, page }: { name: string; page: string }) => (
  <div className="src"><div className="fi"><Icon name="file" size={22} /></div><div><b>{name}</b><span>{page}</span></div></div>
)

export default function Landing() {
  const { user, accounts } = useApp()
  const [step, setStep] = useState(0)
  const [demo, setDemo] = useState(0)
  const root = useRef<HTMLDivElement>(null)
  const go = (id: string) => () => root.current?.querySelector(`#${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const enter = user || !accounts ? { to: '/app/ask', label: 'Open Marjaa' } : { to: '/signin', label: 'Sign in to Marjaa' }

  return (
    <div className="lp" ref={root} dir="ltr" lang="en">
      <div className="blob b1" /><div className="blob b2" />

      <header className="wrap">
        <motion.nav className="nav" aria-label="Main" initial={{ opacity: 0, y: -16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease }}>
          <SealTile size={38} /><span className="name">Marjaa<span className="ar">مرجع</span></span>
          <div className="links">
            <button onClick={go('how')}>How it works</button><button onClick={go('try')}>Try it</button>
            <button onClick={go('features')}>Why trust it</button><button onClick={go('where')}>Where it helps</button>
          </div>
          <ThemeToggle className="ibtn" />
          <Link className="cta sm" to={enter.to}>{user || !accounts ? 'Open' : 'Sign in'} <Icon name="arrow" size={16} /></Link>
        </motion.nav>
      </header>

      <section className="wrap hero">
        <motion.div className="tag" {...rise(0)}>[ For clinic and hospital staff &nbsp;·&nbsp; <span className="ar" style={{ letterSpacing: 0 }}>عربي</span> + English ]</motion.div>
        <h1>
          <motion.span className="word" {...rise(1)}>Health answers from</motion.span><br />
          <motion.span className="word l2" {...rise(2)}>your own <b><Marker delay={0.75}>guidelines</Marker></b><span className="obj pg">p.7</span></motion.span>
        </h1>
        <motion.div className="sub" {...rise(3)}>
          <p>Marjaa helps care teams find what their clinic's own health documents say, in Arabic or English. Every answer shows the page it came from, so you can check it before you rely on it.</p>
          <div>
            <div className="acts"><Link className="cta" to={enter.to}>{enter.label} <Icon name="arrow" /></Link><button className="ghost" onClick={go('how')}>See how it works</button></div>
            <div className="fine">Staff accounts only · join with an invite code from your admin</div>
          </div>
        </motion.div>

        <div className="mosaic">
          <motion.div className="pane pA" {...rise(4)}>
            <div className="tag">[ One question, one proof ]</div>
            <div className="acard">
              <div className="q">What is the blood pressure goal for people with diabetes?</div>
              <div className="s"><span>For most people with diabetes, the goal is below 140/90 mm Hg.</span><span className="num">1</span></div>
              <div className="s2"><span>Your care team may set a different goal for you.</span><span className="num">1</span></div>
              <div className="f"><span>diabetes-4-steps.pdf · p.7</span><span className="pill fix">Strong match</span></div>
            </div>
          </motion.div>
          <motion.div className="pane pB" {...rise(5)}><div className="cap">mar·jaa &nbsp;/ noun</div><div><div className="big">مرجع</div><div className="cap" style={{ marginTop: 10 }}>1. a reference &nbsp; 2. the source you go back to</div></div></motion.div>
          <motion.div className="pane pC" {...rise(6)}>
            <div className="tag">[ Source ]</div>
            <FileSrc name="diabetes-4-steps.pdf" page="Page 7 of 20" />
            <div><div className="meter"><motion.i initial={{ width: 0 }} animate={{ width: '88%' }} transition={{ duration: 1, delay: 1, ease }} /></div><div className="fine" style={{ marginTop: 8 }}>Strong match with the question</div></div>
          </motion.div>
          <motion.div className="pane pD" {...rise(7)}><div className="tag">[ Supporting text ]</div><q>…the blood pressure goal is below 140/90 mm Hg.</q></motion.div>
          <motion.div className="pane pE" {...rise(8)}><div style={{ color: '#7FE3DD' }}><Icon name="server" size={22} /></div><div><div className="z">0</div><div className="cap" style={{ marginTop: 8 }}>files sent to the cloud</div></div></motion.div>
        </div>
      </section>

      <div className="mq" aria-hidden="true"><div className="track">{[...MARQUEE, ...MARQUEE].map((m, i) => <span key={i}>{m}</span>)}</div></div>

      <section className="wrap sec" id="how">
        <Reveal><div className="tag">[ How it works ]</div><h2>From your clinic's documents to an answer you can <u>check</u>.</h2></Reveal>
        <Reveal className={`how st${step + 1}`} delay={0.1}>
          <div className="tabs" role="tablist">
            {STEPS.map((s, i) => (
              <button key={s.n} className={`tab t${i + 1}`} role="tab" aria-selected={step === i} onClick={() => setStep(i)}>
                <span className="n">{s.n}</span><span><b>{s.title}</b><small>{s.text}</small></span>
              </button>
            ))}
          </div>
          <div className="stage" role="tabpanel">
            <AnimatePresence mode="wait">
              {step === 0 && (
                <motion.div key="s1" className="sp" {...panel}><div className="win">
                  <div className="drop"><Icon name="up" /><div style={{ marginTop: 8 }}>Drop PDFs here</div><small>or pick files from this computer</small></div>
                  <div style={{ marginTop: 14 }}>
                    <div className="frow"><Icon name="file" /><span>diabetes-4-steps.pdf</span><span className="g">20 pages · ready</span></div>
                    <div className="frow"><Icon name="file" /><span>why-dash-works.pdf</span><span className="g">6 pages · ready</span></div>
                    <div className="frow"><Icon name="file" /><span>hypertension-guide.pdf</span><span className="g">reading…</span></div>
                  </div>
                </div></motion.div>
              )}
              {step === 1 && (
                <motion.div key="s2" className="sp" {...panel}><div className="win">
                  <div className="ask"><Icon name="search" /><span>What is the blood pressure goal for people with diabetes?</span><span className="caret" /><span className="go"><Icon name="arrow" /></span></div>
                  <div className="sug"><span>What is the A1C goal?</span><span>How much sodium per day?</span><span className="ar" dir="rtl">ما هي أعراض ارتفاع ضغط الدم؟</span></div>
                  <div className="note">Searches all your documents · answers in the language you ask in</div>
                </div></motion.div>
              )}
              {step === 2 && (
                <motion.div key="s3" className="sp" {...panel}><div className="win">
                  <div style={{ fontSize: 16, lineHeight: 1.6, fontWeight: 600 }}><span className="hl">For most people with diabetes, the blood pressure goal is below 140/90 mm Hg.</span> <span className="num" style={{ display: 'inline-grid', verticalAlign: 'middle' }}>1</span></div>
                  <div className="page"><b>diabetes-4-steps.pdf · Page 7</b><br />Many people avoid the long-term problems of diabetes by taking good care of themselves. <span className="hl">The blood pressure goal for most people with diabetes is below 140/90 mm Hg.</span> Ask your health care team what your goal should be.</div>
                  <div className="note">File name · page number · supporting text — on every answer</div>
                </div></motion.div>
              )}
            </AnimatePresence>
          </div>
        </Reveal>
      </section>

      <section className="wrap sec" id="try">
        <Reveal><div className="tag">[ Try it ]</div><h2>Pick a health question. See what an answer looks like.</h2></Reveal>
        <Reveal className={`try d${demo + 1}`} delay={0.1}>
          <div className="qs">
            <button className="qb q1" onClick={() => setDemo(0)}><span className="n">Q1</span><span>What is the blood pressure goal for people with diabetes?</span></button>
            <button className="qb q2" onClick={() => setDemo(1)}><span className="n">Q2</span><span className="ar" dir="rtl" style={{ flex: 1, textAlign: 'right' }}>كم يُسمح من الصوديوم يومياً في نظام داش؟</span></button>
            <button className="qb q3" onClick={() => setDemo(2)}><span className="n">Q3</span><span>Can I take ibuprofen with my blood pressure tablets?</span></button>
            <div className="note">Sample data. The real app answers from your clinic's own documents.</div>
          </div>
          <div>
            <AnimatePresence mode="wait">
              {demo === 0 && (
                <motion.div key="a1" className="da" {...panel}>
                  <div className="win"><h4>What is the blood pressure goal for people with diabetes?</h4>
                    <div className="sent"><span>For most people with diabetes, the blood pressure goal is below 140/90 mm Hg.</span><span className="num">1</span></div>
                    <div className="sent soft"><span>Your health care team may set a different goal for you.</span><span className="num">1</span></div>
                    <div className="meta"><span className="pill ok">Strong match</span><span>1 source</span><span>English</span></div></div>
                  <div className="win"><div className="tag">[ Source 1 ]</div><div style={{ marginTop: 14 }}><FileSrc name="diabetes-4-steps.pdf" page="Page 7" /></div>
                    <div className="page">…<span className="hl">The blood pressure goal for most people with diabetes is below 140/90 mm Hg.</span> Ask your health care team what your goal should be…</div></div>
                </motion.div>
              )}
              {demo === 1 && (
                <motion.div key="a2" className="da" {...panel}>
                  <div className="win ar" dir="rtl"><h4>كم يُسمح من الصوديوم يومياً في نظام داش؟</h4>
                    <div className="sent"><span>يحدّد نظام داش الصوديوم بـ 2,300 ملغ يومياً.</span><span className="num">1</span></div>
                    <div className="sent soft"><span>الخطة الأقل صوديوماً تحدّده بـ 1,500 ملغ يومياً.</span><span className="num">1</span></div>
                    <div className="meta" dir="ltr"><span className="pill ok">Strong match</span><span>1 source</span><span>Arabic answer</span></div></div>
                  <div className="win"><div className="tag">[ Source 1 ]</div><div style={{ marginTop: 14 }}><FileSrc name="why-dash-works.pdf" page="Page 1" /></div>
                    <div className="page">…<span className="hl">The DASH eating plan limits sodium to 2,300 mg a day.</span> A lower-sodium version limits it to 1,500 mg a day…</div></div>
                </motion.div>
              )}
              {demo === 2 && (
                <motion.div key="a3" className="da" {...panel}>
                  <div className="win"><h4>Can I take ibuprofen with my blood pressure tablets?</h4>
                    <div className="none"><b style={{ color: 'var(--text)' }}>Your documents don't cover this.</b><br />Marjaa did not find a passage that answers this question, so it will not guess. Ask a pharmacist, or upload a guide that covers it.</div>
                    <div className="meta"><span className="pill no">Not covered</span><span>0 sources</span></div></div>
                  <div className="win"><div className="tag">[ Why no answer ]</div>
                    <p style={{ fontSize: 14.5, lineHeight: 1.6, color: 'var(--text-2)', margin: '14px 0 0' }}>The closest passages were about salt and exercise, not medicines. A wrong answer here could hurt someone, so the honest reply is “not in your documents”.</p></div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </Reveal>
      </section>

      <section className="wrap sec" id="features">
        <Reveal><div className="tag">[ Why trust it ]</div><h2>In health, sounding right is <u>not enough</u>.</h2></Reveal>
        <div className="bento">
          <Reveal className="bx x1">
            <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: 18 }}><div className="i"><Icon name="file" /></div><div><h3>Proof down to the page</h3><p>Each sentence in the answer carries a number. Click it to see the file name, the page and the text it came from.</p></div></div>
            <div className="win" style={{ boxShadow: 'none', background: 'var(--raised)' }}><FileSrc name="hypertension-guide.pdf" page="Page 4" /><div className="page" style={{ background: 'var(--card)' }}>…<span className="hl">Adults should aim for at least 150 minutes of moderate activity a week.</span>…</div></div>
          </Reveal>
          <Reveal className="bx x2" delay={0.06}><div className="i"><Icon name="stop" /></div><div><h3>Never guesses</h3><p>If your documents don't hold the answer, Marjaa says so. In health, a confident wrong answer is the dangerous one.</p></div></Reveal>
          <Reveal className="bx x3"><div className="bil"><span className="a">Aa</span><span className="s">+</span><span className="b">ع</span></div><div><h3>Arabic and English</h3><p>Ask in the language you and your patients speak. The screen flips right-to-left for Arabic.</p></div></Reveal>
          <Reveal className="bx x4" delay={0.06}><div className="i"><Icon name="shield" /></div><div><h3>Stays inside the clinic</h3><p>Marjaa runs on a computer in your clinic. Documents and questions are not sent to any outside service.</p></div></Reveal>
          <Reveal className="bx x5" delay={0.12}><div className="chk"><div><span>140/90 mm Hg</span><span className="y">✓ in source</span></div><div><span>2,300 mg</span><span className="y">✓ in source</span></div></div><div><h3>Numbers are checked</h3><p>Doses, targets and limits in an answer are compared with the source text, and flagged if they are not there.</p></div></Reveal>
          <Reveal className="bx x6">
            <div style={{ flex: 1 }}><div className="i"><Icon name="shield" /></div><h3 style={{ marginTop: 18 }}>Urgent symptoms come first</h3><p>When a question sounds like an emergency, Marjaa shows a notice to get urgent care before anything else.</p></div>
            <div className="urgent" style={{ flex: 1.3 }}><b>This may be an emergency.</b><span>Call your local emergency number or go to the nearest emergency department now.</span><small>Example of the notice · shown above the answer</small></div>
          </Reveal>
        </div>
      </section>

      <section className="wrap" id="where"><Reveal className="band">
        <div className="tag">[ Where it helps ]</div>
        <div className="stats three">
          <div className="stat"><h3>At the nurses' station</h3><span>Check a target or a limit against the clinic's own guideline before you say it.</span></div>
          <div className="stat"><h3>In patient education</h3><span>Find the leaflet page that explains it, and show the patient where it is written.</span></div>
          <div className="stat"><h3>For new staff</h3><span>Ask a question instead of searching through folders of PDFs.</span></div>
        </div>
      </Reveal></section>

      <section className="wrap end">
        <Reveal>
          <motion.div className="seal" whileHover={{ rotate: -6, scale: 1.05 }}><Seal size={78} /></motion.div>
          <h2>Start with <Marker delay={0.3}>one guideline.</Marker></h2>
          <p className="lead" style={{ margin: '22px auto 0' }}>Sign in, add a document your clinic already trusts and ask your first question. The proof is on the page.</p>
          <div style={{ marginTop: 30, display: 'flex', gap: 12, justifyContent: 'center', flexWrap: 'wrap' }}>
            <Link className="cta" to={enter.to}>{enter.label} <Icon name="arrow" /></Link>
            {!user && accounts && <Link className="ghost" to="/signin?join">I have an invite code</Link>}
          </div>
        </Reveal>
        <div className="foot"><span>Marjaa · مرجع — health answers with proof</span><span>For clinic staff · runs inside your clinic</span><span>Supports staff. Does not replace clinical judgement or medical advice.</span></div>
      </section>
    </div>
  )
}
