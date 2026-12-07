import { MotionConfig } from 'motion/react'
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppProvider, useApp } from './lib/store'
import Landing from './pages/Landing'
import Auth from './pages/Auth'
import Shell from './pages/Shell'
import Ask from './pages/Ask'
import History from './pages/History'
import Library from './pages/Library'
import Dashboard from './pages/Dashboard'
import Users from './pages/Users'
import Settings from './pages/Settings'

function Private({ children, admin }: { children: React.ReactNode; admin?: boolean }) {
  const { user, ready, accounts } = useApp()
  if (!ready) return <div style={{ display: 'grid', placeItems: 'center', minHeight: '100vh' }}><span className="spin" aria-label="Loading" /></div>
  if (accounts && !user) return <Navigate to="/signin" replace />
  if (admin && accounts && user?.role !== 'admin') return <Navigate to="/app/ask" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user" transition={{ duration: 0.2, ease: [0.2, 0, 0, 1] }}>
      <AppProvider>
        <HashRouter>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/signin" element={<Auth />} />
            <Route path="/app" element={<Private><Shell /></Private>}>
              <Route index element={<Navigate to="ask" replace />} />
              <Route path="ask" element={<Ask />} />
              <Route path="history" element={<History />} />
              <Route path="library" element={<Library />} />
              <Route path="dashboard" element={<Private admin><Dashboard /></Private>} />
              <Route path="users" element={<Private admin><Users /></Private>} />
              <Route path="settings" element={<Settings />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </HashRouter>
      </AppProvider>
    </MotionConfig>
  )
}
