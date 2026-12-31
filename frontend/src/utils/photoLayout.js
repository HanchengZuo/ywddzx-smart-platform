import { createAutoIssuePhotoComposition } from './imageComposer.js'

// The editor only needs a screen-sized bitmap; mark and export coordinates stay full-sized.
export function previewLayout(layout) {
  const factor = Math.min(1, Math.sqrt(2500000 / (layout.width * layout.height)))
  if (factor === 1) return layout
  const edge = value => Math.round(value * factor)
  return {
    width: edge(layout.width), height: edge(layout.height),
    items: layout.items.map(i => ({
      ...i, x: edge(i.x), y: edge(i.y),
      w: edge(i.x + i.w) - edge(i.x), h: edge(i.y + i.h) - edge(i.y),
      offsetX: i.offsetX * factor, offsetY: i.offsetY * factor,
    })),
  }
}

// Mark coordinates are in final image pixels, not CSS pixels. Reflow the same
// point in the source photo when its tile moves, rotates or changes crop.
export function followTile(mark, before, after) {
  const rotated = (after.turns || 0) !== (before.turns || 0)
  const factor = after.w / (rotated ? before.h : before.w) * after.scale / before.scale
  const dx = mark.x - before.x - before.w / 2 - before.offsetX
  const dy = mark.y - before.y - before.h / 2 - before.offsetY
  mark.x = after.x + after.w / 2 + after.offsetX + (rotated ? -dy : dx) * factor
  mark.y = after.y + after.h / 2 + after.offsetY + (rotated ? dx : dy) * factor
  if (mark.kind === 'mosaic') {
    const { width, height } = mark
    mark.width = (rotated ? height : width) * factor
    mark.height = (rotated ? width : height) * factor
    if (rotated) mark.x -= mark.width
  } else {
    mark.scaleX *= factor
    mark.scaleY *= factor
    if (rotated) mark.rotation += 90
  }
}

export function reflowPhotos(photos, previous, { swap, rotate, variant = 0 } = {}) {
  const old = previous?.items || []
  const order = old.map(i => i.photoId).filter(id => photos.some(p => p.id === id))
  for (const photo of photos) if (!order.includes(photo.id)) order.push(photo.id)
  if (swap) {
    const [a, b] = swap.map(id => order.indexOf(id))
    if (a >= 0 && b >= 0) [order[a], order[b]] = [order[b], order[a]]
  }
  const tiles = order.map(id => {
    const { img, sourceCount } = photos.find(p => p.id === id)
    const before = old.find(i => i.photoId === id)
    const turns = ((before?.turns || 0) + Number(rotate === id)) % 4
    return { id, before, turns, sourceCount, img: turns % 2 ? { width: img.height, height: img.width } : img }
  })
  const result = createAutoIssuePhotoComposition(tiles, variant)
  result.marks = []
  for (const item of result.items) {
    const { before, turns } = tiles.find(t => t.id === item.photoId)
    item.turns = turns
    if (!before) continue
    const turn = item.photoId === rotate
    item.scale = before.scale
    item.offsetX = item.w * (turn ? -before.offsetY / before.h : before.offsetX / before.w)
    item.offsetY = item.h * (turn ? before.offsetX / before.w : before.offsetY / before.h)
  }
  for (const mark of previous?.marks || []) {
    const item = result.items.find(i => i.photoId === mark.photoId)
    if (!item) continue
    const next = { ...mark }
    followTile(next, old.find(i => i.photoId === mark.photoId), item)
    result.marks.push(next)
  }
  return result
}
