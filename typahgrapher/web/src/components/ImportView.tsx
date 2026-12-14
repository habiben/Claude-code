import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { isProject, newProject } from '../project'
import { useStudio } from '../store'
import type { Notice, Project } from '../types'
import { Icon } from './ui'

export function ImportView() {
  const s = useStudio()
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState<string | null>(null)
  const [notices, setNotices] = useState<Notice[]>([])
  const [recover, setRecover] = useState<{ project: Project; saved?: number } | null>(null)
  const files = useRef<HTMLInputElement>(null)
  const proj = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (s.project) return
    api.getAutosave().then(r => { if (r.project && isProject(r.project) && r.project.glyphs.length) setRecover({ project: r.project, saved: r.saved }) }).catch(() => {})
  }, [s.project])

  const startFrom = (glyphs: Project['glyphs'], mode: string, ns: Notice[], name = 'Untitled') => {
    if (s.project) {
      // add to the current project
      s.commit(d => { d.glyphs.push(...glyphs); d.import.notices = ns }, { regen: 'all', label: `Import ${glyphs.length} glyphs` })
    } else {
      const p = newProject(name, glyphs, mode)
      p.import.notices = ns
      s.load(p, { regen: 'all' })
    }
    s.setView('map')
  }

  const doImport = async (list: File[]) => {
    if (!list.length) return
    const projFile = list.find(f => /\.(ahtype|json)$/i.test(f.name))
    if (projFile) return openProject(projFile)
    setBusy(`Reading ${list.length} file${list.length > 1 ? 's' : ''}…`)
    setNotices([])
    try {
      const r = await api.importFiles(list)
      setNotices(r.notices)
      startFrom(r.glyphs, r.mode, r.notices)
      s.toast(`Imported ${r.glyphs.length} glyphs`)
    } catch (e) {
      setNotices([{ level: 'error', message: (e as Error).message }])
    } finally { setBusy(null) }
  }

  const openProject = async (f: File) => {
    try {
      const p = JSON.parse(await f.text())
      if (!isProject(p)) throw new Error('This file is not a TypÅHgrapher project.')
      s.load(p)
      s.setView('preview')
      s.toast(`Opened ${p.name}`)
    } catch (e) { setNotices([{ level: 'error', message: (e as Error).message }]) }
  }

  const demo = async () => {
    setBusy('Generating demo SVGs and importing them…')
    try {
      const r = await api.demo()
      const p = newProject('ÅH Demo Grotesk', r.glyphs, r.mode)
      p.meta.designer = 'TypÅHgrapher demo'
      s.load(p, { regen: 'all' })
      s.setView('preview')
    } catch (e) { setNotices([{ level: 'error', message: (e as Error).message }]) } finally { setBusy(null) }
  }

  return (
    <div className="center">
      <div className="hero">
        {recover && !s.project && (
          <div className="recover" role="status">
            <Icon name="reset" />
            <span><b>Recover “{recover.project.name}”?</b> <span className="muted">Autosaved {recover.saved ? new Date(recover.saved * 1000).toLocaleString('sv-SE') : ''} · {recover.project.glyphs.length} glyphs</span></span>
            <span className="sp" />
            <button className="btn" onClick={() => { api.clearAutosave(); setRecover(null) }}>Discard</button>
            <button className="btn primary" onClick={() => { s.load(recover.project); s.setView('preview') }}>Restore</button>
          </div>
        )}
        <div className="eyebrow">NoA Åkestam Holst · internal type tool</div>
        <h1>Letterforms in.<br />Fonts out.</h1>
        <p className="lede">Bring outlined letters from Illustrator, Figma or any vector tool. TypÅHgrapher maps them, spaces and kerns them from their actual shapes, and exports installable OTF, TTF and WOFF2 fonts. Everything runs on this computer.</p>
        <div className="flow" aria-label="Workflow"><b>Import</b>→<span>Map characters</span>→<span>Space &amp; kern automatically</span>→<span>Preview &amp; refine</span>→<b>Export</b></div>

        <div className={'drop' + (over ? ' over' : '')}
          onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
          onDrop={e => { e.preventDefault(); setOver(false); doImport(Array.from(e.dataTransfer.files)) }}>
          <div>
            <h2>{s.project ? 'Add more glyphs' : 'Drop SVG files or a ZIP'}</h2>
            <p>One SVG per character (A.svg, a.svg, uni00C5.svg…), a ZIP of them, or one SVG with a named group per character.</p>
            {busy && <p className="row" style={{ marginTop: 12, color: 'var(--ink)' }}><span className="spinner" />{busy}</p>}
          </div>
          <div className="row">
            <input ref={files} type="file" multiple accept=".svg,.zip,image/svg+xml,application/zip" hidden
              onChange={e => { doImport(Array.from(e.target.files || [])); e.target.value = '' }} />
            <input ref={proj} type="file" accept=".ahtype,.json" hidden onChange={e => { const f = e.target.files?.[0]; if (f) openProject(f); e.target.value = '' }} />
            {!s.project && <button className="btn" onClick={() => proj.current?.click()}><Icon name="folder" />Open project</button>}
            {!s.project && <button className="btn" onClick={demo} disabled={!!busy}>Load demo alphabet</button>}
            <button className="btn primary" onClick={() => files.current?.click()} disabled={!!busy}><Icon name="upload" />Choose files</button>
          </div>
        </div>
        {notices.length > 0 && (
          <div className="notice-list" role="alert">
            {notices.map((n, i) => <div key={i} className="warnline"><span className={'dot ' + (n.level === 'error' ? 'err' : n.level === 'warning' ? 'warn' : '')} />{n.message}</div>)}
          </div>
        )}

        <div className="guides">
          <details>
            <summary>Illustrator</summary>
            <ol>
              <li>One artboard per character, all the <b>same height</b>, letters sitting on the same baseline.</li>
              <li>Type → Create Outlines; Object → Expand for strokes and effects.</li>
              <li>Name artboards A, a, uni00C5 … then File → Export → Export for Screens → SVG.</li>
              <li>SVG options: Styling “Presentation Attributes”, Object IDs “Layer Names”, Decimal 2.</li>
            </ol>
          </details>
          <details>
            <summary>Figma</summary>
            <ol>
              <li>Put each character in a frame of the <b>same height</b> with a shared baseline — don’t export cropped selections.</li>
              <li>Outline stroke and Flatten text (⌥⌘O, ⌘E).</li>
              <li>Name frames A, a, Aring or uni00C5.</li>
              <li>Export each frame as SVG (or select all frames → Export → SVG).</li>
            </ol>
          </details>
          <details>
            <summary>Affinity · Inkscape</summary>
            <ol>
              <li>Convert text and strokes to curves.</li>
              <li>Use equal-height artboards / pages and a shared baseline.</li>
              <li>Export SVG per artboard, or one SVG with a group per character (group names become characters).</li>
            </ol>
          </details>
          <details>
            <summary>File names</summary>
            <ol>
              <li><span className="mono">A.svg</span> and <span className="mono">a.svg</span> are kept distinct.</li>
              <li>On macOS (case-insensitive) use <span className="mono">A_.svg</span> or <span className="mono">uni0041.svg</span> for capitals.</li>
              <li>Nordic: <span className="mono">Å.svg</span>, <span className="mono">Aring.svg</span> or <span className="mono">uni00C5.svg</span>.</li>
              <li>Punctuation: <span className="mono">period, comma, question, hyphen…</span></li>
              <li>AI, PDF and EPS files are not read — export SVG.</li>
            </ol>
          </details>
        </div>
      </div>
    </div>
  )
}
