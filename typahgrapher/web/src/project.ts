import type { Glyph, Project } from './types'

export function newProject(name = 'Untitled', glyphs: Glyph[] = [], mode: string | null = null): Project {
  return {
    format: 'typahgrapher-project', version: 1,
    id: 'p' + Math.random().toString(16).slice(2, 10),
    name, created: Math.floor(Date.now() / 1000),
    meta: { family: name === 'Untitled' ? 'Untitled Sans' : name, style: 'Regular', weightClass: 400, designer: '',
      copyright: '', version: '1.000', italicAngle: 0, manufacturer: '', license: '' },
    import: { mode, notices: [] },
    glyphs,
    settings: {
      upm: 1000, capHeight: null,
      spacing: { preset: 'text', amount: 0, wordSpace: null, figures: 'proportional', linkAccents: true },
      kerning: { enabled: true, strength: 100, minClearance: null },
      metrics: {},
    },
    overrides: { glyphs: {}, pairs: {}, classPairs: {}, classes: {} },
    auto: null,
  }
}

export function isProject(x: unknown): x is Project {
  return !!x && typeof x === 'object' && (x as Project).format === 'typahgrapher-project' && Array.isArray((x as Project).glyphs)
}

export const pairKey = (a: string, b: string) => `${a} ${b}`

export const SAMPLES = {
  en: {
    headline: 'Typography is what language looks like',
    paragraph: 'Good spacing is invisible. The reader never notices the rhythm of black and white, only that the words feel calm and even. AVOID awkward gaps: Today, Yesterday, WAVE, LT, To, Ta, Te, Ty.',
  },
  sv: {
    headline: 'Åsa åker över ån till Öland',
    paragraph: 'Typografi är konsten att arrangera text så att den blir läsbar och vacker. Räksmörgås, ölkällare och åtta små öar i skärgården. ÅTTA ÄLGAR ÖVER ÄNGEN. Tänk på avstånden mellan Å, Ä och Ö.',
  },
}

export const DIFFICULT = ['AV', 'VA', 'AW', 'WA', 'AT', 'TA', 'AY', 'YA', 'To', 'Ta', 'Te', 'Ty', 'Tr', 'Tu', 'Yo', 'Ya', 'Ye', 'Vo', 'Va', 'Wa', 'We', 'Wo',
  'LT', 'LV', 'LW', 'LY', 'L’', 'P.', 'P,', 'F.', 'F,', 'T.', 'T,', 'V.', 'Y.', 'r.', 'r,', 'y.', 'v.', 'f.', '“A', 'A”', '’s', 'Å’', 'Ty', 'Tö', 'Tå', 'Vå', 'Yö', 'ÅV', 'ÄT', '(j', 'f)', 'ff', 'fj', '11', '17', '74']
