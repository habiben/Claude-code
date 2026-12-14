import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { DIFFICULT, SAMPLES } from '../project'
import { useStudio } from '../store'
import { Icon, Segmented } from './ui'

type Mode = 'headline' | 'paragraph' | 'alphabet' | 'proof'
interface PV { mode: Mode; lang: 'en' | 'sv'; size: Record<Mode, number>; lh: number; track: number; dark: boolean; lines: boolean; boxes: boolean; kern: boolean; text: Record<string, string> }
const DEF: PV = { mode: 'headline', lang: 'sv', size: { headline: 132, paragraph: 22, alphabet: 64, proof: 56 }, lh: 1.15, track: 0, dark: false, lines: false, boxes: false, kern: true, text: {} }

function loadPV(): PV {
  try { return { ...DEF, ...JSON.parse(localStorage.getItem('tah.preview') || '{}') } } catch { return DEF }
}

function textNodes(el: Node): Text[] {
  const out: Text[] = []
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  while (w.nextNode()) out.push(w.currentNode as Text)
  return out
}
function locate(el: HTMLElement, offset: number): [Text, number] | null {
  let n = 0
  for (const t of textNodes(el)) {
    if (offset <= n + t.length) return [t, offset - n]
    n += t.length
  }
  return null
}

export function PreviewView() {
  const s = useStudio()
  const [pv, setPv] = useState<PV>(loadPV)
  const set = (patch: Partial<PV>) => setPv(v => { const n = { ...v, ...patch }; localStorage.setItem('tah.preview', JSON.stringify(n)); return n })
  const ref = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const [boxes, setBoxes] = useState<{ x: number; y: number; w: number; h: number }[]>([])
  const [pairBox, setPairBox] = useState<{ x: number; y: number; w: number; h: number } | null>(null)
  const [caret, setCaret] = useState<number | null>(null)
  const sum = s.summary
  const m = sum?.metrics
  const size = pv.size[pv.mode]

  const chars = useMemo(() => {
    const present = new Set(Object.keys(s.byCp).map(Number))
    return present
  }, [s.byCp])

  const defaultText = (mode: Mode) => {
    const smp = SAMPLES[pv.lang]
    if (mode === 'headline') return smp.headline
    if (mode === 'paragraph') return smp.paragraph
    const groups = ['ABCDEFGHIJKLMNOPQRSTUVWXYZÅÄÖÆØ', 'abcdefghijklmnopqrstuvwxyzåäöæø', '0123456789', '.,:;!?’‘“”"\'()-–—/+=&@']
    return groups.map(g => Array.from(g).filter(c => chars.has(c.codePointAt(0)!)).join('')).filter(Boolean).join('\n')
  }
  const textKey = `${pv.mode}.${pv.lang}`
  const text = pv.mode === 'alphabet' ? defaultText('alphabet') : (pv.text[textKey] ?? defaultText(pv.mode))

  // sync contenteditable content when switching sample (not while typing)
  useEffect(() => {
    if (ref.current && ref.current.textContent !== text && document.activeElement !== ref.current) ref.current.textContent = text
  }, [text, pv.mode])

  const missing = useMemo(() => {
    const out = new Set<string>()
    for (const c of Array.from(text)) {
      const cp = c.codePointAt(0)!
      if (cp > 32 && cp !== 0xa0 && !chars.has(cp)) out.add(c)
    }
    return [...out]
  }, [text, chars])

  // pair selection from a click / caret position
  const pickAt = useCallback((offset: number) => {
    const el = ref.current
    if (!el) return
    const t = el.textContent || ''
    const arr = Array.from(t)
    // offset is in UTF-16 units; our samples are BMP so indices match
    const a = arr[offset - 1], b = arr[offset]
    setCaret(offset)
    if (!a || !b || /\s/.test(a) || /\s/.test(b)) { s.setSelPair(null); return }
    const ia = s.byCp[a.codePointAt(0)!], ib = s.byCp[b.codePointAt(0)!]
    if (!ia || !ib) { s.toast(`${!ia ? a : b} is not in the font`); return }
    s.setSelPair([ia, ib])
  }, [s])

  const onPointerUp = () => {
    const sel = window.getSelection()
    const el = ref.current
    if (!sel || !el || !sel.isCollapsed || !sel.focusNode || !el.contains(sel.focusNode)) return
    const r = document.createRange()
    r.setStart(el, 0)
    r.setEnd(sel.focusNode, sel.focusOffset)
    pickAt(r.toString().length)
  }

  // overlay geometry
  useLayoutEffect(() => {
    const el = ref.current, st = stage.current
    if (!el || !st) { setBoxes([]); setPairBox(null); return }
    const base = st.getBoundingClientRect()
    if (pv.boxes && pv.mode !== 'paragraph') {
      const out: typeof boxes = []
      let off = 0
      for (const tn of textNodes(el)) {
        for (let i = 0; i < tn.length && out.length < 400; i++) {
          const r = document.createRange(); r.setStart(tn, i); r.setEnd(tn, i + 1)
          const rc = r.getBoundingClientRect()
          if (rc.width > 0 && !/\s/.test(tn.data[i])) out.push({ x: rc.left - base.left, y: rc.top - base.top, w: rc.width, h: rc.height })
        }
        off += tn.length
      }
      setBoxes(out)
    } else setBoxes([])
    if (s.selPair && caret != null && pv.mode !== 'proof') {
      const p0 = locate(el, caret - 1), p1 = locate(el, caret + 1)
      if (p0 && p1) {
        const r = document.createRange(); r.setStart(p0[0], p0[1]); r.setEnd(p1[0], p1[1])
        const rc = r.getBoundingClientRect()
        setPairBox({ x: rc.left - base.left - 3, y: rc.top - base.top, w: rc.width + 6, h: rc.height })
      } else setPairBox(null)
    } else setPairBox(null)
  }, [pv, s.fontVersion, s.selPair, caret, text, sum])

  useEffect(() => { if (!s.selPair) setCaret(null) }, [s.selPair])

  // proof list
  const proof = useMemo(() => {
    if (!sum || !s.project?.auto) return []
    const idToChar = (id: string) => { const g = s.byId[id]; return g?.codepoint != null ? String.fromCodePoint(g.codepoint) : '' }
    const seen = new Set<string>()
    const out: { a: string; b: string; ia: string; ib: string; flagged: boolean }[] = []
    const add = (ia: string, ib: string) => {
      const k = ia + ' ' + ib
      if (seen.has(k)) return
      seen.add(k)
      out.push({ a: idToChar(ia), b: idToChar(ib), ia, ib, flagged: !!s.project!.auto!.flags[k] })
    }
    for (const p of DIFFICULT) {
      const [a, b] = Array.from(p)
      const ia = s.byCp[a.codePointAt(0)!], ib = s.byCp[b.codePointAt(0)!]
      if (ia && ib) add(ia, ib)
    }
    const flagged = Object.keys(s.project.auto.flags).filter(k => k in sum.pairs)
    for (const k of flagged.slice(0, 40)) { const [a, b] = k.split(' '); if (sum.glyphs[a] && sum.glyphs[b]) add(a, b) }
    const strongest = Object.entries(sum.pairs).sort((x, y) => Math.abs(y[1]) - Math.abs(x[1])).slice(0, 60)
    for (const [k] of strongest) { const [a, b] = k.split(' '); if (sum.glyphs[a] && sum.glyphs[b]) add(a, b) }
    return out
  }, [sum, s.project?.auto, s.byCp, s.byId])

  const guideBg = useMemo(() => {
    if (!pv.lines || !m) return undefined
    const fs = size, lh = pv.lh * fs, upm = m.unitsPerEm
    const ascPx = (m.ascender / upm) * fs, descPx = (-m.descender / upm) * fs
    const baseline = (lh - (ascPx + descPx)) / 2 + ascPx
    const at = (y: number, c: string) => `linear-gradient(to bottom, transparent ${y}px, ${c} ${y}px, ${c} ${y + 1}px, transparent ${y + 1}px)`
    const c = pv.dark ? 'rgba(255,255,255,.28)' : 'rgba(0,0,0,.16)'
    const b = pv.dark ? 'rgba(255,255,255,.6)' : 'rgba(0,0,0,.5)'
    return {
      backgroundImage: [at(baseline, b), at(baseline - (m.xHeight / upm) * fs, c), at(baseline - (m.capHeight / upm) * fs, c)].join(','),
      backgroundSize: `100% ${lh}px`,
    }
  }, [pv.lines, pv.lh, pv.dark, size, m])

  const fam = s.font ? `"${s.font}", system-ui` : undefined
  const pairValue = s.selPair && sum ? (sum.pairs[`${s.selPair[0]} ${s.selPair[1]}`] ?? 0) : 0

  return (
    <>
      <div className="pv-bar" role="toolbar" aria-label="Preview controls">
        <Segmented label="Preview mode" value={pv.mode} onChange={v => set({ mode: v })}
          options={[{ value: 'headline', label: 'Headline' }, { value: 'paragraph', label: 'Paragraph' }, { value: 'alphabet', label: 'Alphabet' }, { value: 'proof', label: 'Kerning proof' }]} />
        <Segmented label="Sample language" value={pv.lang} onChange={v => set({ lang: v })}
          options={[{ value: 'sv', label: 'SV' }, { value: 'en', label: 'EN' }]} />
        <label className="ctl">Size<input type="range" min={10} max={320} value={size} onChange={e => set({ size: { ...pv.size, [pv.mode]: +e.target.value } })} /><output>{size}px</output></label>
        <label className="ctl">Leading<input type="range" min={0.8} max={2.2} step={0.05} value={pv.lh} onChange={e => set({ lh: +e.target.value })} /><output>{pv.lh.toFixed(2)}</output></label>
        <label className="ctl" title="Preview tracking only — not written into the font">Tracking<input type="range" min={-80} max={200} step={5} value={pv.track} onChange={e => set({ track: +e.target.value })} /><output>{pv.track}</output></label>
        <span className="sp" />
        <button className="icon-btn" aria-pressed={!pv.kern} onClick={() => set({ kern: !pv.kern })} title="Compare without kerning (preview only)" aria-label="Disable kerning in preview" style={{ width: 'auto', padding: '0 8px', fontSize: 12 }}>{pv.kern ? 'Kerning on' : 'Kerning off'}</button>
        <button className="icon-btn" aria-pressed={pv.lines} onClick={() => set({ lines: !pv.lines })} title="Baseline, x-height and cap height" aria-label="Show metric guides"><Icon name="guides" /></button>
        <button className="icon-btn" aria-pressed={pv.boxes} onClick={() => set({ boxes: !pv.boxes })} title="Spacing boxes (advance widths)" aria-label="Show spacing boxes" style={{ fontSize: 13, fontWeight: 600 }}>▯</button>
        <button className="icon-btn" aria-pressed={pv.dark} onClick={() => set({ dark: !pv.dark })} title="Dark background" aria-label="Dark background"><Icon name={pv.dark ? 'sun' : 'moon'} /></button>
      </div>
      <div ref={stage} className={'stage' + (pv.dark ? ' dark' : '')}>
        {!sum && <div className="skeleton">{s.status.state === 'error' ? s.status.message : 'Building the first version of your font…'}</div>}
        {sum && pv.mode !== 'proof' && (
          <div ref={ref} className={'specimen' + (s.font ? '' : ' fallback')} key={pv.mode + pv.lang + (pv.mode === 'alphabet' ? text : '')}
            contentEditable={pv.mode === 'alphabet' ? false : ('plaintext-only' as unknown as boolean)} suppressContentEditableWarning spellCheck={false}
            role="textbox" aria-multiline aria-label="Preview text — click between two letters to inspect the pair"
            style={{ fontFamily: fam, fontSize: size, lineHeight: pv.lh, letterSpacing: `${pv.track / 1000}em`, fontKerning: pv.kern ? 'normal' : 'none', fontFeatureSettings: pv.kern ? '"kern" 1' : '"kern" 0', maxWidth: pv.mode === 'paragraph' ? '34em' : undefined, ...guideBg }}
            onMouseUp={onPointerUp} onKeyUp={e => { if (e.key.startsWith('Arrow')) onPointerUp() }}
            onInput={e => { const t = (e.target as HTMLElement).textContent || ''; set({ text: { ...pv.text, [textKey]: t } }) }}>
            {text}
          </div>
        )}
        {sum && pv.mode === 'proof' && (
          <div className="proof-grid" style={{ fontFamily: fam, fontSize: size, lineHeight: pv.lh, letterSpacing: `${pv.track / 1000}em`, fontKerning: pv.kern ? 'normal' : 'none' }}>
            {proof.map(p => {
              const ctxL = /\p{Lu}/u.test(p.a) ? 'H' : /\p{Ll}/u.test(p.a) ? 'n' : 'H'
              const ctxR = /\p{Lu}/u.test(p.b) ? 'H' : /\p{Ll}/u.test(p.b) ? 'n' : 'n'
              const on = s.selPair?.[0] === p.ia && s.selPair?.[1] === p.ib
              return (
                <button key={p.ia + p.ib} className="proof-item" aria-pressed={on} onClick={() => s.setSelPair([p.ia, p.ib])}
                  title={`${p.a}${p.b}: ${sum.pairs[p.ia + ' ' + p.ib] ?? 0}`} aria-label={`Pair ${p.a}${p.b}, ${sum.pairs[p.ia + ' ' + p.ib] ?? 0} units`}>
                  <span style={{ opacity: .35 }}>{ctxL}</span>{p.a}{p.b}<span style={{ opacity: .35 }}>{ctxR}</span>
                  {p.flagged && <span className="fl" />}
                </button>
              )
            })}
          </div>
        )}
        <div className="guides-layer" aria-hidden>
          {boxes.map((b, i) => <div key={i} className="char-box" style={{ left: b.x, top: b.y, width: b.w, height: b.h }} />)}
          {pairBox && <div className="pair-box" data-v={(pairValue > 0 ? '+' : '') + pairValue} style={{ left: pairBox.x, top: pairBox.y, width: pairBox.w, height: pairBox.h }} />}
        </div>
        {sum && (
          <div className="pv-hint">
            {pv.mode === 'proof' ? 'Click a pair to adjust it. Dots mark pairs flagged for review.' : pv.mode === 'alphabet' ? 'Every character in the font.' : 'Type to edit. Click between two letters to inspect and adjust that pair.'}
            {' '}Rendered with the generated font{pv.kern ? ', OpenType kerning on' : ', kerning off'}. Tracking and leading are preview-only.
            {missing.length > 0 && <> Not in the font (shown in a system font): <b>{missing.join(' ')}</b>.</>}
          </div>
        )}
      </div>
    </>
  )
}
