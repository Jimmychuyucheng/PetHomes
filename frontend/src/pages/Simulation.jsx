import React, { useEffect, useState } from 'react'
import { fmtTime, nameOf } from '../i18n.js'
import { numOrBlank } from '../api.js'
import { ICONS, LogList, PowerMeter, QueuePanel, StatusBadge } from '../components/common.jsx'
import { ModeSwitch } from './Dashboard.jsx'

const STEPS = [1, 5, 15, 30, 60]

function NumberField({ label, value, onChange, step = 1, unit }) {
  return (
    <label className="field">
      <span>{label}</span>
      <span className="with-unit">
        <input type="number" step={step} value={value} onChange={e => onChange(e.target.value)} />
        {unit && <em>{unit}</em>}
      </span>
    </label>
  )
}

function EnvironmentForm({ state, t, lang, call }) {
  // Only the fields the user has edited are kept here; every other field shows
  // the current server value, and "Apply" sends only the edited fields, so
  // values that changed meanwhile (events, time, reset) are never overwritten.
  const [edits, setEdits] = useState({})
  const roomKey = (id, k) => `room:${id}:${k}`
  const valueOf = (key, current) => (key in edits ? edits[key] : current)
  const edit = (key, v) => setEdits(prev => ({ ...prev, [key]: v }))
  const clearEdits = () => setEdits({})
  const submit = async () => {
    // untouched fields are not sent; an edited field left blank is sent as '' and rejected (HTTP 400)
    const num = key => (key in edits ? numOrBlank(edits[key]) : undefined)
    const body = { outdoor_temperature: num('outdoor_temperature'), outdoor_humidity: num('outdoor_humidity'), rooms: {} }
    for (const r of state.rooms) {
      const temperature = num(roomKey(r.id, 'temperature'))
      const humidity = num(roomKey(r.id, 'humidity'))
      if (temperature !== undefined || humidity !== undefined) body.rooms[r.id] = { temperature, humidity }
    }
    const res = await call('POST', '/sim/environment', body)
    if (res) clearEdits()   // keep the edits when the server rejected them, so they can be fixed
  }
  return (
    <div className="card">
      <div className="card-title">🌡 {t('sim_env')}</div>
      <table className="table">
        <thead><tr><th></th><th>{t('temperature')} (°C)</th><th>{t('humidity')} (%)</th><th className="muted">now</th></tr></thead>
        <tbody>
          <tr>
            <td>{t('outdoor')}</td>
            <td><input type="number" step="0.5" value={valueOf('outdoor_temperature', state.outdoor.temperature)} onChange={e => edit('outdoor_temperature', e.target.value)} /></td>
            <td><input type="number" step="1" value={valueOf('outdoor_humidity', state.outdoor.humidity)} onChange={e => edit('outdoor_humidity', e.target.value)} /></td>
            <td className="muted small">{state.outdoor.temperature}°C / {state.outdoor.humidity}%</td>
          </tr>
          {state.rooms.map(r => (
            <tr key={r.id}>
              <td>{nameOf(r, lang)}</td>
              <td><input type="number" step="0.5" value={valueOf(roomKey(r.id, 'temperature'), r.temperature)} onChange={e => edit(roomKey(r.id, 'temperature'), e.target.value)} /></td>
              <td><input type="number" step="1" value={valueOf(roomKey(r.id, 'humidity'), r.humidity)} onChange={e => edit(roomKey(r.id, 'humidity'), e.target.value)} /></td>
              <td className="muted small">{r.temperature.toFixed(1)}°C / {r.humidity.toFixed(1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="row">
        <button className="btn primary" onClick={submit}>{t('apply')}</button>
        <button className="btn" onClick={clearEdits}>↺ now</button>
      </div>
    </div>
  )
}

export default function Simulation(props) {
  const { state, t, lang, call, autoRun, setAutoRun, speed, setSpeed } = props
  const [capacity, setCapacity] = useState(state.capacity)
  const [load, setLoad] = useState(state.external_load)
  const [time, setTime] = useState('18:00')
  useEffect(() => setCapacity(state.capacity), [state.capacity])
  useEffect(() => setLoad(state.external_load), [state.external_load])

  return (
    <div className="sim">
      <div className="grid3">
        <div className="card">
          <div className="card-title">🔄 {t('sim_reset')}</div>
          <div className="row">
            <button className="btn primary" onClick={() => { setAutoRun(false); call('POST', '/sim/reset', { factory: false }) }}>{t('sim_reset_runtime')}</button>
            <button className="btn danger" onClick={() => { setAutoRun(false); call('POST', '/sim/reset', { factory: true }) }}>{t('sim_reset_factory')}</button>
          </div>
          <p className="muted small">{t('sim_reset_hint')}</p>
        </div>
        <ModeSwitch state={state} t={t} call={call} />
        <PowerMeter state={state} t={t} />
      </div>

      <div className="grid2">
        <div className="card">
          <div className="card-title">🕒 {t('sim_time')}: {fmtTime(state.sim_time, lang)}</div>
          <div className="row">
            <span>{t('sim_advance')}:</span>
            {STEPS.map(m => (
              <button key={m} className="btn" onClick={() => call('POST', '/sim/advance', { minutes: m })}>+{m} {t('sim_minutes')}</button>
            ))}
          </div>
          <div className="row">
            <label className="check"><input type="checkbox" checked={autoRun} onChange={e => setAutoRun(e.target.checked)} /> {t('sim_auto')}</label>
            <span>{t('sim_speed')}</span>
            <select value={speed} onChange={e => setSpeed(Number(e.target.value))}>
              {[1, 2, 5, 10].map(s => <option key={s} value={s}>{s}</option>)}
            </select>
            <span className="muted small">{t('sim_speed_unit')}</span>
          </div>
          <div className="row">
            <span>{t('sim_set_time')}</span>
            <input type="time" value={time} onChange={e => setTime(e.target.value)} />
            <button className="btn" onClick={() => call('POST', '/sim/time', { time })}>{t('apply')}</button>
          </div>
        </div>

        <div className="card">
          <div className="card-title">⚡ {t('sim_power')}</div>
          <div className="row">
            <NumberField label={t('sim_runtime_capacity')} value={capacity} onChange={setCapacity} step={100} unit="W" />
            <button className="btn primary" onClick={() => call('POST', '/sim/capacity', { watts: numOrBlank(capacity) })}>{t('apply')}</button>
          </div>
          <div className="row">
            <NumberField label={t('external_load')} value={load} onChange={setLoad} step={100} unit="W" />
            <button className="btn primary" onClick={() => call('POST', '/sim/external-load', { watts: numOrBlank(load) })}>{t('apply')}</button>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-title">🎬 {t('sim_events')}</div>
        <div className="events">
          {state.events.map(ev => (
            <button key={ev} className="event-btn" onClick={() => call('POST', `/sim/events/${ev}`)}>
              <b>{t(`event_${ev}`)}</b>
              <span className="small muted">{t(`event_${ev}_desc`)}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid2">
        <EnvironmentForm state={state} t={t} lang={lang} call={call} />
        <div className="card">
          <div className="card-title">🛠 {t('sim_devices')}</div>
          <table className="table">
            <tbody>
              {state.devices.map(d => (
                <tr key={d.id}>
                  <td>{ICONS[d.type]} {nameOf(d, lang)}</td>
                  <td><StatusBadge status={d.status} t={t} /></td>
                  <td className="small">{d.power}W</td>
                  <td className="nowrap">
                    <button className="btn small on" disabled={d.status === 'on' || d.status === 'reduced' || d.status === 'fault'}
                      onClick={() => call('POST', `/devices/${d.id}/command`, { action: 'on' })}>{t('on')}</button>
                    <button className="btn small off" disabled={d.status === 'off' || d.status === 'fault'}
                      onClick={() => call('POST', `/devices/${d.id}/command`, { action: 'off' })}>{t('off')}</button>
                    {d.status === 'fault'
                      ? <button className="btn small" onClick={() => call('POST', `/sim/devices/${d.id}/fault`, { fault: false })}>{t('repair')}</button>
                      : <button className="btn small danger" onClick={() => call('POST', `/sim/devices/${d.id}/fault`, { fault: true })}>{t('make_fault')}</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid2">
        <QueuePanel state={state} t={t} lang={lang} />
        <div className="card">
          <div className="card-title">📜 {t('sim_log')}</div>
          <LogList logs={state.logs} lang={lang} t={t} limit={25} />
        </div>
      </div>
    </div>
  )
}
