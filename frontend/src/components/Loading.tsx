import { useEffect, useRef } from 'react'

const RAMP = ' .:+xo%#@'
const CELL_WIDTH = 9
const CELL_HEIGHT = 12

/** Hills made of characters rolling past, while a truck keeps to the road. */
function Loading({ text }: { text: string }) {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const node = canvas.current!
    const context = node.getContext('2d')!
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const width = node.clientWidth
    const height = node.clientHeight
    const scale = Math.min(devicePixelRatio, 2)
    node.width = width * scale
    node.height = height * scale
    const columns = Math.ceil(width / CELL_WIDTH)
    const rows = Math.floor(height / CELL_HEIGHT)
    let frame = 0

    const hill = (x: number) =>
      0.5 + 0.2 * Math.sin(x * 0.13) + 0.13 * Math.sin(x * 0.31 + 2) + 0.06 * Math.sin(x * 0.7)

    const paint = (now: number) => {
      const shift = now / 260
      context.setTransform(scale, 0, 0, scale, 0, 0)
      context.clearRect(0, 0, width, height)
      context.font = '500 11px ui-monospace, Consolas, monospace'
      for (let column = 0; column <= columns; column++) {
        const world = column + Math.floor(shift)
        const x = (column - (shift % 1)) * CELL_WIDTH
        const top = hill(world)
        for (let row = 0; row < rows; row++) {
          const depth = 1 - row / rows
          if (depth > top) continue
          const density = Math.min(1, (top - depth) * 1.6 + 0.12)
          const ember = Math.max(0, 1 - (top - depth) * 5)
          context.fillStyle = `rgb(${70 + ember * 185} ${78 + ember * 30} ${98 - ember * 50} / ${0.25 + density * 0.45})`
          context.fillText(RAMP[Math.ceil(density * (RAMP.length - 1))], x, (row + 1) * CELL_HEIGHT)
        }
      }
      const road = width * 0.5
      const y = (1 - hill(road / CELL_WIDTH + shift)) * rows * CELL_HEIGHT
      context.beginPath()
      context.arc(road, y - 3, 6, 0, Math.PI * 2)
      context.fillStyle = '#ff5716'
      context.fill()
      context.lineWidth = 3
      context.strokeStyle = '#fff'
      context.stroke()
      if (!still) frame = requestAnimationFrame(paint)
    }
    frame = requestAnimationFrame(paint)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <div className="loading" role="status">
      <canvas ref={canvas} aria-hidden="true" />
      <p>{text}</p>
      <span>Finding truck routes and matching each mile to its forecast. Long trips can take up to a minute.</span>
    </div>
  )
}

export default Loading
