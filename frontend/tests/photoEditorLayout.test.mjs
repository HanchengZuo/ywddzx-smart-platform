import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import * as vue from 'vue'
import { previewLayout, reflowPhotos } from '../src/utils/photoLayout.js'
import { renderIssuePhotoComposition } from '../src/utils/imageComposer.js'
import { markConfig } from '../src/utils/photoMarks.js'

const photos = [[900, 600], [480, 720], [660, 700]].map(([width,height], id) => ({ id, img: { width,height } }))
const mask = { kind:'mosaic', photoId:0, x:100, y:120, width:80, height:40, scaleX:1, scaleY:1, rotation:0 }

test('nine-photo layout switches preserve mark positions and scale mosaic previews only', () => {
  const sources = Array.from({ length: 9 }, (_, id) => ({ id, img: { width: 1600, height: 1200 } }))
  const first = reflowPhotos(sources)
  const owner = first.items[8]
  first.marks.push({ ...mask, photoId: 8, x: owner.x + owner.w / 2, y: owner.y + owner.h / 2 })
  const next = reflowPhotos(sources, first, { variant: 1 })
  const last = next.items[8]
  const mark = next.marks[0]
  assert.notDeepEqual(next.items, first.items)
  assert.equal(mark.x, last.x + last.w / 2)
  assert.equal(mark.y, last.y + last.h / 2)
  const preview = previewLayout(next)
  assert.ok(preview.width * preview.height < 2510000)
  assert.equal(preview.items.reduce((sum, i) => sum + i.w * i.h, 0), preview.width * preview.height)
  const config = markConfig(mark, preview, next)
  assert.equal(config.width, mark.width)
  assert.equal(config.crop.width, mark.width * (preview.width / next.width))
  assert.equal(markConfig(mark, next).crop.width, mark.width)
})

test('pen publishes fresh points during drag, keeps taps and discards cancelled strokes', () => {
  const code = readFileSync(new URL('../src/components/usePhotoCanvas.js', import.meta.url), 'utf8')
  const setup = runInNewContext(code.replace(/^import .*$/gm, '').replace('export function', 'function') + '\nusePhotoCanvas', {
    ...vue, onMounted() {}, onBeforeUnmount() {}, document: { createElement: () => ({}) },
    renderIssuePhotoComposition() {}, markConfig, previewLayout,
  })
  const scope = vue.effectScope()
  const composition = reflowPhotos(photos.slice(0,1))
  const api = scope.run(() => setup({ photos, composition }))
  api.board.value = { getBoundingClientRect: () => ({ left: 0, top: 0 }), setPointerCapture() {} }
  api.stage.value = { getNode: () => ({ getIntersection() {} }) }
  Object.assign(api.size, { width: composition.width, height: composition.height })
  const pointer = (x, type) => ({ pointerId: 1, button: 0, clientX: x, clientY: 80, type })
  const points = () => api.shapes.value.at(-1).config.points
  try {
    api.setTool('pen')
    api.start(pointer(10))
    assert.ok(points().length === 4 && points()[2] > 0)
    api.move(pointer(20))
    const first = points()
    api.move(pointer(35))
    assert.notEqual(points(), first)
    assert.deepEqual([...first], [0,0,10,0])
    assert.deepEqual([...points()], [0,0,10,0,25,0])
    api.finish(pointer(40, 'pointerup'))
    assert.deepEqual([...points()], [0,0,10,0,25,0,30,0])
    api.start(pointer(60))
    api.finish(pointer(60, 'pointerup'))
    assert.equal(api.draft.value.marks.length, 2)
    api.start(pointer(90))
    api.move(pointer(100))
    api.finish(pointer(100, 'pointercancel'))
    assert.equal(api.shapes.value.length, 2)
    api.restore(-1)
    assert.equal(api.shapes.value.length, 1)
  } finally { scope.stop() }
})

test('quarter turns rotate the mask without modifying the input, and four turns restore it', () => {
  const list = photos.slice(0, 1)
  const original = reflowPhotos(list)
  original.marks.push({ ...mask })
  const first = reflowPhotos(list, original, { rotate:0 })
  assert.deepEqual([first.width,first.height], [600,900])
  assert.deepEqual(first.marks, [{ ...mask, x:440, y:100, width:40, height:80 }])
  let rotated = first
  for (let i = 0; i < 3; i++) rotated = reflowPhotos(list, rotated, { rotate:0 })
  assert.deepEqual(rotated, original)
  assert.deepEqual(original.marks, [mask])
})

test('rotate and swap use the complete tile, no gutter or editor outline on export', () => {
  for (const n of [1,2,3]) {
    const list = photos.slice(0,n)
    let layout = reflowPhotos(list)
    for (let step = 0; step < 5; step++) {
      layout = reflowPhotos(list, layout, { rotate:0, swap:[0,n-1] })
      let w, h, turns, area = 0, count = 0
      const ctx = {
        save() {}, restore() {}, clip() {}, beginPath() {},
        rect(_x,_y,width,height) { w = width; h = height; turns = 0 },
        translate() {}, rotate(angle) { turns = angle / (Math.PI / 2) },
        drawImage(_img,_x,_y,width,height) {
          count++
          assert.deepEqual([width,height], turns % 2 ? [h,w] : [w,h])
          area += width * height
        },
      }
      renderIssuePhotoComposition({ getContext: () => ctx }, list, layout)
      assert.equal(count,n)
      assert.equal(area,layout.width * layout.height)
    }
  }
})

test('edits remain with their photo after adding/removing tiles and never leak to a replacement', () => {
  const original = reflowPhotos(photos.slice(0,1))
  original.marks.push({ ...mask })
  const added = reflowPhotos(photos, original)
  assert.equal(added.marks.length,1)
  assert.equal(added.marks[0].photoId,0)
  assert.equal(reflowPhotos(photos.slice(1),added).marks.length,0)
  assert.equal(reflowPhotos(photos,added,{swap:[0,2]}).items[2].photoId,0)
})

test('preview and export use current mosaic area, arrow direction and text', () => {
  const pixels = {}
  const config = markConfig(mask,pixels)
  assert.equal(config.image,pixels)
  assert.deepEqual(config.crop, { x:100, y:120, width:80, height:40 })
  const arrow = markConfig({ kind:'arrow', points:[0,0,-70,20], weight:6, color:'red' })
  assert.deepEqual(arrow.points,[0,0,-70,20])
  assert.equal(arrow.fill,'red')
  const text = markConfig({ kind:'text', text:'过期商品', weight:6 })
  assert.equal(text.text,'过期商品')
})
