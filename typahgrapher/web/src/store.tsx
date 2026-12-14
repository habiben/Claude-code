import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api } from './api'
import type { MappingReport, Project, Summary, View } from './types'

type Regen = 'auto' | 'all' | 'scope' | 'none'
interface CommitOpts { regen?: Regen; scope?: string[]; coalesce?: string; label?: string }

export interface Status { state: 'idle' | 'building' | 'ok' | 'error'; message?: string; ms?: number }

interface Studio {
  project: Project | null
  summary: Summary | null
  mapping: MappingReport | null
  font: string | null           // CSS font-family of the latest build
  fontVersion: number
  status: Status
  view: View
  setView: (v: View) => void
  selGlyphs: string[]
  setSelGlyphs: (ids: string[]) => void
  selPair: [string, string] | null
  setSelPair: (p: [string, string] | null) => void
  inspector: boolean
  setInspector: (b: boolean) => void
  load: (p: Project, opts?: { regen?: Regen }) => void
  commit: (fn: (draft: Project) => void, opts?: CommitOpts) => void
  undo: () => void
  redo: () => void
  canUndo: boolean
  canRedo: boolean
  lastLabel: string | null
  saved: number | null
  toast: (msg: string) => void
  toasts: { id: number; msg: string }[]
  byId: Record<string, Project['glyphs'][number]>
  byCp: Record<number, string>
  close: () => void
}

const Ctx = createContext<Studio | null>(null)
export const useStudio = () => {
  const s = useContext(Ctx)
  if (!s) throw new Error('Studio context missing')
  return s
}

const HISTORY = 200
const strip = (p: Project): Project => ({ ...p, auto: null })

function b64ToBytes(b64: string) {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

export function StudioProvider({ children }: { children: ReactNode }) {
  const [project, setProject] = useState<Project | null>(null)
  const [revision, setRevision] = useState(0)
  const [summary, setSummary] = useState<Summary | null>(null)
  const [mapping, setMapping] = useState<MappingReport | null>(null)
  const [font, setFont] = useState<string | null>(null)
  const [fontVersion, setFontVersion] = useState(0)
  const [status, setStatus] = useState<Status>({ state: 'idle' })
  const [view, setView] = useState<View>('import')
  const [selGlyphs, setSelGlyphs] = useState<string[]>([])
  const [selPair, setSelPair] = useState<[string, string] | null>(null)
  const [inspector, setInspector] = useState(false)
  const [saved, setSaved] = useState<number | null>(null)
  const [toasts, setToasts] = useState<{ id: number; msg: string }[]>([])
  const [hist, setHist] = useState({ past: 0, future: 0, label: null as string | null })

  const past = useRef<{ p: Project; label: string }[]>([])
  const future = useRef<{ p: Project; label: string }[]>([])
  const lastCoalesce = useRef<{ key: string; t: number } | null>(null)
  const pending = useRef<{ mode: Regen; scope: Set<string> }>({ mode: 'auto', scope: new Set() })
  const seq = useRef(0)
  const abort = useRef<AbortController | null>(null)
  const projectRef = useRef<Project | null>(null)
  projectRef.current = project
  const fontFaces = useRef<FontFace[]>([])

  const toast = useCallback((msg: string) => {
    const id = Date.now() + Math.random()
    setToasts(t => [...t, { id, msg }])
    setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 3200)
  }, [])

  const syncHist = (label: string | null) => setHist({ past: past.current.length, future: future.current.length, label })

  const queue = (mode: Regen, scope?: string[]) => {
    const p = pending.current
    const rank = { none: 0, auto: 1, scope: 2, all: 3 }
    if (mode === 'scope' && scope) scope.forEach(s => p.scope.add(s))
    if (rank[mode] > rank[p.mode]) p.mode = mode
  }

  const load = useCallback((p: Project, opts?: { regen?: Regen }) => {
    past.current = []; future.current = []
    pending.current = { mode: opts?.regen ?? 'auto', scope: new Set() }
    setProject(p); setRevision(r => r + 1); syncHist(null)
    setSelGlyphs([]); setSelPair(null)
  }, [])

  const close = useCallback(() => {
    past.current = []; future.current = []
    setProject(null); setSummary(null); setMapping(null); setFont(null)
    setStatus({ state: 'idle' }); setView('import'); syncHist(null)
    api.clearAutosave().catch(() => {})
  }, [])

  const commit = useCallback((fn: (d: Project) => void, opts: CommitOpts = {}) => {
    const cur = projectRef.current
    if (!cur) return
    const draft = structuredClone(cur)
    fn(draft)
    const now = Date.now()
    const lc = lastCoalesce.current
    const coalesce = opts.coalesce && lc && lc.key === opts.coalesce && now - lc.t < 900
    if (!coalesce) {
      past.current.push({ p: strip(cur), label: opts.label || 'Edit' })
      if (past.current.length > HISTORY) past.current.shift()
    }
    future.current = []
    lastCoalesce.current = opts.coalesce ? { key: opts.coalesce, t: now } : null
    queue(opts.regen ?? 'auto', opts.scope)
    projectRef.current = draft
    setProject(draft); setRevision(r => r + 1); syncHist(opts.label || 'Edit')
  }, [])

  const undo = useCallback(() => {
    const cur = projectRef.current
    const prev = past.current.pop()
    if (!cur || !prev) return
    future.current.push({ p: strip(cur), label: prev.label })
    const next = { ...prev.p, auto: cur.auto }
    queue('auto')
    setProject(next); setRevision(r => r + 1); syncHist(prev.label)
    toast(`Undo: ${prev.label}`)
  }, [toast])

  const redo = useCallback(() => {
    const cur = projectRef.current
    const nxt = future.current.pop()
    if (!cur || !nxt) return
    past.current.push({ p: strip(cur), label: nxt.label })
    queue('auto')
    setProject({ ...nxt.p, auto: cur.auto }); setRevision(r => r + 1); syncHist(nxt.label)
    toast(`Redo: ${nxt.label}`)
  }, [toast])

  // ------------------------------------------------------------ processing
  useEffect(() => {
    if (!project) return
    const delay = 200
    const t = setTimeout(async () => {
      const p = projectRef.current
      if (!p) return
      const job = pending.current
      pending.current = { mode: 'auto', scope: new Set() }
      const mine = ++seq.current
      abort.current?.abort()
      const ac = new AbortController()
      abort.current = ac
      setStatus(s => ({ ...s, state: 'building' }))
      const t0 = performance.now()
      try {
        const res = await api.process(p, job.mode, job.mode === 'scope' ? [...job.scope] : null, ac.signal)
        if (mine !== seq.current) return
        setMapping(res.mapping)
        setSummary(res.summary)
        if (res.auto) {
          const auto = res.auto
          setProject(cur => (cur ? { ...cur, auto } : cur))
        }
        if (res.font) {
          const name = `TAHPreview${p.id}v${mine}`
          const face = new FontFace(name, b64ToBytes(res.font))
          await face.load()
          if (mine !== seq.current) return
          document.fonts.add(face)
          const old = fontFaces.current
          fontFaces.current = [face]
          setFont(name)
          setFontVersion(mine)
          setTimeout(() => old.forEach(f => document.fonts.delete(f)), 1000)
        } else {
          setFont(null)
        }
        setStatus({ state: 'ok', ms: Math.round(performance.now() - t0) })
      } catch (e) {
        if ((e as Error).name === 'AbortError') return
        if (mine !== seq.current) return
        setStatus({ state: 'error', message: (e as Error).message })
      }
    }, delay)
    return () => clearTimeout(t)
  }, [revision]) // eslint-disable-line react-hooks/exhaustive-deps

  // ------------------------------------------------------------ autosave
  useEffect(() => {
    if (!project) return
    const t = setTimeout(() => {
      api.putAutosave(project).then(() => setSaved(Date.now())).catch(() => setSaved(null))
    }, 1200)
    return () => clearTimeout(t)
  }, [project])

  const byId = useMemo(() => Object.fromEntries((project?.glyphs || []).map(g => [g.id, g])), [project?.glyphs])
  const byCp = useMemo(() => {
    const m: Record<number, string> = {}
    for (const g of project?.glyphs || []) {
      if (g.codepoint != null && g.include && summary?.glyphs[g.id] && !(g.codepoint in m)) m[g.codepoint] = g.id
    }
    return m
  }, [project?.glyphs, summary])

  const value: Studio = {
    project, summary, mapping, font, fontVersion, status, view, setView, selGlyphs, setSelGlyphs,
    selPair, setSelPair, inspector, setInspector, load, commit, undo, redo,
    canUndo: hist.past > 0, canRedo: hist.future > 0, lastLabel: hist.label, saved, toast, toasts, byId, byCp, close,
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
