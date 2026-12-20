import React, { useState } from 'react'
import { LogList } from '../components/common.jsx'

const LEVELS = ['info', 'decision', 'warning', 'critical']

export default function Logs({ state, t, lang }) {
  const [level, setLevel] = useState('all')
  return (
    <div className="card">
      <div className="card-title">📜 {t('nav_logs')}</div>
      <div className="filter">
        {['all', ...LEVELS].map(l => (
          <button key={l} className={level === l ? 'chip active' : 'chip'} onClick={() => setLevel(l)}>
            {l === 'all' ? t('all_levels') : t(`level_${l}`)}
          </button>
        ))}
      </div>
      <LogList logs={state.logs} lang={lang} t={t} limit={500} levels={level === 'all' ? null : [level]} />
    </div>
  )
}
