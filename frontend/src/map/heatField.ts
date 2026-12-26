import type { Heatmap } from '../lib/api'
import { type HeatLayer, LEVEL_COLOR, toIntensity } from '../lib/risk'

/** Intensity, colour, opacity. Calm weather is a faint tint, so storms stand out. */
const STOPS: [number, string, number][] = [
  [0, '#bfe0d9', 0.3],
  [0.2, LEVEL_COLOR.low, 0.42],
  [0.36, LEVEL_COLOR.moderate, 0.66],
  [0.62, LEVEL_COLOR.high, 0.74],
  [0.86, LEVEL_COLOR.severe, 0.82],
  [1, LEVEL_COLOR.no_travel, 0.88],
]

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))

/** 256 colours as r, g, b, alpha. */
const RAMP = (() => {
  const ramp = new Uint8ClampedArray(256 * 4)
  for (let i = 0; i < 256; i++) {
    const value = i / 255
    const next = Math.max(1, STOPS.findIndex(([at]) => at >= value))
    const [from, fromColor, fromAlpha] = STOPS[next - 1]
    const [to, toColor, toAlpha] = STOPS[next]
    const t = (value - from) / (to - from)
    const a = rgb(fromColor)
    const b = rgb(toColor)
    for (let c = 0; c < 3; c++) ramp[i * 4 + c] = a[c] + (b[c] - a[c]) * t
    ramp[i * 4 + 3] = (fromAlpha + (toAlpha - fromAlpha) * t) * 255
  }
  return ramp
})()

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const unmercator = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90

const MAX_PIXELS = 48_000

/** Averages each pixel with its neighbours along rows, then columns, three times over. */
function blur(values: Float32Array, width: number, height: number, radius: number) {
  const pass = (from: Float32Array, lines: number, length: number, line: number, step: number) => {
    const out = new Float32Array(from.length)
    for (let l = 0; l < lines; l++) {
      const start = l * line
      let sum = 0
      for (let i = -radius; i < length; i++) {
        if (i + radius < length) sum += from[start + (i + radius) * step]
        if (i - radius - 1 >= 0) sum -= from[start + (i - radius - 1) * step]
        if (i >= 0) out[start + i * step] = sum / (radius * 2 + 1)
      }
    }
    return out
  }
  let result = values
  for (let i = 0; i < 3; i++) {
    result = pass(result, height, width, width, 1)
    result = pass(result, width, height, 1, width)
  }
  return result
}

/** Paints the forecast grid as one smooth image. Values are blended between neighbouring
    cells and between hours. All positions are worked out once, so a frame is just sums. */
export class HeatField {
  readonly canvas = document.createElement('canvas')
  /** Image corners for the map: top left, top right, bottom right, bottom left. */
  readonly corners: [[number, number], [number, number], [number, number], [number, number]]
  /** Highest value of each layer over all hours, to tell the user when there is nothing. */
  readonly peak: Record<HeatLayer, number>
  /** Whether any, or all, of the forecast is missing. Missing must never read as calm. */
  readonly missing: 'none' | 'some' | 'all'

  private readonly hours: number
  private readonly values: Record<HeatLayer, Float32Array>
  private readonly pixels: Uint32Array
  private readonly cells: Int32Array
  private readonly weights: Float32Array
  private readonly edge: Float32Array
  private readonly context: CanvasRenderingContext2D
  private readonly image: ImageData

  constructor({ cells, cell_size: size, times }: Heatmap) {
    const hours = times.length
    this.hours = hours
    const layers = ['risk', 'wind', 'rain', 'snow'] as const
    this.values = Object.fromEntries(
      layers.map((layer) => {
        const out = new Float32Array(cells.length * hours).fill(-1)
        cells.forEach((cell, c) => {
          const series = layer === 'risk' ? cell.intensity : cell[layer]
          series.forEach((value, h) => {
            if (value === null) return
            out[c * hours + h] = layer === 'risk' ? value : toIntensity(layer, value)
          })
        })
        return [layer, out]
      }),
    ) as Record<HeatLayer, Float32Array>
    this.peak = Object.fromEntries(
      layers.map((layer) => [layer, this.values[layer].reduce((a, b) => Math.max(a, b), 0)]),
    ) as Record<HeatLayer, number>

    const gaps = this.values.risk.reduce((count, value) => count + (value < 0 ? 1 : 0), 0)
    this.missing = !gaps ? 'none' : gaps < this.values.risk.length ? 'some' : 'all'

    // One empty cell on every side lets the edges fade out.
    const south = Math.min(...cells.map((cell) => cell.lat)) - size.lat
    const west = Math.min(...cells.map((cell) => cell.lon)) - size.lon
    const row = (lat: number) => Math.round((lat - south) / size.lat)
    const column = (lon: number) => Math.round((lon - west) / size.lon)
    const rows = Math.max(...cells.map((cell) => row(cell.lat))) + 2
    const columns = Math.max(...cells.map((cell) => column(cell.lon))) + 2
    const lookup = new Int32Array(rows * columns).fill(-1)
    cells.forEach((cell, c) => (lookup[row(cell.lat) * columns + column(cell.lon)] = c))

    const north = south + (rows - 1) * size.lat
    const east = west + (columns - 1) * size.lon
    this.corners = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ]

    const scale = Math.min(12, Math.sqrt(MAX_PIXELS / (rows * columns)))
    const width = Math.max(2, Math.round((columns - 1) * scale))
    const height = Math.max(2, Math.round((rows - 1) * scale))
    this.canvas.width = width
    this.canvas.height = height
    this.context = this.canvas.getContext('2d')!
    this.image = this.context.createImageData(width, height)

    const pixels: number[] = []
    const corners: number[] = []
    const weights: number[] = []
    const edge: number[] = []
    const top = mercator(north)
    const bottom = mercator(south)
    const ease = (t: number) => t * t * (3 - 2 * t)
    for (let y = 0; y < height; y++) {
      // The map stretches images in its own projection, so rows follow that, not latitude.
      const lat = unmercator(top + ((bottom - top) * (y + 0.5)) / height)
      const gy = (lat - south) / size.lat
      const y0 = Math.min(Math.floor(gy), rows - 2)
      const ty = gy - y0
      for (let x = 0; x < width; x++) {
        const gx = ((x + 0.5) / width) * (columns - 1)
        const x0 = Math.min(Math.floor(gx), columns - 2)
        const tx = gx - x0
        const at = y0 * columns + x0
        const four = [lookup[at], lookup[at + 1], lookup[at + columns], lookup[at + columns + 1]]
        const share = [(1 - tx) * (1 - ty), tx * (1 - ty), (1 - tx) * ty, tx * ty]
        const covered = four.reduce((sum, cell, i) => sum + (cell < 0 ? 0 : share[i]), 0)
        if (covered < 0.02) continue
        pixels.push(y * width + x)
        corners.push(...four)
        weights.push(...share)
        edge.push(covered)
      }
    }
    // Round off the square outline once, so the field reads as weather and not as tiles.
    const mask = new Float32Array(width * height)
    pixels.forEach((pixel, i) => (mask[pixel] = edge[i]))
    const soft = blur(mask, width, height, Math.max(1, Math.round(scale * 0.45)))
    pixels.forEach((pixel, i) => (edge[i] = ease(Math.min(1, Math.max(0, (soft[pixel] - 0.3) / 0.6)))))
    this.pixels = Uint32Array.from(pixels)
    this.cells = Int32Array.from(corners)
    this.weights = Float32Array.from(weights)
    this.edge = Float32Array.from(edge)
  }

  draw(hour: number, layer: HeatLayer) {
    const { hours, pixels, cells, weights, edge, image } = this
    const values = this.values[layer]
    const from = Math.min(Math.floor(hour), hours - 1)
    const to = Math.min(from + 1, hours - 1)
    const t = hour - from
    const data = image.data
    // No rain or snow at all should look like nothing, not like calm weather.
    const hideZero = layer === 'rain' || layer === 'snow'

    for (let p = 0; p < pixels.length; p++) {
      let sum = 0
      let total = 0
      for (let i = p * 4; i < p * 4 + 4; i++) {
        const cell = cells[i]
        if (cell < 0) continue
        const a = values[cell * hours + from]
        const b = values[cell * hours + to]
        if (a < 0 || b < 0) continue
        sum += (a + (b - a) * t) * weights[i]
        total += weights[i]
      }
      const out = pixels[p] * 4
      if (!total) {
        data[out + 3] = 0
        continue
      }
      const value = sum / total
      const color = Math.min(255, (value * 255) | 0) * 4
      data[out] = RAMP[color]
      data[out + 1] = RAMP[color + 1]
      data[out + 2] = RAMP[color + 2]
      const strength = hideZero ? Math.min(1, value * 16) : 1
      data[out + 3] = RAMP[color + 3] * edge[p] * strength
    }
    this.context.putImageData(image, 0, 0)
  }
}
