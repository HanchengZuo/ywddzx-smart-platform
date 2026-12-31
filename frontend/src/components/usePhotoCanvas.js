import { computed, markRaw, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { clampCompositionItemOffset, createAutoIssuePhotoComposition, renderIssuePhotoComposition } from '@/utils/imageComposer'
import { followTile, previewLayout, reflowPhotos } from '@/utils/photoLayout'
import { markConfig, pixelate } from '@/utils/photoMarks'

const clamp = (n, low, high) => Math.min(high, Math.max(low, n))
const clone = value => JSON.parse(JSON.stringify(value))
const distance = (a, b) => Math.hypot(b.x - a.x, b.y - a.y)
const center = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 })

export function usePhotoCanvas(props) {
  const draft = ref(clone(props.composition))
  draft.value.marks ||= []
  const board = ref(null), stage = ref(null), transformer = ref(null)
  const selected = ref(''), activeId = ref(draft.value.items[0].photoId)
  const tool = ref('select'), color = ref('#ef3546'), weight = ref(7)
  const tile = computed(() => draft.value.items.find(i => i.photoId === activeId.value))
  const mark = computed(() => draft.value.marks.find(m => m.id === selected.value))
  const textPoint = ref(null), textValue = ref('')
  const drawing = ref(null), swapSource = ref(null), swapTarget = ref(null)
  const transforming = ref(false), gesture = shallowRef(null)
  const busy = computed(() => !!gesture.value || transforming.value)
  const history = [JSON.stringify(draft.value)]
  const cursor = ref(0), canRedo = ref(false)
  const canUndo = computed(() => cursor.value > 0)

  function commit() {
    const snapshot = JSON.stringify(draft.value)
    if (snapshot === history[cursor.value]) return
    history.splice(cursor.value + 1, Infinity, snapshot)
    if (history.length > 36) history.shift()
    cursor.value = history.length - 1
    canRedo.value = false
  }

  function setTool(key) {
    selected.value = ''
    swapSource.value = swapTarget.value = textPoint.value = null
    tool.value = key
  }
  function select(id) {
    setTool('select')
    selected.value = id
    if (!mark.value) return
    activeId.value = mark.value.photoId
    color.value = mark.value.color
    weight.value = mark.value.weight
  }
  function restore(delta) {
    if (busy.value || !history[cursor.value + delta]) return
    cursor.value += delta
    canRedo.value = cursor.value < history.length - 1
    draft.value = JSON.parse(history[cursor.value])
    setTool('select')
    fit()
  }
  function reset() {
    draft.value = { ...createAutoIssuePhotoComposition(props.photos), marks: [] }
    activeId.value = draft.value.items[0].photoId
    setTool('select')
    fit()
    commit()
  }
  function removeMark() {
    if (!mark.value) return
    draft.value.marks = draft.value.marks.filter(m => m.id !== selected.value)
    select('')
    commit()
  }
  function style(key, value, done = true) {
    if (key === 'weight') weight.value = value
    else color.value = value
    if (mark.value) mark.value[key] = value
    if (done) commit()
  }
  function rotate() {
    draft.value = reflowPhotos(props.photos, draft.value, { rotate: activeId.value })
    setTool('select')
    fit()
    commit()
  }
  function cycleLayout() {
    draft.value = reflowPhotos(props.photos, draft.value, { variant: (draft.value.variant || 0) + 1 })
    setTool('select')
    fit()
    commit()
  }
  function swap(a, b) {
    if (a === b || b == null) return
    draft.value = reflowPhotos(props.photos, draft.value, { swap: [a, b] })
    swapSource.value = swapTarget.value = null
    activeId.value = a
    fit()
    commit()
  }
  function choosePhoto(id) {
    if (tool.value === 'swap') {
      if (swapSource.value == null) swapSource.value = id
      else if (swapSource.value === id) swapSource.value = null
      else swap(swapSource.value, id)
    } else setTool('crop')
    activeId.value = id
  }

  const size = reactive({ width: 1, height: 1 })
  const zoom = ref(1), pan = reactive({ x: 0, y: 0 })
  const ratio = computed(() => zoom.value * Math.min(size.width / draft.value.width, size.height / draft.value.height))
  const view = computed(() => ({
    x: (size.width - draft.value.width * ratio.value) / 2 + pan.x,
    y: (size.height - draft.value.height * ratio.value) / 2 + pan.y,
    scaleX: ratio.value, scaleY: ratio.value,
    clipWidth: draft.value.width, clipHeight: draft.value.height,
  }))
  function fit() { zoom.value = 1; pan.x = pan.y = 0 }
  function moveView(z, focus, anchor) {
    zoom.value = clamp(z, 1, 6)
    for (const key of ['x', 'y']) {
      const dim = key === 'x' ? 'width' : 'height'
      const extra = (draft.value[dim] * ratio.value - size[dim]) / 2
      const offset = focus[key] - anchor[key] * ratio.value + extra
      pan[key] = extra > 0 ? clamp(offset, -extra, extra) : 0
    }
  }
  function imagePoint(p) {
    return { x: (p.x - view.value.x) / ratio.value, y: (p.y - view.value.y) / ratio.value }
  }
  function local(e) {
    const bounds = board.value.getBoundingClientRect()
    return { x: e.clientX - bounds.left, y: e.clientY - bounds.top }
  }
  function magnify(factor, e) {
    if (busy.value) return
    const point = e ? local(e) : { x: size.width / 2, y: size.height / 2 }
    moveView(zoom.value * factor, point, imagePoint(point))
  }
  let observer
  onMounted(() => {
    observer = new ResizeObserver(() => {
      size.width = Math.max(1, board.value.clientWidth)
      size.height = Math.max(1, board.value.clientHeight)
      fit()
    })
    observer.observe(board.value)
  })
  onBeforeUnmount(() => observer?.disconnect())

  // Reuse bounded preview buffers during crop gestures, especially on iOS.
  const pixels = document.createElement('canvas')
  const blocks = document.createElement('canvas')
  const background = computed(() => {
    renderIssuePhotoComposition(pixels, props.photos, previewLayout(draft.value))
    return { image: pixels, width: draft.value.width, height: draft.value.height, listening: false }
  })
  const mosaic = computed(() => pixelate(background.value.image, blocks))
  watch(background, () => stage.value?.getNode().batchDraw(), { flush: 'post' })
  onBeforeUnmount(() => { pixels.width = blocks.width = 0 })
  const shapes = computed(() => {
    const list = drawing.value ? [...draft.value.marks, drawing.value] : draft.value.marks
    return list.map(m => ({
      kind: m.kind,
      config: {
        ...markConfig(m, m.kind === 'mosaic' ? mosaic.value : null, draft.value),
        listening: tool.value === 'select', hitStrokeWidth: Math.max(m.weight, 16 / ratio.value),
      },
    }))
  })
  const guide = computed(() => {
    if (!['swap', 'crop'].includes(tool.value)) return null
    const i = draft.value.items.find(item => item.photoId === (swapTarget.value ?? swapSource.value)) || tile.value
    const pad = 1.5 / ratio.value
    return { x: i.x + pad, y: i.y + pad, width: i.w - pad * 2, height: i.h - pad * 2,
      stroke: '#31e2ce', strokeWidth: pad * 2, listening: false }
  })
  const transformConfig = computed(() => ({
    rotateEnabled: mark.value?.kind !== 'mosaic', flipEnabled: false,
    keepRatio: !['box', 'circle', 'mosaic'].includes(mark.value?.kind),
    anchorSize: 13, anchorCornerRadius: 7, anchorStrokeWidth: 2, anchorStroke: '#087b80',
    borderStroke: '#25daca', borderDash: [5, 3], padding: 4, rotateAnchorOffset: 27,
    boundBoxFunc: (prev, box) => Math.abs(box.width) < 5 || Math.abs(box.height) < 5 ? prev : box,
  }))
  watch([selected, draft], async () => {
    await nextTick()
    const node = selected.value && stage.value?.getNode().findOne('#' + selected.value)
    transformer.value?.getNode().nodes(node ? [node] : [])
  }, { flush: 'post' })

  function tileAt(p) {
    return draft.value.items.find(i => p.x >= i.x && p.x <= i.x + i.w && p.y >= i.y && p.y <= i.y + i.h)
  }
  function locate(m) {
    const node = stage.value.getNode().findOne('#' + m.id)
    if (!node) return
    const bounds = node.getClientRect({ relativeTo: node.getParent() })
    const owner = tileAt({ x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 })
    if (owner) m.photoId = owner.photoId
    activeId.value = m.photoId
  }
  function transformEnd() {
    transforming.value = false
    const m = mark.value
    const node = transformer.value.getNode().nodes()[0]
    if (!m || !node) return
    Object.assign(m, { x: node.x(), y: node.y(), scaleX: node.scaleX(), scaleY: node.scaleY(), rotation: node.rotation() })
    if (m.kind === 'mosaic') {
      m.width *= m.scaleX
      m.height *= m.scaleY
      m.scaleX = m.scaleY = 1
      node.scale({ x: 1, y: 1 })
    }
    nextTick(() => { locate(m); commit() })
  }

  function crop(scale, x = tile.value.offsetX, y = tile.value.offsetY) {
    const item = tile.value, before = { ...item }
    Object.assign(item, { scale, offsetX: x, offsetY: y })
    clampCompositionItemOffset(item, props.photos.find(p => p.id === item.photoId))
    for (const m of draft.value.marks) if (m.photoId === item.photoId) followTile(m, before, item)
  }

  let nextId = Date.now()
  function newMark(kind, p) {
    return { id: 'mark-' + nextId++, kind, x: p.x, y: p.y, photoId: activeId.value,
      color: color.value, weight: weight.value, rotation: 0, scaleX: 1, scaleY: 1 }
  }
  function editText(point) {
    textPoint.value = point || { x: mark.value.x, y: mark.value.y }
    textValue.value = mark.value?.text || ''
  }
  function finishText() {
    const text = textValue.value.trim()
    if (!text) return
    const m = mark.value || newMark('text', textPoint.value)
    m.text = text
    if (!mark.value) {
      const px = m.weight * 3 + 14
      m.y = clamp(m.y, 0, Math.max(0, draft.value.height - px * 1.2))
      m.x = clamp(m.x, 0, Math.max(0, draft.value.width - px * Array.from(text).length))
      const s = Math.min(1, draft.value.width / (px * Array.from(text).length))
      m.scaleX = m.scaleY = s
      draft.value.marks.push(m)
    }
    select(m.id)
    commit()
  }

  const pointers = new Map()
  function start(e) {
    if (e.button !== 0 || transforming.value || textPoint.value) return
    const screen = local(e)
    const target = stage.value.getNode().getIntersection(screen)
    if (target?.findAncestor('Transformer')) return
    board.value.setPointerCapture(e.pointerId)
    pointers.set(e.pointerId, screen)
    if (pointers.size === 2) {
      cancelGesture()
      const [a, b] = pointers.values()
      gesture.value = { type: 'pinch', distance: Math.max(1, distance(a, b)), zoom: zoom.value, anchor: imagePoint(center(a,b)) }
      return
    }
    if (pointers.size !== 1) return
    const p = imagePoint(screen)
    const item = tileAt(p)
    if (!item) return
    const origin = { start: p, screen, type: tool.value }
    activeId.value = item.photoId
    if (tool.value === 'select') {
      select(target?.id() || '')
      if (mark.value) Object.assign(origin, { type: 'move', before: { ...mark.value } })
    } else if (tool.value === 'crop') origin.before = { ...item }
    else if (tool.value !== 'swap' && tool.value !== 'text') {
      drawing.value = { ...newMark(tool.value, p), width: 0, height: 0, points: tool.value === 'pen' ? [0, 0] : [0, 0, 0, 0] }
    }
    gesture.value = origin
  }
  function move(e) {
    if (!pointers.has(e.pointerId)) return
    const g = gesture.value, screen = local(e)
    pointers.set(e.pointerId, screen)
    if (!g) return
    if (g.type === 'pinch') {
      const [a, b] = pointers.values()
      if (b) moveView(g.zoom * distance(a, b) / g.distance, center(a,b), g.anchor)
      return
    }
    if (g.type === 'select') return moveView(zoom.value, screen, g.start)
    const point = imagePoint(screen)
    const p = { x: clamp(point.x, 0, draft.value.width), y: clamp(point.y, 0, draft.value.height) }
    const dx = p.x - g.start.x, dy = p.y - g.start.y
    if (g.type === 'move') {
      mark.value.x = g.before.x + dx
      mark.value.y = g.before.y + dy
    } else if (g.type === 'crop') crop(g.before.scale, g.before.offsetX + dx, g.before.offsetY + dy)
    else if (g.type === 'swap') swapTarget.value = tileAt(p)?.photoId
    else if (drawing.value) {
      const m = drawing.value
      if (g.type === 'pen') {
        const points = m.points
        if (points.at(-2) === dx && points.at(-1) === dy) return
        // Vue Konva compares points by identity. Publish a new buffer without proxying every coordinate.
        m.points = markRaw(points.concat(dx, dy))
      } else if (g.type === 'arrow') m.points = [0, 0, dx, dy]
      else {
        m.width = Math.abs(dx)
        m.height = Math.abs(dy)
        m.x = Math.min(g.start.x, p.x) + (g.type === 'circle' ? m.width / 2 : 0)
        m.y = Math.min(g.start.y, p.y) + (g.type === 'circle' ? m.height / 2 : 0)
      }
    }
  }
  function cancelGesture() {
    const g = gesture.value
    if (g?.type === 'crop') crop(g.before.scale, g.before.offsetX, g.before.offsetY)
    if (g?.type === 'move') Object.assign(mark.value, g.before)
    gesture.value = drawing.value = swapTarget.value = null
  }
  function finish(e) {
    if (!pointers.has(e.pointerId)) return
    const g = gesture.value
    if (e.type === 'pointerup') move(e)
    pointers.delete(e.pointerId)
    if (!g) return
    if (e.type !== 'pointerup') return cancelGesture()
    gesture.value = null
    if (g.type === 'pinch') return
    if (g.type === 'text') return editText(g.start)
    if (g.type === 'swap') {
      const target = swapTarget.value
      swapTarget.value = null
      if (target != null && target !== activeId.value) swap(activeId.value, target)
      else choosePhoto(activeId.value)
      return
    }
    if (g.type === 'move') locate(mark.value)
    if (drawing.value) {
      const m = drawing.value
      drawing.value = null
      if (m.kind === 'arrow' && Math.hypot(m.points[2], m.points[3]) < 5) return
      if (m.kind !== 'pen' && m.kind !== 'arrow' && Math.min(m.width, m.height) < 3) return
      draft.value.marks.push(m)
      if (m.kind !== 'pen') select(m.id)
    }
    commit()
  }
  return { board, stage, transformer, draft, size, zoom, view, tool, color, weight, mark, tile, shapes,
    background, guide, transformConfig, transforming, busy, canUndo, canRedo, swapSource,
    textPoint, textValue, editText, finishText, setTool, choosePhoto, style, rotate, crop, reset, removeMark,
    restore, commit, fit, magnify, transformEnd, start, move, finish, cycleLayout }
}
