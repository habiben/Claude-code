import { useEffect } from 'react'
import { pairKey } from '../project'
import { useStudio } from '../store'
import { Icon, Num, Tip } from './ui'

export const FLAG_TEXT: Record<string, string> = {
  collision: 'Without kerning these shapes come closer than the minimum clearance.',
  limited: 'Kerning was held back to keep the minimum clearance between shapes.',
  clamped: 'Reached the maximum kerning limit — check it visually.',
  large: 'Unusually large value — worth a look.',
  uncertain: 'The shapes share little height, so the value is a best guess.',
}

export function usePairInfo(pair: [string, string] | null) {
  const s = useStudio()
  if (!pair || !s.project || !s.summary) return null
  const [a, b] = pair
  const key = pairKey(a, b)
  const sum = s.summary
  const lk = sum.leftOf[a], rk = sum.rightOf[b]
  return {
    key, a, b,
    value: sum.pairs[key] ?? 0,
    source: sum.pairSource[key] ?? (sum.pairs[key] ? 'auto' : 'none'),
    auto: s.project.auto?.pairs[key] ?? 0,
    flags: s.project.auto?.flags[key] ?? [],
    override: s.project.overrides.pairs[key],
    leftClass: lk, rightClass: rk,
    leftMembers: sum.classes.left[lk] || [a],
    rightMembers: sum.classes.right[rk] || [b],
    classOverride: s.project.overrides.classPairs[`${lk} ${rk}`],
  }
}

export function PairPanel() {
  const s = useStudio()
  const info = usePairInfo(s.selPair)
  const ch = (id: string) => { const g = s.byId[id]; return g?.codepoint != null ? String.fromCodePoint(g.codepoint) : '?' }

  const setValue = (v: number | null, label = 'Kern pair') => {
    if (!info) return
    s.commit(d => {
      if (v == null) delete d.overrides.pairs[info.key]
      else d.overrides.pairs[info.key] = { value: Math.round(v) }
    }, { regen: 'none', coalesce: 'pair' + info.key, label: `${label} ${ch(info.a)}${ch(info.b)}` })
  }
  useEffect(() => {
    if (!info) return
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (t?.isContentEditable || t?.tagName === 'INPUT' || t?.tagName === 'TEXTAREA') return
      if (e.key === 'Escape') s.setSelPair(null)
      if (e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        e.preventDefault()
        setValue(info.value + (e.key === 'ArrowRight' ? 1 : -1) * (e.shiftKey ? 1 : 5))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })
  if (!info) return null
  const names = (ids: string[]) => ids.slice(0, 14).map(ch).join(' ') + (ids.length > 14 ? ' …' : '')
  const src = { auto: 'Automatic', manual: 'Manual', class: 'Class edit', excluded: 'No kerning', none: 'Not kerned' }[info.source] || info.source

  return (
    <aside className="pairpanel" aria-label="Pair inspector">
      <div className="pp-head">
        <span className="row"><b>Pair</b><span className={'tag' + (info.source === 'manual' || info.source === 'class' ? ' manual' : '')}>{src}</span></span>
        <button className="icon-btn" aria-label="Close pair inspector" onClick={() => s.setSelPair(null)}><Icon name="close" /></button>
      </div>
      <div className="pp-art" style={{ fontFamily: s.font ? `"${s.font}"` : undefined }}>
        <span style={{ color: 'var(--faint)' }}>{/[a-zåäöæøé]/.test(ch(info.a)) ? 'n' : 'H'}</span>
        {ch(info.a)}{ch(info.b)}
        <span style={{ color: 'var(--faint)' }}>{/[a-zåäöæøé]/.test(ch(info.b)) ? 'n' : 'H'}</span>
      </div>
      <div className="pp-body">
        <div className="row">
          <span className="big-num" aria-live="polite">{info.value > 0 ? '+' : ''}{info.value}</span>
          <span className="muted">units · auto {info.auto}</span>
          <span className="sp" />
          <Num label="Kerning value" value={info.value} onChange={v => setValue(v ?? 0)} manual={info.source === 'manual'} />
        </div>
        <div className="row">
          {[-10, -5, -1].map(d => <button key={d} className="btn sm" onClick={() => setValue(info.value + d)}>{d}</button>)}
          <span className="sp" />
          {[1, 5, 10].map(d => <button key={d} className="btn sm" onClick={() => setValue(info.value + d)}>+{d}</button>)}
        </div>
        {info.flags.length > 0 && (
          <div>{info.flags.map(f => <div key={f} className="warnline"><span className="dot warn" />{FLAG_TEXT[f] || f}</div>)}</div>
        )}
        <div className="muted" style={{ fontSize: 12 }}>
          Left class: <b style={{ color: 'var(--ink)' }}>{names(info.leftMembers)}</b><br />
          Right class: <b style={{ color: 'var(--ink)' }}>{names(info.rightMembers)}</b>
          <Tip>Glyphs with the same side shape share kerning (for example A, Å and Ä). A class edit applies to every combination; an edit to this pair only creates an exception.</Tip>
        </div>
        <div className="row wrap">
          <button className="btn sm" disabled={!info.override} onClick={() => setValue(null, 'Reset pair')}><Icon name="reset" />Use automatic</button>
          <button className="btn sm" onClick={() => s.commit(d => { d.overrides.pairs[info.key] = { exclude: true } }, { regen: 'none', label: 'Remove kerning' })}>No kerning</button>
          <button className="btn sm" title="Apply this value to every pair in these two classes"
            onClick={() => s.commit(d => {
              d.overrides.classPairs[`${info.leftClass} ${info.rightClass}`] = info.value
              for (const a of info.leftMembers) for (const b of info.rightMembers) delete d.overrides.pairs[pairKey(a, b)]
            }, { regen: 'none', label: 'Kern classes' })}>Apply to classes</button>
          {info.classOverride != null && (
            <button className="btn sm ghost" onClick={() => s.commit(d => { delete d.overrides.classPairs[`${info.leftClass} ${info.rightClass}`] }, { regen: 'none', label: 'Reset class pair' })}>Reset class</button>
          )}
        </div>
        <div className="muted" style={{ fontSize: 11 }}><span className="kbd">Alt</span>+<span className="kbd">←</span>/<span className="kbd">→</span> ±5 · with <span className="kbd">⇧</span> ±1 · <span className="kbd">Esc</span> close</div>
      </div>
    </aside>
  )
}
