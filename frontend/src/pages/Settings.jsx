import React, { useEffect, useState } from 'react'
import { nameOf } from '../i18n.js'
import { ICONS } from '../components/common.jsx'
import { numOrBlank } from '../api.js'

const TYPES = ['ac', 'dehumidifier', 'fan', 'light', 'washer', 'rice_cooker', 'microwave', 'feeder', 'other']
const MODES = ['away', 'home', 'sleep']

function CapacitySettings({ state, t, call }) {
  const [w, setW] = useState(state.config_capacity)
  useEffect(() => setW(state.config_capacity), [state.config_capacity])
  return (
    <div className="card">
      <div className="card-title">⚡ {t('set_capacity')}</div>
      <div className="row">
        <input type="number" step="100" value={w} onChange={e => setW(e.target.value)} /> W
        <button className="btn primary" onClick={() => call('PUT', '/settings/capacity', { watts: numOrBlank(w) })}>{t('save')}</button>
      </div>
    </div>
  )
}

function RoomRow({ room, t, call, onDone }) {
  const [f, setF] = useState(room)
  const save = async () => {
    const body = { name: f.name, name_en: f.name_en, init_temperature: numOrBlank(f.init_temperature), init_humidity: numOrBlank(f.init_humidity) }
    const r = room.id ? await call('PUT', `/rooms/${room.id}`, body) : await call('POST', '/rooms', body)
    if (r && onDone) onDone()
  }
  return (
    <tr>
      <td><input value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></td>
      <td><input value={f.name_en} onChange={e => setF({ ...f, name_en: e.target.value })} /></td>
      <td><input type="number" step="0.5" value={f.init_temperature} onChange={e => setF({ ...f, init_temperature: e.target.value })} /></td>
      <td><input type="number" value={f.init_humidity} onChange={e => setF({ ...f, init_humidity: e.target.value })} /></td>
      <td className="nowrap">
        <button className="btn small primary" onClick={save}>{room.id ? t('save') : t('add')}</button>
        {room.id && <button className="btn small danger" onClick={() => {
          if (confirm(t('confirm_delete', { name: room.name }))) call('DELETE', `/rooms/${room.id}`)
        }}>{t('delete')}</button>}
      </td>
    </tr>
  )
}

function RoomsSettings({ state, t, call }) {
  const [adding, setAdding] = useState(0)
  return (
    <div className="card">
      <div className="card-title">🏠 {t('set_rooms')}</div>
      <table className="table">
        <thead><tr><th>{t('name')}</th><th>{t('name_en')}</th><th>{t('init_temperature')} (°C)</th><th>{t('init_humidity')} (%)</th><th>{t('actions')}</th></tr></thead>
        <tbody>
          {state.rooms.map(r => <RoomRow key={[r.id, r.name, r.name_en, r.init_temperature, r.init_humidity].join('|')} room={r} t={t} call={call} />)}
          <RoomRow key={`new-${adding}`} room={{ id: null, name: '', name_en: '', init_temperature: 28, init_humidity: 60 }}
            t={t} call={call} onDone={() => setAdding(a => a + 1)} />
        </tbody>
      </table>
    </div>
  )
}

const EMPTY_DEVICE = {
  name: '', name_en: '', room_id: '', type: 'other', rated_power: 100, reduced_power: '',
  interruptible: true, deferrable: false, priority: 3, pet_protected: false, cycle_minutes: '', backup_device_id: '',
}

function DeviceForm({ device, state, t, lang, call, onClose }) {
  const [f, setF] = useState({ ...EMPTY_DEVICE, room_id: state.rooms[0]?.id || '', ...device,
    reduced_power: device?.reduced_power ?? '', cycle_minutes: device?.cycle_minutes ?? '', backup_device_id: device?.backup_device_id ?? '' })
  const set = (k, v) => setF(prev => ({ ...prev, [k]: v }))
  const save = async () => {
    const body = {
      name: f.name, name_en: f.name_en, room_id: f.room_id, type: f.type,
      rated_power: numOrBlank(f.rated_power),
      reduced_power: f.reduced_power === '' ? null : Number(f.reduced_power),
      interruptible: f.interruptible, deferrable: f.deferrable, priority: Number(f.priority),
      pet_protected: f.pet_protected,
      cycle_minutes: f.cycle_minutes === '' ? null : Number(f.cycle_minutes),
      backup_device_id: f.backup_device_id || null,
    }
    const r = device?.id ? await call('PUT', `/devices/${device.id}`, body) : await call('POST', '/devices', body)
    if (r) onClose()
  }
  return (
    <div className="device-form">
      <div className="form-grid">
        <label className="field"><span>{t('name')}</span><input value={f.name} onChange={e => set('name', e.target.value)} /></label>
        <label className="field"><span>{t('name_en')}</span><input value={f.name_en} onChange={e => set('name_en', e.target.value)} /></label>
        <label className="field"><span>{t('room')}</span>
          <select value={f.room_id} onChange={e => set('room_id', e.target.value)}>
            {state.rooms.map(r => <option key={r.id} value={r.id}>{nameOf(r, lang)}</option>)}
          </select></label>
        <label className="field"><span>{t('type')}</span>
          <select value={f.type} onChange={e => set('type', e.target.value)}>
            {TYPES.map(x => <option key={x} value={x}>{ICONS[x]} {t(`type_${x}`)}</option>)}
          </select></label>
        <label className="field"><span>{t('rated_power')}</span><input type="number" value={f.rated_power} onChange={e => set('rated_power', e.target.value)} /></label>
        <label className="field"><span>{t('reduced_power')}</span><input type="number" value={f.reduced_power} onChange={e => set('reduced_power', e.target.value)} /></label>
        <label className="field"><span>{t('priority')} (1–5)</span>
          <select value={f.priority} onChange={e => set('priority', e.target.value)}>
            {[1, 2, 3, 4, 5].map(p => <option key={p} value={p}>{p}</option>)}
          </select></label>
        <label className="field"><span>{t('cycle_minutes')}</span><input type="number" value={f.cycle_minutes} onChange={e => set('cycle_minutes', e.target.value)} /></label>
        <label className="field"><span>{t('backup_device')}</span>
          <select value={f.backup_device_id} onChange={e => set('backup_device_id', e.target.value)}>
            <option value="">{t('none')}</option>
            {state.devices.filter(d => d.id !== device?.id).map(d => <option key={d.id} value={d.id}>{nameOf(d, lang)}</option>)}
          </select></label>
        <div className="checks">
          <label className="check"><input type="checkbox" checked={f.interruptible} onChange={e => set('interruptible', e.target.checked)} /> {t('interruptible')}</label>
          <label className="check"><input type="checkbox" checked={f.deferrable} onChange={e => set('deferrable', e.target.checked)} /> {t('deferrable')}</label>
          <label className="check"><input type="checkbox" checked={f.pet_protected} onChange={e => set('pet_protected', e.target.checked)} /> 🐾 {t('pet_protected')}</label>
        </div>
      </div>
      {device?.id && <p className="muted small">{t('edit_device_note')}</p>}
      <div className="row">
        <button className="btn primary" onClick={save}>{device?.id ? t('save') : t('add')}</button>
        <button className="btn" onClick={onClose}>{t('cancel')}</button>
      </div>
    </div>
  )
}

function DevicesSettings({ state, t, lang, call }) {
  const [editing, setEditing] = useState(null) // device id, 'new' or null
  const roomName = id => nameOf(state.rooms.find(r => r.id === id), lang)
  const yn = b => (b ? '✔' : '—')
  return (
    <div className="card">
      <div className="card-title">🔌 {t('set_devices')}</div>
      <div className="table-wrap">
        <table className="table">
          <thead><tr>
            <th>{t('name')}</th><th>{t('room')}</th><th>{t('type')}</th><th>{t('rated_power')}</th><th>⬇ W</th>
            <th>{t('priority')}</th><th>{t('interruptible')}</th><th>{t('deferrable')}</th><th>🐾</th><th>⏱</th><th>🛟</th><th>{t('actions')}</th>
          </tr></thead>
          <tbody>
            {state.devices.map(d => (
              <React.Fragment key={d.id}>
                <tr>
                  <td>{ICONS[d.type]} {nameOf(d, lang)}</td>
                  <td>{roomName(d.room_id)}</td>
                  <td>{t(`type_${d.type}`)}</td>
                  <td>{d.rated_power}</td>
                  <td>{d.reduced_power ?? '—'}</td>
                  <td>{d.priority}</td>
                  <td>{yn(d.interruptible)}</td>
                  <td>{yn(d.deferrable)}</td>
                  <td>{yn(d.pet_protected)}</td>
                  <td>{d.cycle_minutes ?? '—'}</td>
                  <td>{d.backup_device_id ? nameOf(state.devices.find(x => x.id === d.backup_device_id), lang) : '—'}</td>
                  <td className="nowrap">
                    <button className="btn small" onClick={() => setEditing(editing === d.id ? null : d.id)}>{t('edit')}</button>
                    <button className="btn small danger" onClick={() => {
                      if (confirm(t('confirm_delete', { name: nameOf(d, lang) }))) call('DELETE', `/devices/${d.id}`)
                    }}>{t('delete')}</button>
                  </td>
                </tr>
                {editing === d.id && (
                  <tr><td colSpan={12}><DeviceForm device={d} state={state} t={t} lang={lang} call={call} onClose={() => setEditing(null)} /></td></tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {editing === 'new'
        ? <DeviceForm device={null} state={state} t={t} lang={lang} call={call} onClose={() => setEditing(null)} />
        : <button className="btn primary" onClick={() => setEditing('new')}>＋ {t('add_device')}</button>}
    </div>
  )
}

function ModesSettings({ state, t, lang, call }) {
  const [mode, setMode] = useState(state.mode)
  const [f, setF] = useState(null)
  // Reload the form when the mode tab changes or when the saved values change on the server
  // (device deleted, factory reset ...); the 1 s polling alone does not reset unsaved edits.
  const serverCfg = JSON.stringify(state.modes[mode])
  useEffect(() => { setF(JSON.parse(serverCfg)) }, [mode, serverCfg])
  if (!f) return null
  const setPreset = (id, v) => setF(prev => {
    const presets = { ...prev.presets }
    if (v === '') delete presets[id]; else presets[id] = v
    return { ...prev, presets }
  })
  const save = () => {
    // only send presets of devices that still exist
    const ids = new Set(state.devices.map(d => d.id))
    const presets = Object.fromEntries(Object.entries(f.presets).filter(([id]) => ids.has(id)))
    return call('PUT', `/modes/${mode}`, {
      temp_on: numOrBlank(f.temp_on), temp_off: numOrBlank(f.temp_off),
      humid_on: numOrBlank(f.humid_on), humid_off: numOrBlank(f.humid_off), presets,
    })
  }
  return (
    <div className="card">
      <div className="card-title">🧭 {t('set_modes')}</div>
      <div className="filter">
        {MODES.map(m => <button key={m} className={mode === m ? 'chip active' : 'chip'} onClick={() => setMode(m)}>{t(`mode_${m}`)}</button>)}
      </div>
      <div className="form-grid">
        {['temp_on', 'temp_off', 'humid_on', 'humid_off'].map(k => (
          <label key={k} className="field"><span>{t(k)}</span>
            <input type="number" step="0.5" value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} /></label>
        ))}
      </div>
      <div className="card-subtitle">{t('presets')}</div>
      <table className="table">
        <tbody>
          {state.devices.map(d => (
            <tr key={d.id}>
              <td>{ICONS[d.type]} {nameOf(d, lang)}</td>
              <td>
                <select value={f.presets[d.id] || ''} onChange={e => setPreset(d.id, e.target.value)}>
                  <option value="">{t('preset_keep')}</option>
                  <option value="on">{t('preset_on')}</option>
                  <option value="off">{t('preset_off')}</option>
                  {(d.type === 'ac' || d.type === 'dehumidifier') && <option value="auto">{t('preset_auto')}</option>}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <button className="btn primary" onClick={save}>{t('save')}</button>
    </div>
  )
}

function SchedulesSettings({ state, t, lang, call }) {
  const [f, setF] = useState({ device_id: state.devices[0]?.id || '', time: '08:00', action: 'on' })
  const dev = id => state.devices.find(d => d.id === id)
  // fall back to the first device when the selected one was deleted
  const deviceId = dev(f.device_id) ? f.device_id : (state.devices[0]?.id || '')
  return (
    <div className="card">
      <div className="card-title">📅 {t('set_schedules')}</div>
      <table className="table">
        <thead><tr><th>{t('time')}</th><th>{t('device')}</th><th>{t('action')}</th><th>{t('actions')}</th></tr></thead>
        <tbody>
          {state.schedules.map(s => (
            <tr key={s.id}>
              <td>{s.time}</td>
              <td>{nameOf(dev(s.device_id), lang)}</td>
              <td>{s.action === 'on' ? t('turn_on') : t('turn_off')}</td>
              <td><button className="btn small danger" onClick={() => call('DELETE', `/schedules/${s.id}`)}>{t('delete')}</button></td>
            </tr>
          ))}
          <tr>
            <td><input type="time" value={f.time} onChange={e => setF({ ...f, time: e.target.value })} /></td>
            <td><select value={deviceId} onChange={e => setF({ ...f, device_id: e.target.value })}>
              {state.devices.map(d => <option key={d.id} value={d.id}>{nameOf(d, lang)}</option>)}
            </select></td>
            <td><select value={f.action} onChange={e => setF({ ...f, action: e.target.value })}>
              <option value="on">{t('turn_on')}</option><option value="off">{t('turn_off')}</option>
            </select></td>
            <td><button className="btn small primary" onClick={() => call('POST', '/schedules', { ...f, device_id: deviceId })}>{t('add')}</button></td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

export default function Settings(props) {
  return (
    <div className="settings">
      <div className="grid2">
        <CapacitySettings {...props} />
        <SchedulesSettings {...props} />
      </div>
      <RoomsSettings {...props} />
      <DevicesSettings {...props} />
      <ModesSettings {...props} />
    </div>
  )
}
