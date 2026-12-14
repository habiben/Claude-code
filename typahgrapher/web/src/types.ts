export type Level = 'error' | 'warning' | 'info'
export interface Notice { level: Level; code?: string; message: string }

export interface Glyph {
  id: string
  codepoint: number | null
  mapConfidence: 'exact' | 'likely' | 'none' | 'manual'
  mapReason: string
  source: { name: string; file: string }
  d: string
  frame: string
  artboard?: number[] | null
  warnings: Notice[]
  adjust: { scale: number; dy: number }
  include: boolean
}

export interface GlyphOverride {
  lsb?: number | null
  rsb?: number | null
  advance?: number | null
  linkLeft?: string | null
  linkRight?: string | null
}

export interface Project {
  format: 'typahgrapher-project'
  version: number
  id: string
  name: string
  created: number
  meta: {
    family: string; style: string; weightClass: number; designer: string; copyright: string
    version: string; italicAngle: number; manufacturer: string; license: string
  }
  import: { mode: string | null; notices: Notice[] }
  glyphs: Glyph[]
  settings: {
    upm: number
    capHeight: number | null
    spacing: { preset: 'text' | 'display'; amount: number; wordSpace: number | null; figures: 'proportional' | 'tabular'; linkAccents: boolean }
    kerning: { enabled: boolean; strength: number; minClearance: number | null }
    metrics: Partial<Record<MetricKey, number | null>>
  }
  overrides: {
    glyphs: Record<string, GlyphOverride>
    pairs: Record<string, { value?: number; exclude?: boolean }>
    classPairs: Record<string, number>
    classes: Record<string, { left?: string | null; right?: string | null }>
  }
  auto: Auto | null
}

export type MetricKey = 'ascender' | 'descender' | 'lineGap' | 'capHeight' | 'xHeight' | 'winAscent' | 'winDescent'

export interface Placement {
  scale: number; basis: string; estimated: number; needsCalibration: boolean
  glyphs: Record<string, { baseline: number; confidence: 'measured' | 'estimated'; notes: string[]; caseSuspect?: boolean }>
}

export interface Auto {
  hash: string
  placement: Placement
  metrics: Metrics
  targets: Record<string, number | string>
  glyphs: Record<string, { lsb: number; rsb: number; zone?: string | null; uncertain?: boolean }>
  pairs: Record<string, number>
  flags: Record<string, string[]>
  classes: { left: Record<string, string[]>; right: Record<string, string[]> }
  space: number
}

export interface Metrics {
  unitsPerEm: number; capHeight: number; xHeight: number; figureHeight: number
  ascender: number; descender: number; lineGap: number; yMax: number; yMin: number
  winAscent?: number; winDescent?: number
}

export type Src = 'auto' | 'manual' | 'linked' | 'tabular'
export interface GlyphSummary {
  lsb: number; rsb: number; adv: number; width: number; name: string
  bbox: number[]; d: string; src: { lsb: Src; rsb: Src }
}

export interface Summary {
  metrics: Metrics & { winAscent: number; winDescent: number }
  space: number
  warnings: Notice[]
  glyphs: Record<string, GlyphSummary>
  pairs: Record<string, number>
  pairSource: Record<string, 'auto' | 'manual' | 'class' | 'excluded'>
  classes: { left: Record<string, string[]>; right: Record<string, string[]> }
  leftOf: Record<string, string>
  rightOf: Record<string, string>
  classPairCount: number
  exceptionCount: number
}

export interface MappingReport {
  unmapped: string[]; ambiguous: string[]; duplicates: Record<string, string[]>
  groups: { title: string; total: number; present: number; missing: string[] }[]
  missingEssential: string[]
}

export interface Check { name: string; ok: boolean; detail: string }

export type View = 'import' | 'map' | 'calibrate' | 'preview' | 'glyphs' | 'review'
