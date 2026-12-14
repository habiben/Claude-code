import { useStudio } from '../store'
import type { View } from '../types'
import { Icon } from './ui'

const STEPS: { id: View; label: string; key: string }[] = [
  { id: 'import', label: 'Import', key: '1' },
  { id: 'map', label: 'Map', key: '2' },
  { id: 'calibrate', label: 'Calibrate', key: '3' },
  { id: 'preview', label: 'Preview', key: '4' },
  { id: 'glyphs', label: 'Glyphs', key: '5' },
  { id: 'review', label: 'Review', key: '6' },
]

export function TopBar({ onExport }: { onExport: () => void }) {
  const s = useStudio()
  const p = s.project
  const flags = Object.keys(s.project?.auto?.flags || {}).length
  const unmapped = (s.mapping?.unmapped.length || 0) + Object.keys(s.mapping?.duplicates || {}).length
  const est = s.project?.auto?.placement?.estimated || 0
  const st = s.status
  return (
    <header className="topbar">
      <div className="left">
        <div className="wordmark" aria-label="TypÅHgrapher">TypÅHgrapher</div>
        {p && (
          <input className="projname" aria-label="Project name" value={p.name}
            onChange={e => s.commit(d => { d.name = e.target.value }, { regen: 'none', coalesce: 'name', label: 'Rename project' })} />
        )}
      </div>
      <nav className="steps" aria-label="Workflow">
        {STEPS.map(st => (
          <button key={st.id} className="step" aria-current={s.view === st.id ? 'page' : undefined}
            disabled={!p && st.id !== 'import'} onClick={() => s.setView(st.id)} title={`${st.label} (Alt+${st.key})`}>
            <span className="n">{st.key}</span>{st.label}
            {st.id === 'map' && unmapped > 0 && <span className="badge warn">{unmapped}</span>}
            {st.id === 'calibrate' && est > 0 && <span className="badge warn">{est}</span>}
            {st.id === 'review' && flags > 0 && <span className="badge soft">{flags}</span>}
          </button>
        ))}
      </nav>
      <div className="right">
        {p && (
          <div className="status" aria-live="polite">
            <span className={'dot ' + (st.state === 'building' ? 'busy' : st.state === 'error' ? 'err' : st.state === 'ok' ? 'ok' : '')} />
            <span>{st.state === 'building' ? 'Building font…' : st.state === 'error' ? 'Build failed' : st.state === 'ok' ? `Font built · ${st.ms} ms` : 'Ready'}</span>
          </div>
        )}
        <button className="icon-btn" onClick={s.undo} disabled={!s.canUndo} aria-label="Undo" title="Undo (⌘Z)"><Icon name="undo" /></button>
        <button className="icon-btn" onClick={s.redo} disabled={!s.canRedo} aria-label="Redo" title="Redo (⇧⌘Z)"><Icon name="redo" /></button>
        <button className="btn ghost" aria-pressed={s.inspector} onClick={() => s.setInspector(!s.inspector)} disabled={!p}
          title="Advanced inspector (⌘I)">
          <Icon name="panel" />Advanced
        </button>
        <button className="btn primary" onClick={onExport} disabled={!p || !s.summary}>Export</button>
      </div>
    </header>
  )
}
