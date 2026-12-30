import { compressImageCanvas } from './imageUpload.js'

export const DEFAULT_ANNOTATION_LINE_WIDTH = 6

export const createPhotoAnnotation = (shape, start, end, width, height, lineWidth = DEFAULT_ANNOTATION_LINE_WIDTH) => {
  const stroke = clamp(Number(lineWidth) || DEFAULT_ANNOTATION_LINE_WIDTH, 2, 16)
  const point = p => ({ x: clamp(p.x, stroke / 2, width - stroke / 2), y: clamp(p.y, stroke / 2, height - stroke / 2) })
  const a = point(start), b = point(end)
  const common = { color: '#ef4444', lineWidth: stroke }
  if (shape === 'rectangle') {
    return { ...common, type: 'rectangle', x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(b.x - a.x), h: Math.abs(b.y - a.y) }
  }
  return { ...common, type: 'circle', x: a.x, y: a.y,
    r: Math.min(Math.hypot(b.x - a.x, b.y - a.y), a.x - stroke / 2, width - a.x - stroke / 2, a.y - stroke / 2, height - a.y - stroke / 2) }
}

const clamp = (value, min, max) => Math.min(max, Math.max(min, value))

// Side-by-side children share a height. Stacked children share a width.
// Compute the whole aspect ratio before choosing a canvas, rather than fitting
// photos into a fixed template that would leave gutters or crop evidence.
const join = (across, children) => ({
  across,
  children,
  ratio: across
    ? children.reduce((sum, child) => sum + child.ratio, 0)
    : 1 / children.reduce((sum, child) => sum + 1 / child.ratio, 0),
})

function chooseLayout(photos) {
  const tiles = photos.map(photo => ({ photo, ratio: photo.img.width / photo.img.height }))
  if (tiles.length === 1) return tiles[0]
  const candidates = [join(true, tiles), join(false, tiles)]
  if (tiles.length === 3) {
    const [a, b, c] = tiles
    for (const across of [true, false]) {
      candidates.push(join(across, [a, join(!across, [b, c])]))
      candidates.push(join(across, [join(!across, [a, b]), c]))
    }
  }
  // Prefer a compact result in either orientation, keeping the chosen photo order.
  return candidates.sort((a, b) => Math.abs(Math.log(a.ratio)) - Math.abs(Math.log(b.ratio)))[0]
}

function placeTiles(node, x, y, w, h, items) {
  if (node.photo) {
    items.push({ photoId: node.photo.id, x, y, w, h, fit: 'tile', scale: 1, offsetX: 0, offsetY: 0 })
    return
  }
  const { across, children, ratio } = node
  const length = across ? w : h
  let offset = 0
  let fraction = 0
  children.forEach((child, index) => {
    fraction += across ? child.ratio / ratio : ratio / child.ratio
    // Round shared boundaries once so there is no uncovered row or column.
    const remaining = children.length - index - 1
    const end = remaining ? clamp(Math.round(length * fraction), offset + 1, length - remaining) : length
    if (across) placeTiles(child, x + offset, y, end - offset, h, items)
    else placeTiles(child, x, y + offset, w, end - offset, items)
    offset = end
  })
}

export const createAutoIssuePhotoComposition = (photos = []) => {
  const list = photos.slice(0, 3)
  if (!list.length) return { width: 1200, height: 800, items: [], circles: [] }
  const layout = chooseLayout(list)
  const widthLimit = list.length === 1 ? Math.min(1600, list[0].img.width) : 1600
  const exactWidth = Math.min(widthLimit, 3200 * layout.ratio)
  const width = Math.max(list.length, Math.round(exactWidth))
  const height = Math.max(list.length, Math.round(exactWidth / layout.ratio))
  const items = []
  placeTiles(layout, 0, 0, width, height, items)
  return { width, height, items, circles: [] }
}

// Only legacy compositions have fixed contain/cover frames.
function renderedSize(item, photo) {
  const zoom = clamp(Number(item.scale || 1), 1, 3)
  if (item.fit === 'tile') return { width: item.w * zoom, height: item.h * zoom }
  const fit = item.fit === 'contain' ? Math.min : Math.max
  const scale = fit(item.w / photo.img.width, item.h / photo.img.height) * zoom
  return { width: photo.img.width * scale, height: photo.img.height * scale }
}

export const clampCompositionItemOffset = (item, photo) => {
  if (!item || !photo?.img) return item
  const { width: renderedWidth, height: renderedHeight } = renderedSize(item, photo)
  const maxOffsetX = Math.max(0, (renderedWidth - item.w) / 2)
  const maxOffsetY = Math.max(0, (renderedHeight - item.h) / 2)
  item.offsetX = clamp(Number(item.offsetX || 0), -maxOffsetX, maxOffsetX)
  item.offsetY = clamp(Number(item.offsetY || 0), -maxOffsetY, maxOffsetY)
  item.scale = clamp(Number(item.scale || 1), 1, 3)
  return item
}

export const renderIssuePhotoComposition = (canvas, photos = [], composition) => {
  if (!canvas || !composition) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  if (canvas.width !== composition.width) canvas.width = composition.width
  if (canvas.height !== composition.height) canvas.height = composition.height
  const photoMap = new Map(photos.map((photo) => [photo.id, photo]))

  ctx.save()

  ;(composition.items || []).forEach((rawItem) => {
    const photo = photoMap.get(rawItem.photoId)
    const item = clampCompositionItemOffset(rawItem, photo)

    ctx.save()
    ctx.beginPath()
    ctx.rect(item.x, item.y, item.w, item.h)
    ctx.clip()

    if (photo?.img) {
      const { width: drawWidth, height: drawHeight } = renderedSize(item, photo)
      const drawX = item.x + item.w / 2 - drawWidth / 2 + item.offsetX
      const drawY = item.y + item.h / 2 - drawHeight / 2 + item.offsetY
      if (item.turns) {
        ctx.translate(drawX + drawWidth / 2, drawY + drawHeight / 2)
        ctx.rotate(item.turns * Math.PI / 2)
        const w = item.turns % 2 ? drawHeight : drawWidth
        const h = item.turns % 2 ? drawWidth : drawHeight
        ctx.drawImage(photo.img, -w / 2, -h / 2, w, h)
      } else ctx.drawImage(photo.img, drawX, drawY, drawWidth, drawHeight)
    }
    ctx.restore()
  })

  const annotations = [...(composition.circles || []), ...(composition.annotations || [])]
  annotations.forEach((annotation) => {
    if (!annotation) return
    const rectangle = annotation.type === 'rectangle'
    if (rectangle ? !(annotation.w > 2 && annotation.h > 2) : !(annotation.r > 2)) return
    ctx.save()
    ctx.strokeStyle = annotation.color || '#ef4444'
    ctx.lineWidth = annotation.lineWidth || DEFAULT_ANNOTATION_LINE_WIDTH
    ctx.beginPath()
    if (rectangle) ctx.rect(annotation.x, annotation.y, annotation.w, annotation.h)
    else ctx.arc(annotation.x, annotation.y, annotation.r, 0, Math.PI * 2)
    ctx.stroke()
    ctx.restore()
  })

  ctx.restore()
}

export const exportIssuePhotoCompositionFile = async (photos, composition, filename = 'issue-photo-composite.jpg') => {
  const first = composition.items[0]
  if (photos.length === 1 && photos[0].file && first?.fit === 'tile' && first.scale === 1 && !first.turns
      && !composition.marks?.length
      && !composition.circles?.length && !composition.annotations?.length) {
    return photos[0].file
  }
  const canvas = document.createElement('canvas')
  if (!canvas.getContext('2d') || composition.items.some(i => !photos.some(p => p.id === i.photoId && p.img))) {
    throw new Error('照片读取失败，请重新选择。')
  }
  renderIssuePhotoComposition(canvas, photos, composition)
  if (composition.marks?.length) {
    const { drawMarks } = await import('./photoMarks.js')
    drawMarks(canvas, composition.marks)
  }
  return compressImageCanvas(canvas, filename)
}
