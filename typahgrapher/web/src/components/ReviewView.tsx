import { useMemo, useState } from 'react'
import { useStudio } from '../store'
import { FLAG_TEXT } from './PairPanel'
import { Segmented } from './ui'

export function ReviewView() {
  const s = useStudio()
  const p = s.project!
  const sum = s.summary
  const [filter, setFilter] = useState<'flagged' | 'edited' | 'all'>('flagged')
  const [q, setQ] = useState('')
  const ch = (id: string) => { const g = s.byId[id]; return g?.codepoint != null ? String.fromCodePoint(g.codepoint) : '?' }

  const rows = useMemo(() => {
    if (!sum || !p.auto) return []
    const keys = new Set<string>()
    if (filter === 'flagged') Object.keys(p.auto.flags).forEach(k => keys.add(k))
    if (filter === 'edited') Object.entries(sum.pairSource).forEach(([k, v]) => { if (v !== 'auto') keys.add(k) })
    if (filter === 'all') Object.keys(sum.pairs).forEach(k => keys.add(k))
    let out = [...keys].filter(k => { const [a, b] = k.split(' '); return sum.glyphs[a] && sum.glyphs[b] })
      .map(k => { const [a, b] = k.split(' '); return { k, a, b, txt: ch(a) + ch(b), v: sum.pairs[k] ?? 0, src: sum.pairSource[k] ?? 'auto', flags: p.auto!.flags[k] || [] } })
    if (q) out = out.filter(r => r.txt.includes(q))
    return out.sort((x, y) => Math.abs(y.v) - Math.abs(x.v)).slice(0, 600)
  }, [sum, p.auto, filter, q]) // eslint-disable-line react-hooks/exhaustive-deps

  const outline = p.glyphs.filter(g => g.warnings.some(w => w.level !== 'info'))
  const est = Object.entries(p.auto?.placement.glyphs || {}).filter(([, v]) => v.confidence === 'estimated' || v.caseSuspect)
  const fam = s.font ? `"${s.font}"` : undefined

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Review</h1>
          <p>Automatic spacing is an informed starting point. These are the decisions worth a designer’s eye: pairs the engine was unsure about, pairs held back by collision checks, and outlines that may need attention.</p>
        </div>
      </div>
      {sum && (
        <div className="coverage">
          <div><div className="eyebrow">Kerning pairs</div><div className="v">{Object.keys(sum.pairs).length}</div></div>
          <div><div className="eyebrow">Class pairs</div><div className="v">{sum.classPairCount}</div></div>
          <div><div className="eyebrow">Exceptions</div><div className="v">{sum.exceptionCount}</div></div>
          <div><div className="eyebrow">Flagged</div><div className="v">{Object.keys(p.auto?.flags || {}).length}</div></div>
          <div><div className="eyebrow">Manual edits</div><div className="v">{Object.values(sum.pairSource).filter(v => v !== 'auto').length}</div></div>
        </div>
      )}
      {(outline.length > 0 || est.length > 0 || (sum?.warnings.length ?? 0) > 0) && (
        <section style={{ marginBottom: 24 }}>
          <div className="group-title"><h2>Outlines and metrics</h2></div>
          {sum?.warnings.map((w, i) => <div key={i} className="warnline"><span className={'dot ' + (w.level === 'warning' ? 'warn' : '')} />{w.message}</div>)}
          {est.length > 0 && <div className="warnline"><span className="dot warn" /><span>Vertical position estimated or case looks wrong for <b>{est.map(([id]) => ch(id)).join(' ')}</b>. <button className="btn sm" onClick={() => s.setView('calibrate')}>Calibrate</button></span></div>}
          {outline.map(g => <div key={g.id} className="warnline"><span className="dot warn" /><span><b>{ch(g.id)}</b> ({g.source.name}): {g.warnings.filter(w => w.level !== 'info').map(w => w.message).join(' ')}</span></div>)}
        </section>
      )}
      <div className="row" style={{ marginBottom: 10 }}>
        <Segmented label="Pair filter" value={filter} onChange={setFilter}
          options={[{ value: 'flagged', label: 'Flagged' }, { value: 'edited', label: 'Edited' }, { value: 'all', label: 'All pairs' }]} />
        <input className="txt" placeholder="Find pair, e.g. Ta" value={q} onChange={e => setQ(e.target.value)} aria-label="Find pair" style={{ width: 160 }} />
        <span className="muted">{rows.length} shown</span>
      </div>
      <table className="t">
        <thead><tr><th style={{ width: 120 }}>Pair</th><th style={{ width: 80 }}>Value</th><th style={{ width: 90 }}>Source</th><th>Why</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.k} className="clickable" tabIndex={0} aria-selected={s.selPair?.[0] === r.a && s.selPair?.[1] === r.b}
              onClick={() => s.setSelPair([r.a, r.b])} onKeyDown={e => { if (e.key === 'Enter') s.setSelPair([r.a, r.b]) }}>
              <td style={{ fontFamily: fam, fontSize: 28, lineHeight: 1.1 }}>{r.txt}</td>
              <td className="mono">{r.v > 0 ? '+' : ''}{r.v}</td>
              <td><span className={'tag' + (r.src !== 'auto' ? ' manual' : '')}>{r.src}</span></td>
              <td className="muted">{r.flags.map(f => FLAG_TEXT[f] || f).join(' ')}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
