import React from 'react'
import { nameOf } from '../i18n.js'
import { DeviceTags, ICONS, LogList, PowerMeter, QueuePanel, StatusBadge } from '../components/common.jsx'

const MODES = ['away', 'home', 'sleep']
const MODE_ICONS = { away: '🚪', home: '🏠', sleep: '🌙' }

export function ModeSwitch({ state, t, call }) {
  const cfg = state.modes[state.mode]
  return (
    <div className="card">
      <div className="card-title">🧭 {t('mode')}</div>
      <div className="mode-buttons">
        {MODES.map(m => (
          <button key={m} className={state.mode === m ? 'mode active' : 'mode'}
            onClick={() => call('POST', '/mode', { mode: m })}>
            {MODE_ICONS[m]} {t(`mode_${m}`)}
          </button>
        ))}
      </div>
      <div className="muted small">
        ❄️ &gt;{cfg.temp_on}°C / &lt;{cfg.temp_off}°C · 💧 &gt;{cfg.humid_on}% / &lt;{cfg.humid_off}%
      </div>
    </div>
  )
}

export function DeviceRow({ d, t, call, lang }) {
  const running = d.status === 'on' || d.status === 'reduced'
  const active = running || d.status === 'waiting'
  return (
    <li className={`device ${d.status}`}>
      <div className="device-main">
        <span className="icon">{ICONS[d.type] || '🔌'}</span>
        <div className="device-text">
          <div className="device-name">{nameOf(d, lang)} <StatusBadge status={d.status} t={t} /></div>
          <div className="small muted">
            {d.power}W / {d.rated_power}W
            {d.source && <> · {t(`source_${d.source}`)}</>}
            {d.remaining_minutes != null && <> · {t('remaining', { n: d.remaining_minutes })}</>}
          </div>
          <DeviceTags d={d} t={t} />
        </div>
      </div>
      <div className="device-actions">
        <button className="btn small on" disabled={running || d.status === 'fault'}
          onClick={() => call('POST', `/devices/${d.id}/command`, { action: 'on' })}>{t('on')}</button>
        <button className="btn small off" disabled={!active}
          onClick={() => call('POST', `/devices/${d.id}/command`, { action: 'off' })}>{t('off')}</button>
      </div>
    </li>
  )
}

export default function Dashboard({ state, t, lang, call }) {
  const alerts = state.logs.filter(l => l.level === 'warning' || l.level === 'critical')
  // spec 3.11: the newest CRITICAL entry is shown as a red banner, even if warnings came after it.
  // The backend sends it separately, so it is not lost when it is older than the returned log page.
  const latestCritical = state.latest_critical
  return (
    <div className="dashboard">
      <div className="grid3">
        <ModeSwitch state={state} t={t} call={call} />
        <PowerMeter state={state} t={t} />
        <div className="card">
          <div className="card-title">🌤 {t('outdoor')}</div>
          <div className="env-big">🌡 {state.outdoor.temperature}°C　💧 {state.outdoor.humidity}%</div>
        </div>
      </div>

      {latestCritical && (
        <div className="banner critical">🚨 <LogList logs={[latestCritical]} lang={lang} t={t} limit={1} /></div>
      )}

      <div className="rooms">
        {state.rooms.map(r => (
          <div className="card room" key={r.id}>
            <div className="room-head">
              <div className="card-title">{nameOf(r, lang)}</div>
              <div className="env">🌡 {r.temperature.toFixed(1)}°C　💧 {r.humidity.toFixed(1)}%</div>
            </div>
            <ul className="devices">
              {state.devices.filter(d => d.room_id === r.id).map(d => (
                <DeviceRow key={d.id} d={d} t={t} call={call} lang={lang} />
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="grid2">
        <QueuePanel state={state} t={t} lang={lang} />
        <div className="card">
          <div className="card-title">⚠️ {t('alerts')}</div>
          <LogList logs={alerts} lang={lang} t={t} limit={6} />
        </div>
      </div>
      <div className="card">
        <div className="card-title">🧠 {t('recent_decisions')}</div>
        <LogList logs={state.logs} lang={lang} t={t} limit={15} />
      </div>
    </div>
  )
}
