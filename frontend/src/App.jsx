import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api.js'
import { fmtTime, makeT } from './i18n.js'
import Dashboard from './pages/Dashboard.jsx'
import Settings from './pages/Settings.jsx'
import Simulation from './pages/Simulation.jsx'
import Logs from './pages/Logs.jsx'

const TABS = ['dashboard', 'sim', 'settings', 'logs']
const POLL_MS = 1000
// the decision log page shows the whole in-memory history; other pages only need the newest entries
const LOG_LIMIT = { logs: 2000 }

export default function App() {
  const [lang, setLang] = useState(() => localStorage.getItem('lang') || 'zh')
  const [tab, setTab] = useState(() => (TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'dashboard'))
  const [state, setState] = useState(null)
  const [toast, setToast] = useState(null)
  const [autoRun, setAutoRun] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [offline, setOffline] = useState(false)
  const busy = useRef(false)
  const autoBusy = useRef(false)
  const tabRef = useRef(tab)
  tabRef.current = tab
  const t = useMemo(() => makeT(lang), [lang])

  useEffect(() => { localStorage.setItem('lang', lang); document.documentElement.lang = lang === 'en' ? 'en' : 'zh-Hant' }, [lang])
  useEffect(() => { location.hash = tab }, [tab])
  useEffect(() => {
    const onHash = () => { const h = location.hash.slice(1); if (TABS.includes(h)) setTab(h) }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const refresh = useCallback(async () => {
    try {
      setState(await api('GET', `/state?logs=${LOG_LIMIT[tabRef.current] || 200}`))
      setOffline(false)
    } catch { setOffline(true) }
  }, [])

  useEffect(() => { refresh() }, [tab, refresh])

  useEffect(() => {
    refresh()
    const id = setInterval(() => { if (!busy.current) refresh() }, POLL_MS)
    return () => clearInterval(id)
  }, [refresh])

  const notify = useCallback((text, kind = 'info') => {
    setToast({ text, kind, id: Date.now() })
  }, [])
  useEffect(() => {
    if (!toast) return
    const id = setTimeout(() => setToast(null), 4000)
    return () => clearTimeout(id)
  }, [toast])

  // Run a mutating API call and adopt the returned state.
  const call = useCallback(async (method, path, body, { quiet = false } = {}) => {
    busy.current = true
    try {
      const data = await api(method, path, body)
      if (data?.state) setState(data.state)
      if (!quiet && data?.result && typeof data.result === 'string' && t(`result_${data.result}`) !== `result_${data.result}`) {
        const kind = data.result.startsWith('rejected') ? 'error' : (data.result === 'queued' ? 'warn' : 'info')
        notify(t(`result_${data.result}`), kind)
      }
      return data
    } catch (e) {
      notify(e.message, 'error')
      return null
    } finally {
      busy.current = false
    }
  }, [notify, t])

  // Auto run: advance the simulated clock `speed` minutes every second.
  // A tick is skipped while the previous request is still running, and auto run
  // stops on an error instead of repeating the same error toast every second.
  useEffect(() => {
    if (!autoRun) return
    const id = setInterval(async () => {
      if (autoBusy.current) return
      autoBusy.current = true
      try {
        const res = await call('POST', '/sim/advance', { minutes: speed }, { quiet: true })
        if (!res) setAutoRun(false)
      } finally {
        autoBusy.current = false
      }
    }, 1000)
    return () => clearInterval(id)
  }, [autoRun, speed, call])

  const ctx = { state, t, lang, call, notify, autoRun, setAutoRun, speed, setSpeed }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">🐾 {t('appTitle')}</div>
        <nav>
          {TABS.map(k => (
            <button key={k} className={tab === k ? 'tab active' : 'tab'} onClick={() => setTab(k)}>{t(`nav_${k}`)}</button>
          ))}
        </nav>
        <div className="topright">
          {state && <span className="clock">🕒 {fmtTime(state.sim_time, lang)}{autoRun ? ' ▶' : ''}</span>}
          <div className="lang-switch" role="group" aria-label="language">
            <button className={lang === 'zh' ? 'active' : ''} onClick={() => setLang('zh')}>中文</button>
            <button className={lang === 'en' ? 'active' : ''} onClick={() => setLang('en')}>EN</button>
          </div>
        </div>
      </header>
      {offline && <div className="banner error">⚠ Backend not reachable (http://127.0.0.1:8000). Is the server running?</div>}
      {toast && <div key={toast.id} className={`toast ${toast.kind}`} onClick={() => setToast(null)}>{toast.text}</div>}
      <main>
        {!state ? <p className="muted">Loading…</p> : (
          <>
            {tab === 'dashboard' && <Dashboard {...ctx} />}
            {tab === 'sim' && <Simulation {...ctx} />}
            {tab === 'settings' && <Settings {...ctx} />}
            {tab === 'logs' && <Logs {...ctx} />}
          </>
        )}
      </main>
    </div>
  )
}
