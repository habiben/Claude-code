import { useRef, useState } from 'react'
import { api } from '../api'
import { useStudio } from '../store'
import type { MetricKey, Project } from '../types'
import { charOf, cpLabel, Field, GlyphSVG, Icon, Num, parseCodepoint, Segmented, Slider, Toggle } from './ui'

type Tab = 'glyph' | 'spacing' | 'kerning' | 'metrics' | 'info'

export function Inspector() {
  const s = useStudio()
  const [tab, setTab] = useState<Tab>('glyph')
  const tabs: [Tab, string][] = [['glyph', 'Glyph'], ['spacing', 'Spacing'], ['kerning', 'Kerning'], ['metrics', 'Metrics'], ['info', 'Font info']]
  return (
    <aside className="inspector" aria-label="Advanced inspector">
      <header><h2>Advanced</h2><button className="icon-btn" onClick={() => s.setInspector(false)} aria-label="Close inspector"><Icon name="close" /></button></header>
      <div className="tabs" role="tablist">
        {tabs.map(([id, l]) => <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{l}</button>)}
      </div>
      {tab === 'glyph' && <GlyphTab />}
      {tab === 'spacing' && <SpacingTab />}
      {tab === 'kerning' && <KerningTab />}
      {tab === 'metrics' && <MetricsTab />}
      {tab === 'info' && <InfoTab />}
    </aside>
  )
}

function GlyphTab() {
  const s = useStudio()
  const p = s.project!
  const sum = s.summary
  const ids = s.selGlyphs.filter(id => s.byId[id])
  const file = useRef<HTMLInputElement>(null)
  if (!ids.length || !sum) return <div className="section"><p className="note">Select a glyph in Glyphs, Map or Calibrate to edit its spacing, mapping and position.</p></div>
  if (ids.length > 1) return <BatchGlyphs ids={ids} />
  const id = ids[0]
  const g = s.byId[id]
  const gs = sum.glyphs[id]
  const auto = p.auto?.glyphs[id]
  const ov = p.overrides.glyphs[id] || {}
  const m = sum.metrics
  const setOv = (patch: Record<string, number | string | null>, label: string) =>
    s.commit(d => {
      const o = { ...(d.overrides.glyphs[id] || {}), ...patch }
      for (const k of Object.keys(o) as (keyof typeof o)[]) if (o[k] == null || o[k] === '') delete o[k]
      if (Object.keys(o).length) d.overrides.glyphs[id] = o
      else delete d.overrides.glyphs[id]
    }, { regen: 'scope', scope: [id], coalesce: label + id, label })

  const replace = async (f: File) => {
    try {
      const r = await api.importFiles([f])
      const ng = r.glyphs[0]
      if (!ng?.d) throw new Error('No outline in that file')
      s.commit(d => { const t = d.glyphs.find(x => x.id === id)!; t.d = ng.d; t.warnings = ng.warnings; t.frame = ng.frame; t.source = { ...ng.source } },
        { regen: 'scope', scope: [id], label: `Replace ${charOf(g.codepoint)}` })
      s.toast('Outline replaced — spacing and kerning for this glyph regenerated; other edits kept.')
    } catch (e) { s.toast((e as Error).message) }
  }
  const pl = p.auto?.placement.glyphs[id]
  return (
    <>
      <div className="section">
        <div style={{ height: 220, color: 'var(--ink)', background: 'var(--paper)', border: '1px solid var(--line)' }}>
          <GlyphSVG d={gs.d} adv={gs.adv} asc={Math.max(m.ascender, m.yMax) + 60} desc={Math.min(m.descender, m.yMin) - 60}
            guides={[{ y: 0 }, { y: m.xHeight }, { y: m.capHeight }]} className="" />
        </div>
        <div className="row" style={{ marginTop: 10 }}>
          <span style={{ fontSize: 26, lineHeight: 1 }}>{charOf(g.codepoint)}</span>
          <span className="mono muted">{gs.name} · {cpLabel(g.codepoint)}</span>
          <span className="sp" />
          <span className="muted" style={{ fontSize: 11 }}>{g.source.name}</span>
        </div>
      </div>
      <div className="section">
        <h3>Spacing</h3>
        <Field label="Left sidebearing" auto={auto ? `auto ${auto.lsb}` : undefined} tip="Space before the glyph, from the origin to the leftmost point of the outline.">
          <Num label="Left sidebearing" value={gs.lsb} manual={gs.src.lsb === 'manual'} unit="u" onChange={v => setOv({ lsb: v }, 'Left sidebearing')} />
        </Field>
        <Field label="Right sidebearing" auto={auto ? `auto ${auto.rsb}` : undefined} tip="Space after the glyph, from its rightmost point to the advance width.">
          <Num label="Right sidebearing" value={gs.rsb} manual={gs.src.rsb === 'manual'} unit="u" onChange={v => setOv({ rsb: v, advance: null }, 'Right sidebearing')} />
        </Field>
        <Field label="Advance width" tip="Total width the glyph occupies: left sidebearing + outline width + right sidebearing. Editing it changes the right sidebearing.">
          <Num label="Advance width" value={gs.adv} manual={ov.advance != null} unit="u" onChange={v => setOv({ advance: v, rsb: null }, 'Advance width')} />
        </Field>
        <Field label="Link left to" tip="Use another glyph’s left sidebearing (e.g. link Ö to O). Accented letters link to their base letter automatically.">
          <input className="txt" style={{ width: 70 }} aria-label="Link left sidebearing to" defaultValue={ov.linkLeft ? charOf(s.byId[ov.linkLeft]?.codepoint) : ''} key={'ll' + id + ov.linkLeft}
            placeholder={gs.src.lsb === 'linked' ? 'auto' : '—'} onBlur={e => { const cp = parseCodepoint(e.target.value); setOv({ linkLeft: cp ? s.byCp[cp] ?? null : null }, 'Link left') }} />
        </Field>
        <Field label="Link right to">
          <input className="txt" style={{ width: 70 }} aria-label="Link right sidebearing to" defaultValue={ov.linkRight ? charOf(s.byId[ov.linkRight]?.codepoint) : ''} key={'lr' + id + ov.linkRight}
            placeholder={gs.src.rsb === 'linked' ? 'auto' : '—'} onBlur={e => { const cp = parseCodepoint(e.target.value); setOv({ linkRight: cp ? s.byCp[cp] ?? null : null }, 'Link right') }} />
        </Field>
        <div className="row" style={{ marginTop: 8 }}>
          <span className="muted" style={{ fontSize: 12 }}>Sources: left {gs.src.lsb}, right {gs.src.rsb}</span>
          <span className="sp" />
          <button className="btn sm" disabled={!p.overrides.glyphs[id]} onClick={() => s.commit(d => { delete d.overrides.glyphs[id] }, { regen: 'scope', scope: [id], label: 'Reset spacing' })}><Icon name="reset" />Reset</button>
        </div>
      </div>
      <div className="section">
        <h3>Mapping & position</h3>
        <Field label="Character" tip="Type the character or a Unicode value (U+00C5).">
          <input className="txt" style={{ width: 90 }} aria-label="Character" key={'cp' + id + g.codepoint} defaultValue={charOf(g.codepoint)}
            onBlur={e => {
              const cp = parseCodepoint(e.target.value)
              if (cp === undefined || cp === g.codepoint) return
              s.commit(d => { const t = d.glyphs.find(x => x.id === id)!; t.codepoint = cp; t.mapConfidence = 'manual' }, { regen: 'all', label: 'Remap glyph' })
            }} />
        </Field>
        <Field label="Vertical shift" tip="Moves the outline up or down relative to the baseline (font units).">
          <Num label="Vertical shift" value={g.adjust?.dy || 0} unit="u" manual={!!g.adjust?.dy}
            onChange={v => s.commit(d => { const t = d.glyphs.find(x => x.id === id)!; t.adjust = { ...t.adjust, dy: v || 0 } }, { regen: 'scope', scope: [id], coalesce: 'dy' + id, label: 'Move vertically' })} />
        </Field>
        <Field label="Scale" tip="Explicit size correction for this glyph only. 100% keeps the shared scale. Changes stroke weight — use sparingly.">
          <Num label="Scale" value={Math.round((g.adjust?.scale ?? 1) * 1000) / 10} unit="%" step={0.5} manual={(g.adjust?.scale ?? 1) !== 1}
            onChange={v => s.commit(d => { const t = d.glyphs.find(x => x.id === id)!; t.adjust = { ...t.adjust, scale: (v || 100) / 100 } }, { regen: 'scope', scope: [id], coalesce: 'sc' + id, label: 'Scale glyph' })} />
        </Field>
        <div className="row" style={{ marginTop: 8 }}>
          <input ref={file} type="file" accept=".svg" hidden onChange={e => { const f = e.target.files?.[0]; if (f) replace(f); e.target.value = '' }} />
          <button className="btn sm" onClick={() => file.current?.click()}><Icon name="upload" />Replace outline…</button>
          <button className="btn sm" onClick={() => s.commit(d => { d.glyphs.find(x => x.id === id)!.include = false }, { regen: 'all', label: 'Exclude glyph' })}>Exclude</button>
        </div>
      </div>
      {(g.warnings.length > 0 || (pl?.notes?.length ?? 0) > 0) && (
        <div className="section">
          <h3>Notes</h3>
          {pl?.notes?.map((n, i) => <div className="warnline" key={'p' + i}><span className="dot warn" />{n}</div>)}
          {g.warnings.map((w, i) => <div className="warnline" key={i}><span className={'dot ' + (w.level === 'error' ? 'err' : w.level === 'warning' ? 'warn' : '')} />{w.message}</div>)}
        </div>
      )}
    </>
  )
}

function BatchGlyphs({ ids }: { ids: string[] }) {
  const s = useStudio()
  const [dl, setDl] = useState(0)
  const [dr, setDr] = useState(0)
  const sum = s.summary!
  const apply = (side: 'lsb' | 'rsb', delta: number) => s.commit(d => {
    for (const id of ids) {
      const cur = sum.glyphs[id]?.[side] ?? 0
      d.overrides.glyphs[id] = { ...(d.overrides.glyphs[id] || {}), [side]: cur + delta }
      if (side === 'rsb') delete d.overrides.glyphs[id].advance
    }
  }, { regen: 'scope', scope: ids, label: `Adjust ${ids.length} glyphs` })
  return (
    <div className="section">
      <h3>{ids.length} glyphs selected</h3>
      <div style={{ fontSize: 28, letterSpacing: '.08em', fontFamily: s.font ? `"${s.font}"` : undefined, margin: '4px 0 12px', wordBreak: 'break-all' }}>
        {ids.map(id => charOf(s.byId[id]?.codepoint)).join('')}
      </div>
      <Field label="Left sidebearings ±"><Num label="Left delta" value={dl} onChange={v => setDl(v || 0)} unit="u" /><button className="btn sm" onClick={() => apply('lsb', dl)}>Apply</button></Field>
      <Field label="Right sidebearings ±"><Num label="Right delta" value={dr} onChange={v => setDr(v || 0)} unit="u" /><button className="btn sm" onClick={() => apply('rsb', dr)}>Apply</button></Field>
      <p className="note">Adds the amount to each glyph’s current value and locks it as a manual edit.</p>
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn sm" onClick={() => s.commit(d => { ids.forEach(id => delete d.overrides.glyphs[id]) }, { regen: 'scope', scope: ids, label: 'Reset spacing' })}><Icon name="reset" />Reset to automatic</button>
        <button className="btn sm" onClick={() => s.commit(() => {}, { regen: 'scope', scope: ids, label: 'Regenerate selected' })}>Regenerate selected</button>
      </div>
    </div>
  )
}

function SpacingTab() {
  const s = useStudio()
  const p = s.project!
  const sp = p.settings.spacing
  const t = p.auto?.targets
  const upd = (fn: (d: Project) => void, label: string, regen: 'all' | 'none' = 'all', coalesce?: string) => s.commit(fn, { regen, label, coalesce })
  const manual = Object.keys(p.overrides.glyphs).length
  return (
    <>
      <div className="section">
        <h3>Spacing</h3>
        <Field label="Preset" tip="Text: looser, for reading sizes. Display: tighter spacing and stronger kerning for headlines.">
          <Segmented label="Spacing preset" value={sp.preset} onChange={v => upd(d => { d.settings.spacing.preset = v }, 'Spacing preset')}
            options={[{ value: 'text', label: 'Text' }, { value: 'display', label: 'Display' }]} />
        </Field>
        <Field label="Overall" tip="Loosens or tightens every glyph’s automatic sidebearings together. Manual edits are kept.">
          <Slider label="Overall spacing" value={sp.amount} min={-100} max={100} step={5} onChange={v => upd(d => { d.settings.spacing.amount = v }, 'Overall spacing', 'all', 'amount')} format={v => (v > 0 ? '+' : '') + v} />
        </Field>
        <Field label="Word space" auto={`auto ${p.auto?.space ?? '—'}`} tip="Width of the space character. Empty = automatic, derived from the width of n.">
          <Num label="Word space" value={sp.wordSpace} placeholder={String(p.auto?.space ?? '')} manual={sp.wordSpace != null} unit="u" step={5}
            onChange={v => upd(d => { d.settings.spacing.wordSpace = v }, 'Word space', 'none', 'ws')} />
        </Field>
        <Field label="Figures" tip="Tabular gives all digits the same width so numbers align in columns. Digit pairs are not kerned when tabular.">
          <Segmented label="Figure widths" value={sp.figures} onChange={v => upd(d => { d.settings.spacing.figures = v }, 'Figure widths')}
            options={[{ value: 'proportional', label: 'Proportional' }, { value: 'tabular', label: 'Tabular' }]} />
        </Field>
        <Field label="Link accented letters" tip="Å, Ä, Ö use the sidebearings of A and O when their bodies match, keeping related letters consistent.">
          <Toggle label="Link accented letters" checked={sp.linkAccents} onChange={b => upd(d => { d.settings.spacing.linkAccents = b }, 'Link accents')} />
        </Field>
        {t && <p className="note">Optical targets: lowercase {Math.round(+t.lower)} u, capitals {Math.round(+t.upper)} u, measured from {String(t.basis)}.</p>}
      </div>
      <div className="section">
        <h3>Regenerate</h3>
        <p className="note" style={{ marginTop: 0 }}>Re-runs automatic spacing and kerning. Your {manual} manual spacing edit{manual === 1 ? '' : 's'} and kerning edits are kept.</p>
        <div className="row wrap" style={{ marginTop: 10 }}>
          <button className="btn sm" onClick={() => s.commit(() => {}, { regen: 'all', label: 'Regenerate all' })}>Regenerate all</button>
          <button className="btn sm danger" disabled={!manual} onClick={() => {
            if (confirm(`Replace ${manual} manual spacing edits with automatic values?`)) s.commit(d => { d.overrides.glyphs = {} }, { regen: 'all', label: 'Clear manual spacing' })
          }}>Replace manual edits…</button>
        </div>
      </div>
    </>
  )
}

function KerningTab() {
  const s = useStudio()
  const p = s.project!
  const k = p.settings.kerning
  const sum = s.summary
  const [side, setSide] = useState<'left' | 'right'>('left')
  const sel = s.selGlyphs.filter(id => sum?.glyphs[id])
  const manual = Object.keys(p.overrides.pairs).length + Object.keys(p.overrides.classPairs).length
  const ch = (id: string) => charOf(s.byId[id]?.codepoint)
  const classes = sum ? Object.entries(sum.classes[side]).filter(([, m]) => m.length > 1).sort((a, b) => b[1].length - a[1].length) : []
  const defaultClear = Math.round((p.settings.spacing.preset === 'display' ? 0.035 : 0.07) * (sum?.metrics.xHeight || 500))
  return (
    <>
      <div className="section">
        <h3>Automatic kerning</h3>
        <Field label="Kerning" tip="Writes OpenType GPOS kerning into the font. Turn off to export spacing only.">
          <Toggle label="Kerning enabled" checked={k.enabled} onChange={b => s.commit(d => { d.settings.kerning.enabled = b }, { regen: 'none', label: 'Toggle kerning' })} />
        </Field>
        <Field label="Strength" tip="Scales every automatic kerning value. 100% is the preset’s calibrated strength.">
          <Slider label="Kerning strength" value={k.strength} min={0} max={200} step={5} onChange={v => s.commit(d => { d.settings.kerning.strength = v }, { regen: 'all', coalesce: 'ks', label: 'Kerning strength' })} format={v => v + '%'} />
        </Field>
        <Field label="Minimum clearance" auto={`auto ${defaultClear}`} tip="The closest two shapes may come after kerning, in font units. Larger values prevent collisions more conservatively.">
          <Num label="Minimum clearance" value={k.minClearance} placeholder={String(defaultClear)} manual={k.minClearance != null} unit="u"
            onChange={v => s.commit(d => { d.settings.kerning.minClearance = v }, { regen: 'all', coalesce: 'mc', label: 'Minimum clearance' })} />
        </Field>
        {sum && <p className="note">{Object.keys(sum.pairs).length} pairs → {sum.classPairCount} class pairs + {sum.exceptionCount} exceptions in GPOS.</p>}
        <div className="row wrap" style={{ marginTop: 10 }}>
          <button className="btn sm" onClick={() => s.commit(() => {}, { regen: 'all', label: 'Regenerate kerning' })}>Regenerate all</button>
          <button className="btn sm" disabled={!sel.length} onClick={() => s.commit(() => {}, { regen: 'scope', scope: sel, label: 'Regenerate selected' })}>Regenerate selected ({sel.length})</button>
          <button className="btn sm danger" disabled={!manual} onClick={() => {
            if (confirm(`Replace ${manual} manual kerning edits with automatic values?`)) s.commit(d => { d.overrides.pairs = {}; d.overrides.classPairs = {} }, { regen: 'none', label: 'Clear manual kerning' })
          }}>Replace manual edits…</button>
        </div>
      </div>
      <div className="section">
        <h3>Classes <Segmented label="Class side" value={side} onChange={setSide} options={[{ value: 'left', label: 'First' }, { value: 'right', label: 'Second' }]} /></h3>
        <p className="note" style={{ marginTop: 0 }}>{side === 'left' ? 'Glyphs sharing a right side — used when they come first in a pair.' : 'Glyphs sharing a left side — used when they come second.'}</p>
        {sel.length === 1 && sum && (
          <Field label={`Move ${ch(sel[0])} to`} tip="Put this glyph into another class, or give it its own.">
            <select className="txt" aria-label="Kerning class" value={(side === 'left' ? sum.leftOf : sum.rightOf)[sel[0]]}
              onChange={e => s.commit(d => { d.overrides.classes[sel[0]] = { ...(d.overrides.classes[sel[0]] || {}), [side]: e.target.value === sel[0] ? null : e.target.value } }, { regen: 'none', label: 'Change kerning class' })}>
              <option value={sel[0]}>Own class</option>
              {Object.entries(sum.classes[side]).filter(([key]) => key !== sel[0]).map(([key, m]) => <option key={key} value={key}>{m.slice(0, 8).map(ch).join(' ')}</option>)}
            </select>
          </Field>
        )}
        <div style={{ display: 'grid', gap: 4, marginTop: 8, fontFamily: s.font ? `"${s.font}"` : undefined, fontSize: 20 }}>
          {classes.map(([key, m]) => (
            <button key={key} className="btn ghost" style={{ justifyContent: 'flex-start', height: 'auto', padding: '4px 6px', fontSize: 20, letterSpacing: '.06em' }}
              onClick={() => s.setSelGlyphs(m)} title="Select members">{m.map(ch).join(' ')}</button>
          ))}
          {!classes.length && <span className="note">No multi-glyph classes yet.</span>}
        </div>
      </div>
    </>
  )
}

const METRICS: [MetricKey, string, string][] = [
  ['capHeight', 'Cap height', 'Height of flat capitals (H). Measured from your drawings; stored in the font for apps that align to it.'],
  ['xHeight', 'x-height', 'Height of flat lowercase letters (x, z). Also used as the spacing zone for lowercase.'],
  ['ascender', 'Ascender', 'Top of the line box used for line spacing (typo/hhea ascender).'],
  ['descender', 'Descender', 'Bottom of the line box (negative). Usually the depth of p and q.'],
  ['lineGap', 'Line gap', 'Extra space between lines at default leading. Ascender − descender + line gap ≈ 1.2 em is a comfortable default.'],
  ['winAscent', 'Win ascent', 'Windows clips anything above this. Automatic = tallest glyph, so nothing is clipped.'],
  ['winDescent', 'Win descent', 'Windows clips anything below this (positive number). Automatic = deepest glyph.'],
]

function MetricsTab() {
  const s = useStudio()
  const p = s.project!
  const sum = s.summary
  const auto = p.auto?.metrics as unknown as Record<string, number> | undefined
  const changeUpm = (upm: number) => {
    const f = upm / p.settings.upm
    s.commit(d => {
      d.settings.upm = upm
      if (d.settings.capHeight) d.settings.capHeight = Math.round(d.settings.capHeight * f)
      for (const k of Object.keys(d.settings.metrics) as MetricKey[]) { const v = d.settings.metrics[k]; if (v != null) d.settings.metrics[k] = Math.round(v * f) }
      for (const o of Object.values(d.overrides.glyphs)) for (const k of ['lsb', 'rsb', 'advance'] as const) if (o[k] != null) o[k] = Math.round(o[k]! * f)
      for (const o of Object.values(d.overrides.pairs)) if (o.value != null) o.value = Math.round(o.value * f)
      for (const k of Object.keys(d.overrides.classPairs)) d.overrides.classPairs[k] = Math.round(d.overrides.classPairs[k] * f)
      if (d.settings.spacing.wordSpace) d.settings.spacing.wordSpace = Math.round(d.settings.spacing.wordSpace * f)
      for (const g of d.glyphs) if (g.adjust?.dy) g.adjust.dy = Math.round(g.adjust.dy * f)
    }, { regen: 'all', label: 'Units per em' })
  }
  return (
    <>
      <div className="section">
        <h3>Grid</h3>
        <Field label="Units per em" tip="Resolution of the font’s coordinate grid. 1000 is standard for OTF; 2048 is common for TrueType. Changing it rescales everything proportionally.">
          <select className="txt" aria-label="Units per em" value={p.settings.upm} onChange={e => changeUpm(+e.target.value)}>
            {[1000, 1024, 2000, 2048].map(v => <option key={v} value={v}>{v}</option>)}
          </select>
        </Field>
        <Field label="Baseline" tip="All glyphs are aligned to baseline 0 using measured or calibrated positions. Adjust individual glyphs in Calibrate.">
          <span className="mono muted">0</span><button className="btn sm" onClick={() => s.setView('calibrate')}>Calibrate</button>
        </Field>
      </div>
      <div className="section">
        <h3>Vertical metrics</h3>
        {METRICS.map(([k, label, tip]) => {
          const v = p.settings.metrics[k]
          const shown = sum ? (sum.metrics as unknown as Record<string, number>)[k] : undefined
          return (
            <Field key={k} label={label} tip={tip} auto={auto?.[k] != null || shown != null ? `auto ${k.startsWith('win') ? '' : auto?.[k] ?? ''}`.trim() : undefined}>
              <Num label={label} value={v ?? null} placeholder={shown != null ? String(shown) : ''} manual={v != null} unit="u"
                onChange={nv => s.commit(d => { if (nv == null) delete d.settings.metrics[k]; else d.settings.metrics[k] = nv }, { regen: k === 'xHeight' || k === 'capHeight' ? 'all' : 'none', coalesce: 'm' + k, label })} />
            </Field>
          )
        })}
        <p className="note">The same values are written to the OS/2 typo, hhea and win fields so macOS, Windows and browsers lay out lines identically (USE_TYPO_METRICS is set).</p>
        {sum?.warnings.map((w, i) => <div key={i} className="warnline"><span className={'dot ' + (w.level === 'warning' ? 'warn' : '')} />{w.message}</div>)}
        {sum && !sum.warnings.some(w => w.code?.startsWith('clip')) && <div className="warnline"><span className="dot ok" />No clipping: win metrics cover {sum.metrics.yMax} to {sum.metrics.yMin}.</div>}
      </div>
    </>
  )
}

function InfoTab() {
  const s = useStudio()
  const p = s.project!
  const set = (k: keyof Project['meta'], v: string | number) => s.commit(d => { (d.meta as Record<string, unknown>)[k] = v }, { regen: 'none', coalesce: 'meta' + k, label: 'Font info' })
  const text = (k: keyof Project['meta'], label: string, ph = '') => (
    <Field label={label}><input className="txt" aria-label={label} value={String(p.meta[k] ?? '')} placeholder={ph} onChange={e => set(k, e.target.value)} style={{ width: 170 }} /></Field>
  )
  return (
    <div className="section">
      <h3>Naming</h3>
      {text('family', 'Family', 'Untitled Sans')}
      <Field label="Style" tip="Regular, Italic, Bold and Bold Italic are linked as a style group. Other names (Light, Black…) get their own family entry in older apps.">
        <input className="txt" aria-label="Style" list="styles" value={p.meta.style} onChange={e => set('style', e.target.value)} style={{ width: 170 }} />
        <datalist id="styles">{['Regular', 'Italic', 'Bold', 'Bold Italic', 'Light', 'Medium', 'Black', 'Display'].map(x => <option key={x} value={x} />)}</datalist>
      </Field>
      <Field label="Weight class" tip="Numeric weight (100 Thin … 400 Regular … 700 Bold … 900 Black). Used to order styles in menus.">
        <select className="txt" aria-label="Weight class" value={p.meta.weightClass} onChange={e => set('weightClass', +e.target.value)}>
          {[100, 200, 300, 400, 500, 600, 700, 800, 900].map(v => <option key={v} value={v}>{v}</option>)}
        </select>
      </Field>
      <Field label="Italic angle" tip="Metadata only — tells apps the font is slanted (degrees, negative leans right). Outlines are never slanted automatically.">
        <Num label="Italic angle" value={p.meta.italicAngle} unit="°" step={0.5} onChange={v => set('italicAngle', v ?? 0)} />
      </Field>
      {text('version', 'Version', '1.000')}
      <hr className="rule" />
      <h3>Credits</h3>
      {text('designer', 'Designer')}
      {text('manufacturer', 'Manufacturer')}
      {text('copyright', 'Copyright', '© 2026 …')}
      {text('license', 'Licence')}
      <p className="note">Written into the font’s name table. No vendor brand is added unless you enter it.</p>
    </div>
  )
}
