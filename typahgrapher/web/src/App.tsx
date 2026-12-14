import { useEffect, useState } from 'react'
import { CalibrateView } from './components/CalibrateView'
import { ExportDialog, saveProject } from './components/ExportDialog'
import { GlyphsView } from './components/GlyphsView'
import { ImportView } from './components/ImportView'
import { Inspector } from './components/Inspector'
import { MapView } from './components/MapView'
import { PairPanel } from './components/PairPanel'
import { PreviewView } from './components/PreviewView'
import { ReviewView } from './components/ReviewView'
import { TopBar } from './components/TopBar'
import { useStudio } from './store'
import type { View } from './types'
import { ago } from './util'

const VIEWS: View[] = ['import', 'map', 'calibrate', 'preview', 'glyphs', 'review']

export default function App() {
  const s = useStudio()
  const [exporting, setExporting] = useState(false)
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick(x => x + 1), 15000); return () => clearInterval(t) }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey
      const t = e.target as HTMLElement
      const typing = t?.tagName === 'INPUT' || t?.tagName === 'TEXTAREA' || t?.isContentEditable
      if (mod && e.key.toLowerCase() === 'z' && !typing) { e.preventDefault(); if (e.shiftKey) s.redo(); else s.undo() }
      else if (mod && e.key.toLowerCase() === 'y' && !typing) { e.preventDefault(); s.redo() }
      else if (mod && e.key.toLowerCase() === 's' && s.project) { e.preventDefault(); saveProject(s.project) }
      else if (mod && e.key.toLowerCase() === 'i' && s.project) { e.preventDefault(); s.setInspector(!s.inspector) }
      else if (mod && e.key.toLowerCase() === 'e' && s.summary) { e.preventDefault(); setExporting(true) }
      else if (e.altKey && /^Digit[1-6]$/.test(e.code) && s.project) { e.preventDefault(); s.setView(VIEWS[+e.code.slice(5) - 1]) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [s])

  const p = s.project
  const sum = s.summary
  return (
    <div className={'app' + (s.inspector && p ? ' inspector-open' : '')}>
      <a href="#canvas" className="sr">Skip to workspace</a>
      <TopBar onExport={() => setExporting(true)} />
      <div className="main">
        <main className="canvas" id="canvas" tabIndex={-1}>
          {(!p || s.view === 'import') && <ImportView />}
          {p && s.view === 'map' && <MapView />}
          {p && s.view === 'calibrate' && <CalibrateView />}
          {p && s.view === 'preview' && <PreviewView />}
          {p && s.view === 'glyphs' && <GlyphsView />}
          {p && s.view === 'review' && <ReviewView />}
        </main>
        {p && s.inspector && <Inspector />}
      </div>
      <footer className="footer">
        {p ? (
          <>
            <span>{p.glyphs.filter(g => g.include).length} drawings · {Object.keys(sum?.glyphs || {}).length} in font</span>
            {sum && <span>{sum.metrics.unitsPerEm} UPM · cap {sum.metrics.capHeight} · x {sum.metrics.xHeight}</span>}
            {sum && <button onClick={() => s.setView('review')}>{Object.keys(sum.pairs).length} kerning pairs · {Object.keys(p.auto?.flags || {}).length} to review</button>}
            {s.status.state === 'error' && <span style={{ color: 'var(--err)' }}>{s.status.message}</span>}
            <span className="sp" />
            {s.lastLabel && <span>Last: {s.lastLabel}</span>}
            <span>{ago(s.saved)} · local</span>
            <button onClick={() => saveProject(p)} title="Save a portable project file (⌘S)">Save project</button>
            <button onClick={() => { if (confirm('Close this project? It stays in autosave until you start another.')) s.close() }}>Close</button>
          </>
        ) : <span>Local-first: files are processed on this computer. Nothing is uploaded.</span>}
      </footer>
      {p && s.selPair && <PairPanel />}
      {exporting && p && <ExportDialog onClose={() => setExporting(false)} />}
      <div className="toasts" aria-live="polite">{s.toasts.map(t => <div key={t.id} className="toast">{t.msg}</div>)}</div>
    </div>
  )
}
