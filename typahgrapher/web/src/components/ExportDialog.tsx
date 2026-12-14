import { useEffect, useState } from 'react'
import { api, download } from '../api'
import { useStudio } from '../store'
import type { Check } from '../types'
import { Dialog, Icon } from './ui'

export function saveProject(p: NonNullable<ReturnType<typeof useStudio>['project']>) {
  const name = (p.meta.family || p.name || 'project').replace(/[^\p{L}\p{N}]+/gu, '-')
  download(new Blob([JSON.stringify(p)], { type: 'application/json' }), `${name}.ahtype`)
}

export function ExportDialog({ onClose }: { onClose: () => void }) {
  const s = useStudio()
  const p = s.project!
  const [checks, setChecks] = useState<{ ok: boolean; checks: Check[] } | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    setChecks(null); setErr(null)
    api.validate(p).then(r => { if (live) setChecks(r) }).catch(e => { if (live) setErr((e as Error).message) })
    return () => { live = false }
  }, [p.meta, s.fontVersion]) // eslint-disable-line react-hooks/exhaustive-deps

  const go = async (fmt: string) => {
    setBusy(fmt); setErr(null)
    try {
      const { blob, name } = await api.export(p, fmt)
      download(blob, name)
      s.toast(`Exported ${name}`)
    } catch (e) {
      setErr((e as Error).message)
      const rep = (e as { report?: { ok: boolean; checks: Check[] } }).report
      if (rep) setChecks(rep)
    } finally { setBusy(null) }
  }
  const missing = s.mapping?.missingEssential || []
  const passed = checks?.checks.filter(c => c.ok).length ?? 0
  return (
    <Dialog title="Export" onClose={onClose}>
      <div className="row" style={{ alignItems: 'flex-start', gap: 24 }}>
        <div style={{ flex: 1 }}>
          <div style={{ fontFamily: s.font ? `"${s.font}"` : undefined, fontSize: 44, lineHeight: 1.05, marginBottom: 6 }}>{p.meta.family}</div>
          <div className="muted">{p.meta.style} · {Object.keys(s.summary?.glyphs || {}).length + 2} glyphs · {Object.keys(s.summary?.pairs || {}).length} kerning pairs</div>
        </div>
        <button className="btn primary" disabled={!!busy || !checks?.ok} onClick={() => go('package')}>
          {busy === 'package' ? <span className="spinner" /> : <Icon name="download" />}Download package
        </button>
      </div>
      <p className="note muted" style={{ fontSize: 12 }}>
        Package: OTF + TTF + WOFF2, @font-face CSS, a web specimen, install instructions, the validation report and your project file.
      </p>
      <div className="row" style={{ margin: '12px 0 20px' }}>
        {['otf', 'ttf', 'woff2'].map(f => <button key={f} className="btn sm" disabled={!!busy || !checks?.ok} onClick={() => go(f)}>{f.toUpperCase()} only</button>)}
        <span className="sp" />
        <button className="btn sm" onClick={() => saveProject(p)}><Icon name="file" />Save project (.ahtype)</button>
      </div>
      {missing.length > 0 && <div className="warnline"><span className="dot warn" />Characters not in the font: <b>{missing.join(' ')}</b></div>}
      {err && <div className="warnline" role="alert"><span className="dot err" />{err}</div>}

      <div className="row" style={{ margin: '8px 0 6px' }}>
        <b>Validation</b>
        {!checks && !err && <span className="row muted"><span className="spinner" />Compiling all formats and running checks…</span>}
        {checks && <span className="muted">{passed}/{checks.checks.length} automated checks passed</span>}
      </div>
      {checks && (
        <div className="checks">
          {checks.checks.map((c, i) => (
            <div key={i}><span style={{ color: c.ok ? 'var(--ok)' : 'var(--err)' }}>{c.ok ? '✓' : '✕'}</span><span>{c.name}</span>{c.detail && <span className="d">{c.detail}</span>}</div>
          ))}
        </div>
      )}
      <details style={{ marginTop: 16 }}>
        <summary style={{ cursor: 'pointer' }}><b>Installing and using the fonts</b></summary>
        <ul className="muted" style={{ fontSize: 12, paddingLeft: 18 }}>
          <li><b>macOS:</b> double-click the OTF → Install Font. <b>Windows:</b> right-click → Install. Install one desktop format, not both.</li>
          <li><b>Illustrator / InDesign / Photoshop:</b> kerning method “Metrics” (default) uses the font’s kerning; “Optical” ignores it.</li>
          <li><b>Figma desktop:</b> install the font in the OS. <b>Figma in a browser:</b> needs the Figma font installer running locally (figma.com/downloads) — then reload the tab.</li>
          <li><b>Web:</b> use the WOFF2 with the included CSS.</li>
          <li>Automated checks cover file structure, the OpenType Sanitizer used by browsers, cross-format consistency and kerning via HarfBuzz. Behaviour inside Figma, Adobe apps and OS font menus has not been tested automatically.</li>
        </ul>
      </details>
    </Dialog>
  )
}
