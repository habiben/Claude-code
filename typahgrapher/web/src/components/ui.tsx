import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

export function Icon({ name, title }: { name: string; title?: string }) {
  const paths: Record<string, ReactNode> = {
    undo: <><path d="M6 4 3 7l3 3" /><path d="M3 7h7a3.5 3.5 0 0 1 0 7H7" /></>,
    redo: <><path d="m10 4 3 3-3 3" /><path d="M13 7H6a3.5 3.5 0 0 0 0 7h3" /></>,
    panel: <><rect x="2.5" y="3" width="11" height="10" /><path d="M9.5 3v10" /></>,
    close: <><path d="m4 4 8 8M12 4l-8 8" /></>,
    up: <path d="m4 10 4-4 4 4" />,
    down: <path d="m4 6 4 4 4-4" />,
    left: <path d="m10 4-4 4 4 4" />,
    right: <path d="m6 4 4 4-4 4" />,
    upload: <><path d="M8 11V3M5 6l3-3 3 3" /><path d="M3 11v2h10v-2" /></>,
    download: <><path d="M8 3v8M5 8l3 3 3-3" /><path d="M3 13h10" /></>,
    warn: <><path d="M8 2.5 14 13H2Z" /><path d="M8 6.5v3M8 11.2v.1" /></>,
    check: <path d="m3.5 8.5 3 3 6-7" />,
    link: <><path d="M7 9a2.5 2.5 0 0 0 3.5 0l2-2A2.5 2.5 0 0 0 9 3.5l-.7.7" /><path d="M9 7a2.5 2.5 0 0 0-3.5 0l-2 2A2.5 2.5 0 0 0 7 12.5l.7-.7" /></>,
    sun: <><circle cx="8" cy="8" r="3" /><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1" /></>,
    moon: <path d="M12.5 10A5 5 0 0 1 6 3.5a5 5 0 1 0 6.5 6.5Z" />,
    guides: <><path d="M2 5h12M2 11h12" /><path d="M2 8h12" strokeDasharray="1.5 1.5" /></>,
    file: <><path d="M4 2h5l3 3v9H4Z" /><path d="M9 2v3h3" /></>,
    folder: <path d="M2 4h4l1.5 1.5H14V13H2Z" />,
    lock: <><rect x="3.5" y="7" width="9" height="6.5" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></>,
    reset: <><path d="M3 8a5 5 0 1 0 1.5-3.5" /><path d="M3 2.5v3h3" /></>,
    plus: <path d="M8 3v10M3 8h10" />,
    minus: <path d="M3 8h10" />,
  }
  return (
    <svg className="i" viewBox="0 0 16 16" aria-hidden={title ? undefined : true} role={title ? 'img' : undefined}>
      {title && <title>{title}</title>}
      {paths[name]}
    </svg>
  )
}

export function Tip({ children }: { children: ReactNode }) {
  const id = useId()
  return (
    <span className="tip" tabIndex={0} aria-describedby={id}>
      ?<span className="bubble" role="tooltip" id={id}>{children}</span>
    </span>
  )
}

export function Segmented<T extends string>({ value, options, onChange, label }:
  { value: T; options: { value: T; label: ReactNode; title?: string }[]; onChange: (v: T) => void; label: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const onKey = (e: React.KeyboardEvent) => {
    const i = options.findIndex(o => o.value === value)
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      const n = options[(i + (e.key === 'ArrowRight' ? 1 : options.length - 1)) % options.length]
      onChange(n.value)
      requestAnimationFrame(() => (ref.current?.querySelector('[aria-checked="true"]') as HTMLElement)?.focus())
    }
  }
  return (
    <div className="seg" role="radiogroup" aria-label={label} ref={ref} onKeyDown={onKey}>
      {options.map(o => (
        <button key={o.value} role="radio" aria-checked={o.value === value} tabIndex={o.value === value ? 0 : -1}
          title={o.title} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (b: boolean) => void; label: string }) {
  return <button className="toggle" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)} />
}

/** Numeric input: type, arrow keys (Shift ×10), or scrub the label. */
export function Num({ value, onChange, step = 1, min, max, unit, manual, placeholder, label, width }:
  { value: number | null | undefined; onChange: (v: number | null) => void; step?: number; min?: number; max?: number
    unit?: string; manual?: boolean; placeholder?: string; label: string; width?: number }) {
  const [text, setText] = useState(value == null ? '' : String(value))
  const focused = useRef(false)
  useEffect(() => { if (!focused.current) setText(value == null ? '' : String(value)) }, [value])
  const clamp = (v: number) => Math.max(min ?? -Infinity, Math.min(max ?? Infinity, v))
  const commit = (t: string) => {
    if (t.trim() === '') { onChange(null); return }
    const v = Number(t.replace(',', '.'))
    if (Number.isFinite(v)) onChange(clamp(Math.round(v / step) * step))
    else setText(value == null ? '' : String(value))
  }
  const bump = (d: number) => {
    const base = value ?? Number(placeholder) ?? 0
    onChange(clamp(Math.round(((Number.isFinite(base) ? base : 0) + d) * 1000) / 1000))
  }
  return (
    <span className={'num' + (manual ? ' manual' : '')} style={width ? { width } : undefined}>
      <button tabIndex={-1} aria-hidden onClick={() => bump(-step)}>−</button>
      <input aria-label={label} value={text} placeholder={placeholder} inputMode="decimal"
        onFocus={e => { focused.current = true; e.target.select() }}
        onBlur={() => { focused.current = false; commit(text) }}
        onChange={e => setText(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter') { commit(text); (e.target as HTMLInputElement).blur() }
          if (e.key === 'Escape') { setText(value == null ? '' : String(value)); (e.target as HTMLInputElement).blur() }
          if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
            e.preventDefault()
            bump((e.key === 'ArrowUp' ? 1 : -1) * step * (e.shiftKey ? 10 : 1))
          }
        }} />
      {unit && <span className="unit">{unit}</span>}
      <button tabIndex={-1} aria-hidden onClick={() => bump(step)}>+</button>
    </span>
  )
}

export function Slider({ value, min, max, step = 1, onChange, label, format }:
  { value: number; min: number; max: number; step?: number; onChange: (v: number) => void; label: string; format?: (v: number) => string }) {
  return (
    <span className="slider">
      <input type="range" min={min} max={max} step={step} value={value} aria-label={label}
        onChange={e => onChange(Number(e.target.value))} />
      <output>{format ? format(value) : value}</output>
    </span>
  )
}

export function Field({ label, tip, children, auto }: { label: ReactNode; tip?: ReactNode; children: ReactNode; auto?: ReactNode }) {
  return (
    <div className="field">
      <span className="lbl">{label}{tip && <Tip>{tip}</Tip>}{auto != null && <span className="auto">{auto}</span>}</span>
      <span className="row">{children}</span>
    </div>
  )
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null
    ref.current?.querySelector<HTMLElement>('button, [tabindex], input')?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('keydown', onKey); prev?.focus() }
  }, [onClose])
  return (
    <div className="scrim" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
      <div className="dialog" role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <header><h2>{title}</h2><button className="icon-btn" onClick={onClose} aria-label="Close"><Icon name="close" /></button></header>
        <div className="body">{children}</div>
      </div>
    </div>
  )
}

export const cpLabel = (cp: number | null | undefined) =>
  cp == null ? '—' : 'U+' + cp.toString(16).toUpperCase().padStart(4, '0')

export const charOf = (cp: number | null | undefined) => (cp == null ? '' : String.fromCodePoint(cp))

/** Parse user input for a character mapping: "Å", "U+00C5", "uni00C5", "0xC5", "00C5". */
export function parseCodepoint(s: string): number | null | undefined {
  const t = s.trim()
  if (!t) return null
  const m = /^(?:u\+|uni|u|0x)?([0-9a-f]{4,6})$/i.exec(t)
  if (m && t.length >= 4) return parseInt(m[1], 16)
  const chars = Array.from(t.normalize('NFC'))
  if (chars.length === 1) return chars[0].codePointAt(0)!
  return undefined
}

export function GlyphSVG({ d, upm = 1000, asc = 900, desc = -250, adv, guides, className }:
  { d: string; upm?: number; asc?: number; desc?: number; adv?: number; guides?: { y: number; label?: string }[]; className?: string }) {
  void upm
  const w = adv ?? 1000
  const h = asc - desc
  return (
    <svg className={className} viewBox={`${-40} ${-asc} ${w + 80} ${h}`} preserveAspectRatio="xMidYMid meet" aria-hidden
      style={{ width: '100%', height: '100%', display: 'block' }}>
      {guides?.map((g, i) => <line key={i} x1={-40} x2={w + 40} y1={-g.y} y2={-g.y} stroke="#d4d3cd" strokeWidth={h / 300} />)}
      {adv != null && <><line x1={0} x2={0} y1={-asc} y2={-desc} stroke="#d4d3cd" strokeWidth={h / 300} /><line x1={adv} x2={adv} y1={-asc} y2={-desc} stroke="#d4d3cd" strokeWidth={h / 300} /></>}
      <path d={d} transform="scale(1 -1)" fill="currentColor" />
    </svg>
  )
}
