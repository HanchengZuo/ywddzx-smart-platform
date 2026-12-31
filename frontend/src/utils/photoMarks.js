import Konva from 'konva'

export const shapeTypes = {
  box: 'Rect', circle: 'Ellipse', arrow: 'Arrow', pen: 'Line', text: 'Text', mosaic: 'Image',
}

export function pixelate(base, result = document.createElement('canvas')) {
  const small = document.createElement('canvas')
  const block = Math.max(12, Math.round(Math.max(base.width, base.height) / 65))
  small.width = Math.max(1, Math.round(base.width / block))
  small.height = Math.max(1, Math.round(base.height / block))
  small.getContext('2d').drawImage(base, 0, 0, small.width, small.height)
  if (result.width !== base.width) result.width = base.width
  if (result.height !== base.height) result.height = base.height
  const ctx = result.getContext('2d')
  ctx.imageSmoothingEnabled = false
  ctx.drawImage(small, 0, 0, base.width, base.height)
  return result
}

export function markConfig(mark, mosaic, layout) {
  const { kind, x, y, width, height, color, weight, points, text, scaleX, scaleY, rotation, id } = mark
  const base = { x, y, scaleX, scaleY, rotation, id, perfectDrawEnabled: false }
  if (kind === 'mosaic') {
    const sx = layout ? mosaic.width / layout.width : 1
    const sy = layout ? mosaic.height / layout.height : 1
    return { ...base, width, height, image: mosaic, crop: { x: x * sx, y: y * sy, width: width * sx, height: height * sy } }
  }
  if (kind === 'text') {
    return { ...base, text, fontStyle: 'bold', fontFamily: 'sans-serif', fontSize: weight * 3 + 14,
      fill: color, stroke: '#111827', strokeWidth: 2, fillAfterStrokeEnabled: true, lineHeight: 1.2 }
  }
  const line = { ...base, stroke: color, strokeWidth: weight, lineCap: 'round', lineJoin: 'round' }
  if (kind === 'box') return { ...line, width, height, fill: 'transparent' }
  if (kind === 'circle') return { ...line, radiusX: width / 2, radiusY: height / 2, fill: 'transparent' }
  if (kind === 'pen') {
    // A round cap needs a nonzero segment to show the first touch, even for a tap.
    return { ...line, points: points.length === 2 ? [0, 0, 0.01, 0.01] : points, tension: 0.25 }
  }
  return { ...line, points, fill: color, pointerLength: weight * 3, pointerWidth: weight * 2.6 }
}

// Only render image-space shapes. The stage also contains viewport transforms,
// selection handles and crop guides which must never reach the submitted file.
export function drawMarks(canvas, marks) {
  const mosaic = marks.some(m => m.kind === 'mosaic') ? pixelate(canvas) : null
  const group = new Konva.Group()
  try {
    for (const mark of marks) group.add(new Konva[shapeTypes[mark.kind]](markConfig(mark, mosaic)))
    // Limit transient overlay memory on phones without lowering the exported resolution.
    const step = Math.max(1, Math.floor(2000000 / canvas.width))
    for (let y = 0; y < canvas.height; y += step) {
      const overlay = group.toCanvas({ x: 0, y, width: canvas.width, height: Math.min(step, canvas.height - y), pixelRatio: 1 })
      canvas.getContext('2d').drawImage(overlay, 0, y)
      overlay.width = 0
    }
  } finally {
    group.destroy()
    if (mosaic) mosaic.width = 0
  }
}
