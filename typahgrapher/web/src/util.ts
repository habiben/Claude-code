export function dBounds(d: string): [number, number, number, number] | null {
  const nums = d.match(/-?\d*\.?\d+(?:e-?\d+)?/gi)
  if (!nums || nums.length < 2) return null
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
  for (let i = 0; i + 1 < nums.length; i += 2) {
    const x = +nums[i], y = +nums[i + 1]
    if (x < x0) x0 = x; if (x > x1) x1 = x
    if (y < y0) y0 = y; if (y > y1) y1 = y
  }
  return [x0, y0, x1, y1]
}

export function ago(t: number | null) {
  if (!t) return 'not saved'
  const s = Math.round((Date.now() - t) / 1000)
  if (s < 5) return 'saved just now'
  if (s < 60) return `saved ${s}s ago`
  return `saved ${Math.round(s / 60)} min ago`
}
