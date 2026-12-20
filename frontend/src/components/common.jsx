import React from 'react'
import { fmtTime, formatLog, nameOf } from '../i18n.js'

export const ICONS = {
  ac: '❄️', dehumidifier: '💧', fan: '🌀', light: '💡', washer: '🧺',
  rice_cooker: '🍚', microwave: '🔥', feeder: '🐾', other: '🔌',
}

export function StatusBadge({ status, t }) {
  return <span className={`badge st-${status}`}>{t(`status_${status}`)}</span>
}

export function PowerMeter({ state, t }) {
  const { usage, capacity, external_load, device_usage } = state
  const pct = Math.min(100, (usage / capacity) * 100)
  const level = usage > capacity ? 'over' : pct >= 85 ? 'high' : pct >= 60 ? 'mid' : 'low'
  return (
    <div className="card power-card">
      <div className="card-title">⚡ {t('power')}</div>
      <div className="power-numbers">
        <span className={`big ${level}`}>{usage}</span>
        <span className="muted"> / {capacity} W</span>
        {usage > capacity && <span className="badge st-fault">{t('overloaded')}</span>}
      </div>
      <div className="meter"><div className={`meter-fill ${level}`} style={{ width: `${pct}%` }} /></div>
      <div className="power-detail muted">
        <span>{t('devices_usage')}: {device_usage}W</span>
        <span>{t('external_load')}: {external_load}W</span>
        <span>{t('headroom')}: {capacity - usage}W</span>
      </div>
    </div>
  )
}

export function LogList({ logs, lang, t, limit = 50, levels }) {
  const rows = logs.filter(l => !levels || levels.includes(l.level)).slice(0, limit)
  if (!rows.length) return <p className="muted">{t('no_alerts')}</p>
  return (
    <ul className="loglist">
      {rows.map(l => (
        <li key={l.id} className={`log lv-${l.level}`}>
          <span className="log-time">{fmtTime(l.t, lang)}</span>
          <span className={`lv lv-tag-${l.level}`}>{t(`level_${l.level}`)}</span>
          <span className="log-msg">{formatLog(l, lang)}</span>
        </li>
      ))}
    </ul>
  )
}

export function QueuePanel({ state, t, lang }) {
  const byId = Object.fromEntries(state.devices.map(d => [d.id, d]))
  return (
    <div className="card">
      <div className="card-title">⏳ {t('queue')}</div>
      {state.queue.length === 0 ? <p className="muted">{t('queue_empty')}</p> : (
        <ol className="queue">
          {state.queue.map(q => (
            <li key={q.device_id}>
              <b>{nameOf(byId[q.device_id], lang)}</b> · {q.rated_power}W · {t('priority')} {q.priority}
              <span className="muted"> · {t('queued_since', { t: fmtTime(q.queued_at, lang) })}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

export function DeviceTags({ d, t }) {
  return (
    <span className="tags">
      {d.pet_protected && <span className="tag pet" title={t('tag_pet')}>🐾 {t('tag_pet')}</span>}
      {d.backup_for && <span className="tag backup">🛟 {t('tag_backup')}</span>}
      {d.manual_override && <span className="tag manual">✋ {t('tag_manual')}</span>}
      {d.deferrable && <span className="tag">⏳ {t('tag_deferrable')}</span>}
      {d.reduced_power != null && <span className="tag">⬇ {t('tag_reducible')}</span>}
      {!d.interruptible && <span className="tag">🔒 {t('tag_noninterruptible')}</span>}
      <span className="tag">P{d.priority}</span>
    </span>
  )
}
