import { useEffect } from 'react'
import { useStudio } from '../store'
import { Field, Num, Tip } from './ui'

export function CalibrateView() {
  const s = useStudio()
  const p = s.project!
  const sum = s.summary
  const pl = p.auto?.placement
  if (!sum || !pl) return <div className="skeleton">Measuring glyphs…</div>
  const m = sum.metrics
  const top = Math.max(m.yMax, m.ascender) + 40
  const bot = Math.min(m.yMin, m.descender) - 40
  const H = 132
  const k = H / (top - bot)
  const ids = p.glyphs.filter(g => sum.glyphs[g.id]).sort((a, b) => (a.codepoint ?? 0) - (b.codepoint ?? 0)).map(g => g.id)
  const sel = s.selGlyphs.filter(id => sum.glyphs[id])
  const one = sel.length === 1 ? s.byId[sel[0]] : null

  const nudge = (dy: number) => {
    if (!sel.length) return
    s.commit(d => { for (const id of sel) { const g = d.glyphs.find(x => x.id === id)!; g.adjust = { ...g.adjust, dy: (g.adjust?.dy || 0) + dy } } },
      { regen: 'scope', scope: sel, coalesce: 'nudge' + sel.join(), label: 'Move vertically' })
  }
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === 'INPUT') return
      if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
        e.preventDefault(); nudge((e.key === 'ArrowUp' ? 1 : -1) * (e.shiftKey ? 10 : 1))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const lines = [
    { y: m.ascender, l: 'Ascender' }, { y: m.capHeight, l: 'Cap height' }, { y: m.xHeight, l: 'x-height' },
    { y: 0, l: 'Baseline' }, { y: m.descender, l: 'Descender' },
  ]
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Calibrate</h1>
          <p>
            All glyphs share one scale ({pl.basis}; 1 source unit = {pl.scale.toFixed(3)} font units). Baselines were measured
            from flat-bottomed letters. {pl.estimated > 0
              ? <b>{pl.estimated} glyph{pl.estimated > 1 ? 's were' : ' was'} placed by estimate — marked below. Select and nudge with ↑ ↓ (⇧ for 10).</b>
              : 'Nothing needed estimating — check the line-up and continue.'}
          </p>
        </div>
        <span className="sp" />
        <Field label="Cap height" tip="Sets the size of the whole alphabet at once by fixing the height of flat capitals (H, E, T…). Every glyph is scaled by the same factor, so proportions are preserved.">
          <Num label="Cap height" value={p.settings.capHeight} placeholder={String(Math.round(p.settings.upm * 0.7))} unit="u" step={5}
            onChange={v => s.commit(d => { d.settings.capHeight = v }, { regen: 'all', coalesce: 'cap', label: 'Change size' })} />
        </Field>
        <button className="btn primary" onClick={() => s.setView('preview')}>Continue</button>
      </div>

      {one && (
        <div className="row wrap" style={{ border: '1px solid var(--line)', background: 'var(--panel)', padding: '10px 14px', marginBottom: 16, gap: 24 }}>
          <span style={{ fontSize: 28, lineHeight: 1 }}>{one.codepoint != null ? String.fromCodePoint(one.codepoint) : '?'}</span>
          <Field label="Vertical shift" tip="Moves this glyph up or down relative to the baseline, in font units. Use it to correct estimated placement.">
            <Num label="Vertical shift" value={one.adjust?.dy || 0} unit="u" manual={!!one.adjust?.dy}
              onChange={v => s.commit(d => { const g = d.glyphs.find(x => x.id === one.id)!; g.adjust = { ...g.adjust, dy: v || 0 } }, { regen: 'scope', scope: [one.id], label: 'Move vertically' })} />
          </Field>
          <Field label="Scale" tip="Explicit size correction for this glyph only (100% = shared scale). Use sparingly: it changes stroke weight.">
            <Num label="Scale" value={Math.round((one.adjust?.scale || 1) * 1000) / 10} unit="%" step={0.5} manual={(one.adjust?.scale || 1) !== 1}
              onChange={v => s.commit(d => { const g = d.glyphs.find(x => x.id === one.id)!; g.adjust = { ...g.adjust, scale: (v || 100) / 100 } }, { regen: 'scope', scope: [one.id], label: 'Scale glyph' })} />
          </Field>
          <span className="muted">{pl.glyphs[one.id]?.notes?.join(' ')}</span>
        </div>
      )}

      <div className="calib" style={{ padding: '16px 0' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', rowGap: 18, paddingLeft: 84, position: 'relative' }}>
          {ids.map(id => {
            const gs = sum.glyphs[id]
            const est = pl.glyphs[id]?.confidence === 'estimated'
            const w = Math.max(gs.adv, 60) * k
            const selected = sel.includes(id)
            return (
              <svg key={id} width={w} height={H} viewBox={`0 ${-top} ${Math.max(gs.adv, 60)} ${top - bot}`} className={'gl' + (selected ? ' sel' : '')}
                role="button" aria-label={`${s.byId[id]?.codepoint != null ? String.fromCodePoint(s.byId[id].codepoint!) : ''}${est ? ', estimated' : ''}`}
                tabIndex={0} onClick={e => s.setSelGlyphs(e.shiftKey || e.metaKey ? [...sel, id] : [id])}
                onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); s.setSelGlyphs([id]) } }}>
                {lines.map(l => <line key={l.l} x1={0} x2={Math.max(gs.adv, 60)} y1={-l.y} y2={-l.y} stroke={l.y === 0 ? '#121211' : '#d4d3cd'} strokeWidth={l.y === 0 ? 2 / k : 1 / k} />)}
                {selected && <rect x={0} y={-top} width={Math.max(gs.adv, 60)} height={top - bot} fill="rgba(18,18,17,.05)" />}
                <path className="o" d={gs.d} transform="scale(1 -1)" fill={est ? '#a35a00' : '#55544f'} />
              </svg>
            )
          })}
          <div style={{ position: 'absolute', left: 8, top: 0, fontSize: 10, color: 'var(--mute)' }}>
            {lines.filter(l => ['Baseline', 'x-height', 'Cap height'].includes(l.l)).map(l => <div key={l.l} style={{ position: 'absolute', top: (top - l.y) * k - 7, whiteSpace: 'nowrap' }}>{l.l}</div>)}
          </div>
        </div>
      </div>
      <p className="note muted" style={{ marginTop: 12 }}>
        <span style={{ color: 'var(--warn)' }}>■</span> estimated placement · grey = measured.
        Shapes are shown exactly as drawn: overshoots below the baseline are intentional and preserved. <Tip>Round letters (O, o, S) normally dip slightly below the baseline and above the x-height so they look the same size as flat letters. TypÅHgrapher never removes these overshoots.</Tip>
      </p>
    </div>
  )
}
