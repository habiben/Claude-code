import type { Auto, Check, Glyph, MappingReport, Notice, Project, Summary } from './types'

async function json<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try { const b = await r.json(); msg = b.detail || b.error || msg } catch { /* ignore */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

export interface ImportResult { mode: string; glyphs: Glyph[]; notices: Notice[] }

export const api = {
  health: () => fetch('/api/health').then(r => json<{ ok: boolean; version: string; home: string }>(r)),
  importFiles: (files: File[]) => {
    const fd = new FormData()
    files.forEach(f => fd.append('files', f, (f as File & { webkitRelativePath?: string }).name))
    return fetch('/api/import', { method: 'POST', body: fd }).then(r => json<ImportResult>(r))
  },
  demo: () => fetch('/api/demo', { method: 'POST' }).then(r => json<ImportResult>(r)),
  process: (project: Project, regenerate: string, scope: string[] | null, signal?: AbortSignal) =>
    fetch('/api/process', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
      body: JSON.stringify({ project, regenerate, scope, font: true }),
    }).then(r => json<{ auto: Auto | null; summary: Summary | null; font: string | null; mapping: MappingReport; timing?: { process: number; compile: number } }>(r)),
  validate: (project: Project) =>
    fetch('/api/validate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ project }) })
      .then(r => json<{ ok: boolean; checks: Check[] }>(r)),
  export: async (project: Project, format: string) => {
    const r = await fetch('/api/export', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project, format, includeProject: true }),
    })
    if (!r.ok) {
      const b = await r.json().catch(() => ({}))
      throw Object.assign(new Error(b.error || b.detail || 'Export failed'), { report: b.report })
    }
    const name = /filename="([^"]+)"/.exec(r.headers.get('Content-Disposition') || '')?.[1] || 'font'
    return { blob: await r.blob(), name }
  },
  getAutosave: () => fetch('/api/autosave').then(r => json<{ project: Project | null; saved?: number }>(r)),
  putAutosave: (project: Project) =>
    fetch('/api/autosave', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ project }) }).then(r => json<{ ok: boolean }>(r)),
  clearAutosave: () => fetch('/api/autosave', { method: 'DELETE' }),
}

export function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
