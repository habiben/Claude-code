import { useMemo } from 'react'
import { useStudio } from '../store'

const GROUPS: [string, string][] = [
  ['Uppercase', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'],
  ['Lowercase', 'abcdefghijklmnopqrstuvwxyz'],
  ['Nordic', 'ÅÄÖÆØÜÉåäöæøüé'],
  ['Figures', '0123456789'],
  ['Punctuation', '.,:;!?¡¿\'"‘’“”‚„«»‹›-–—()[]{}/\\|&@#%*+=<>_~^`´¨°§¶•…·'],
  ['Symbols', '$€£¥¢©®™'],
]

export function GlyphsView() {
  const s = useStudio()
  const p = s.project!
  const sum = s.summary
  const known = useMemo(() => new Set(GROUPS.flatMap(([, c]) => Array.from(c).map(x => x.codePointAt(0)!))), [])
  const others = p.glyphs.filter(g => g.codepoint != null && !known.has(g.codepoint) && sum?.glyphs[g.id])
  const fam = s.font ? `"${s.font}"` : undefined

  const select = (id: string, e: React.MouseEvent | React.KeyboardEvent) => {
    if (e.shiftKey || e.metaKey || e.ctrlKey) {
      s.setSelGlyphs(s.selGlyphs.includes(id) ? s.selGlyphs.filter(x => x !== id) : [...s.selGlyphs, id])
    } else s.setSelGlyphs([id])
    s.setInspector(true)
  }

  const cell = (c: string, id?: string) => {
    if (!id || !sum?.glyphs[id]) {
      return (
        <div key={c} className="cell missing" role="gridcell" aria-label={`${c} missing`}>
          <div className="art">{c}</div>
          <div className="cap"><span>missing</span></div>
        </div>
      )
    }
    const g = s.byId[id]
    const gs = sum.glyphs[id]
    const pl = p.auto?.placement.glyphs[id]
    const warn = g.warnings.some(w => w.level !== 'info') || pl?.confidence === 'estimated' || pl?.caseSuspect
    const edited = gs.src.lsb === 'manual' || gs.src.rsb === 'manual' || !!g.adjust?.dy || (g.adjust?.scale ?? 1) !== 1
    return (
      <button key={c + id} className="cell" role="gridcell" aria-selected={s.selGlyphs.includes(id)}
        aria-label={`${c}, advance ${gs.adv}${warn ? ', has warnings' : ''}${edited ? ', edited' : ''}`}
        onClick={e => select(id, e)}>
        {(warn || edited) && <span className="flag">{warn ? <span className="dot warn" /> : <span className="tag manual">Edited</span>}</span>}
        <div className="art"><span className="glyphchar" style={{ fontFamily: fam }}>{c}</span></div>
        <div className="cap" title={`Left ${gs.lsb} · advance ${gs.adv} · right ${gs.rsb}`}><span>{gs.lsb}</span><b>{gs.adv}</b><span>{gs.rsb}</span></div>
      </button>
    )
  }

  const total = GROUPS.reduce((n, [, c]) => n + c.length, 0)
  const present = GROUPS.reduce((n, [, c]) => n + Array.from(c).filter(x => s.byCp[x.codePointAt(0)!]).length, 0)
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Glyphs</h1>
          <p>{present} of {total} Latin/Nordic characters present{others.length ? `, plus ${others.length} more` : ''}. Captions show left sidebearing · advance width · right sidebearing. Select one or several (⇧/⌘-click) to edit in the inspector.</p>
        </div>
      </div>
      {GROUPS.map(([title, chars]) => (
        <section key={title} aria-label={title}>
          <div className="group-title"><h2>{title}</h2><span className="muted">{Array.from(chars).filter(c => s.byCp[c.codePointAt(0)!]).length}/{Array.from(chars).length}</span></div>
          <div className="cells" role="grid">{Array.from(chars).map(c => cell(c, s.byCp[c.codePointAt(0)!]))}</div>
        </section>
      ))}
      {others.length > 0 && (
        <section>
          <div className="group-title"><h2>Other</h2></div>
          <div className="cells" role="grid">{others.map(g => cell(String.fromCodePoint(g.codepoint!), g.id))}</div>
        </section>
      )}
    </div>
  )
}
