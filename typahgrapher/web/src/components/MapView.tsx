import { useMemo, useState } from 'react'
import { useStudio } from '../store'
import type { Glyph } from '../types'
import { dBounds } from '../util'
import { charOf, cpLabel, parseCodepoint, Segmented } from './ui'

function Thumb({ d }: { d: string }) {
  const b = dBounds(d)
  if (!b) return <span className="muted">empty</span>
  const pad = Math.max(b[2] - b[0], b[3] - b[1]) * 0.08
  return (
    <svg viewBox={`${b[0] - pad} ${-b[3] - pad} ${b[2] - b[0] + 2 * pad} ${b[3] - b[1] + 2 * pad}`} aria-hidden>
      <path d={d} transform="scale(1 -1)" fill="currentColor" />
    </svg>
  )
}

export function MapView() {
  const s = useStudio()
  const p = s.project!
  const m = s.mapping
  const [filter, setFilter] = useState<'all' | 'attention'>('all')
  const dupIds = useMemo(() => new Set(Object.values(m?.duplicates || {}).flat()), [m])
  const placement = p.auto?.placement?.glyphs || {}

  const status = (g: Glyph) => {
    if (!g.include) return { t: 'Excluded', c: '' }
    if (g.warnings.some(w => w.level === 'error')) return { t: 'Problem', c: 'err' }
    if (g.codepoint == null) return { t: 'Unmapped', c: 'err' }
    if (dupIds.has(g.id)) return { t: 'Duplicate', c: 'err' }
    if (placement[g.id]?.caseSuspect) return { t: 'Check case', c: 'warn' }
    if (g.mapConfidence === 'likely') return { t: 'Check', c: 'warn' }
    return { t: g.mapConfidence === 'manual' ? 'Set' : 'OK', c: g.mapConfidence === 'manual' ? 'manual' : '' }
  }
  const list = p.glyphs.filter(g => filter === 'all' || ['err', 'warn'].includes(status(g).c))
  const attention = p.glyphs.filter(g => ['err', 'warn'].includes(status(g).c)).length

  const setCp = (g: Glyph, raw: string) => {
    const cp = parseCodepoint(raw)
    if (cp === undefined) { s.toast('Type one character or a code like U+00C5'); return }
    if (cp === g.codepoint) return
    s.commit(d => {
      const t = d.glyphs.find(x => x.id === g.id)!
      t.codepoint = cp; t.mapConfidence = 'manual'; t.mapReason = 'Set by you'
    }, { regen: 'all', label: `Map ${g.source.name} → ${cp == null ? 'none' : String.fromCodePoint(cp)}` })
  }

  const issues = useMemo(() => {
    const byMsg = new Map<string, { level: string; ids: string[] }>()
    for (const g of p.glyphs) for (const w of g.warnings) {
      const e = byMsg.get(w.message) || { level: w.level, ids: [] }
      e.ids.push(g.id); byMsg.set(w.message, e)
    }
    return [...byMsg.entries()].sort((a, b) => (a[1].level === 'error' ? -1 : 1) - (b[1].level === 'error' ? -1 : 1))
  }, [p.glyphs])

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Map characters</h1>
          <p>Each drawing needs a character. Names like A, a, Aring or uni00C5 are read automatically — type a character (or U+00C5) to correct one. Missing characters are listed, never invented or substituted.</p>
        </div>
        <span className="sp" />
        <Segmented label="Filter" value={filter} onChange={setFilter}
          options={[{ value: 'all', label: `All ${p.glyphs.length}` }, { value: 'attention', label: `Needs attention ${attention}` }]} />
        <button className="btn" onClick={() => s.setView('import')}>Add files</button>
        <button className="btn primary" onClick={() => s.setView(p.auto?.placement?.needsCalibration ? 'calibrate' : 'preview')}>Continue</button>
      </div>

      {m && (
        <div className="coverage" aria-label="Character coverage">
          {m.groups.map(g => (
            <div key={g.title} title={g.missing.length ? 'Missing: ' + g.missing.join(' ') : 'Complete'}>
              <div className="eyebrow">{g.title}</div>
              <div className="v">{g.present}<span className="muted" style={{ fontSize: 13 }}> / {g.total}</span></div>
              <div className="meter"><i style={{ width: `${(g.present / g.total) * 100}%` }} /></div>
            </div>
          ))}
        </div>
      )}
      {m && m.missingEssential.length > 0 && (
        <div className="warnline"><span className="dot warn" />
          <span>Not in your files: <b style={{ letterSpacing: '.1em' }}>{m.missingEssential.join(' ')}</b>. The font will not contain these characters; apps will fall back to another font.</span>
        </div>
      )}
      {issues.length > 0 && (
        <details style={{ margin: '8px 0 4px' }}>
          <summary className="muted" style={{ cursor: 'pointer' }}>{issues.length} import note{issues.length > 1 ? 's' : ''} about the source files</summary>
          {issues.map(([msg, e]) => (
            <div className="warnline" key={msg}><span className={'dot ' + (e.level === 'error' ? 'err' : e.level === 'warning' ? 'warn' : '')} />
              <span>{msg} <span className="muted">({e.ids.slice(0, 12).map(id => s.byId[id]?.source.name).join(', ')}{e.ids.length > 12 ? '…' : ''})</span></span></div>
          ))}
        </details>
      )}

      <div className="cells" style={{ marginTop: 16, gridTemplateColumns: 'repeat(auto-fill, minmax(112px, 1fr))' }} role="grid" aria-label="Imported drawings">
        {list.map(g => {
          const st = status(g)
          const sel = s.selGlyphs.includes(g.id)
          return (
            <div key={g.id} className="cell" role="gridcell" aria-selected={sel} style={{ opacity: g.include ? 1 : .45 }}
              onClick={e => s.setSelGlyphs(e.shiftKey || e.metaKey ? [...s.selGlyphs, g.id] : [g.id])}>
              {st.c && <span className="flag"><span className={'tag ' + st.c}>{st.t}</span></span>}
              <div className="art"><Thumb d={g.d} /></div>
              <div className="cap" style={{ display: 'grid', gridTemplateColumns: '1fr auto', alignItems: 'center' }}>
                <input className="mapin" aria-label={`Character for ${g.source.name}`} defaultValue={charOf(g.codepoint)}
                  key={g.codepoint ?? 'none'} placeholder="type…"
                  onClick={e => e.stopPropagation()}
                  onBlur={e => setCp(g, e.target.value)}
                  onKeyDown={e => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur() }} />
                <span>{cpLabel(g.codepoint)}</span>
                <span style={{ gridColumn: '1 / 3', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--faint)' }} title={g.source.file}>
                  {g.source.name}
                </span>
                <span style={{ gridColumn: '1 / 3' }}>
                  <button className="btn sm ghost" style={{ padding: 0, height: 18 }} onClick={e => {
                    e.stopPropagation()
                    s.commit(d => { const t = d.glyphs.find(x => x.id === g.id)!; t.include = !t.include }, { regen: 'all', label: g.include ? 'Exclude glyph' : 'Include glyph' })
                  }}>{g.include ? 'Exclude' : 'Include'}</button>
                </span>
              </div>
            </div>
          )
        })}
      </div>
      {list.length === 0 && <p className="muted" style={{ padding: 24 }}>Nothing needs attention.</p>}
    </div>
  )
}
