import React, { useEffect, useState } from 'react'
import { fmtTime, nameOf } from '../i18n.js'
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
  const [form, setForm] = useState(null)
  // Initialise (and re-initialise after a reset) from the server state.
  const resetForm = () => setForm({
    outdoor_temperature: state.outdoor.temperature,
    outdoor_humidity: state.outdoor.humidity,
    rooms: Object.fromEntries(state.rooms.map(r => [r.id, { temperature: r.temperature, humidity: r.humidity }])),
  })
  useEffect(resetForm, [state.rooms.length]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!form) return null
  const setRoom = (id, k, v) => setForm(f => ({ ...f, rooms: { ...f.rooms, [id]: { ...f.rooms[id], [k]: v } } }))
  const submit = async () => {
    const body = {
      outdoor_temperature: Number(form.outdoor_temperature),
      outdoor_humidity: Number(form.outdoor_humidity),
      rooms: Object.fromEntries(Object.entries(form.rooms).map(([id, v]) => [id, { temperature: Number(v.temperature), humidity: Number(v.humidity) }])),
    }
    await call('POST', '/sim/environment', body)
  }
  return (
    <div className="card">
      <div className="card-title">🌡 {t('sim_env')}</div>
      <table className="table">
        <thead><tr><th></th><th>{t('temperature')} (°C)</th><th>{t('humidity')} (%)</th><th className="muted">now</th></tr></thead>
        <tbody>
          <tr>
            <td>{t('outdoor')}</td>
            <td><input type="number" step="0.5" value={form.outdoor_temperature} onChange={e => setForm({ ...form, outdoor_temperature: e.target.value })} /></td>
            <td><input type="number" step="1" value={form.outdoor_humidity} onChange={e => setForm({ ...form, outdoor_humidity: e.target.value })} /></td>
            <td className="muted small">{state.outdoor.temperature}°C / {state.outdoor.humidity}%</td>
          </tr>
          {state.rooms.map(r => form.rooms[r.id] && (
            <tr key={r.id}>
              <td>{nameOf(r, lang)}</td>
              <td><input type="number" step="0.5" value={form.rooms[r.id].temperature} onChange={e => setRoom(r.id, 'temperature', e.target.value)} /></td>
              <td><input type="number" step="1" value={form.rooms[r.id].humidity} onChange={e => setRoom(r.id, 'humidity', e.target.value)} /></td>
              <td className="muted small">{r.temperature.toFixed(1)}°C / {r.humidity.toFixed(1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="row">
        <button className="btn primary" onClick={submit}>{t('apply')}</button>
        <button className="btn" onClick={resetForm}>↺ now</button>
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
            <button className="btn primary" onClick={() => call('POST', '/sim/capacity', { watts: Number(capacity) })}>{t('apply')}</button>
          </div>
          <div className="row">
            <NumberField label={t('external_load')} value={load} onChange={setLoad} step={100} unit="W" />
            <button className="btn primary" onClick={() => call('POST', '/sim/external-load', { watts: Number(load) })}>{t('apply')}</button>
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
