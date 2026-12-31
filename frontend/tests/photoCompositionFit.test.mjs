import test from 'node:test'
import assert from 'node:assert/strict'
import {
  createAutoIssuePhotoComposition, renderIssuePhotoComposition,
  exportIssuePhotoCompositionFile, photoBudget,
} from '../src/utils/imageComposer.js'
import { reflowPhotos } from '../src/utils/photoLayout.js'

function draws(photos, composition) {
  const result = []
  const ctx = new Proxy({
    drawImage: (...args) => result.push(args),
    fillRect: () => assert.fail('unexpected canvas background'),
    strokeRect: () => assert.fail('editor outline in output'),
  }, { get: (obj, key) => obj[key] ?? (() => {}) })
  renderIssuePhotoComposition({ getContext: () => ctx }, photos, composition)
  return result
}

function checkTiles(photos, composition) {
  const calls = draws(photos, composition)
  assert.equal(calls.length, photos.length)
  let area = 0
  for (const [index, [img,x,y,width,height]] of calls.entries()) {
    const item = composition.items[index]
    assert.equal(img, photos.find(p => p.id === item.photoId).img)
    assert.deepEqual([x,y,width,height], [item.x,item.y,item.w,item.h])
    assert.ok([x,y,width,height].every(Number.isInteger))
    assert.ok(x >= 0 && y >= 0 && width > 0 && height > 0)
    assert.ok(x + width <= composition.width && y + height <= composition.height)
    const ratio = img.width / img.height
    assert.ok(Math.min(Math.abs(width - height * ratio), Math.abs(height - width / ratio)) <= 1.5)
    for (const other of composition.items.slice(0, index)) {
      assert.ok(x >= other.x + other.w || y >= other.y + other.h ||
        x + width <= other.x || y + height <= other.y)
    }
    area += width * height
  }
  assert.equal(area, composition.width * composition.height)
}

test('one, two and three-photo layouts preserve all image edges without blank pixels', () => {
  for (const dimensions of [
    [[300,2400]], [[2400,200]], [[1200,800],[1600,900]],
    [[300,2400],[2400,200]], [[800,1200],[1600,900],[1000,1000]],
    [[1600,900],[1200,800],[2400,200]], [[600,1600],[900,1600],[800,1500]],
  ]) {
    const photos = dimensions.map(([width,height], id) => ({ id, img: { width,height } }))
    const composition = createAutoIssuePhotoComposition(photos)
    checkTiles(photos, composition)
    if (photos.length > 1) {
      const swapped = reflowPhotos(photos, composition, { swap: [0, photos.length - 1] })
      assert.equal(swapped.items.at(-1).photoId, 0)
      checkTiles(photos, swapped)
    }
  }
})

test('an unedited single photo reuses the prepared file without another JPEG encode', async () => {
  const photos = [{ id: 1, file: { name: 'prepared.jpg' }, img: { width: 301, height: 941 } }]
  const file = await exportIssuePhotoCompositionFile(photos, createAutoIssuePhotoComposition(photos))
  assert.equal(file, photos[0].file)
})

test('all variants for 2-9 pictures cover every pixel without cropping, overlapping or padding', () => {
  const sizes = [[1600,900],[900,1600],[1600,1200],[1300,1300],[540,2100],[1500,750],[820,1460],[900,1200],[1200,800]]
  for (let n = 2; n <= 9; n++) {
    const photos = sizes.slice(0,n).map(([width,height],id) => ({ id, img:{width,height} }))
    const first = reflowPhotos(photos)
    const budget = photoBudget(n)
    assert.ok(first.variants >= 2)
    for (let variant = 0; variant < first.variants; variant++) {
      const layout = reflowPhotos(photos, first, { variant })
      assert.equal(layout.items.length, n)
      assert.deepEqual(layout.items.map(i => i.photoId), photos.map(p => p.id))
      assert.ok(layout.width <= budget.width && layout.height <= budget.height)
      checkTiles(photos, layout)
    }
  }
})

test('nine phone pictures keep legible resolution, with a bounded final file budget', () => {
  const photos = Array.from({length:9}, (_,id) => ({ id, img:{width:1600,height:1200} }))
  const layout = reflowPhotos(photos)
  assert.equal(layout.width, 3200)
  assert.ok(layout.items.every(i => i.w >= 1066 && i.h >= 800))
  assert.deepEqual([1,2,3,4,6,7,9].map(n => photoBudget(n).bytes/1024), [500,1024,1024,2048,2048,3072,3072])
  assert.throws(() => createAutoIssuePhotoComposition([...photos,photos[0]]), /最多支持/)
})

test('swapping keeps zoom, pan limits and annotation location with their source photo', () => {
  const photos = [[301,941], [1271,513], [701,775]].map(([width,height], id) => ({ id, img: { width,height } }))
  const layout = createAutoIssuePhotoComposition(photos)
  const first = layout.items[0]
  first.scale = 2
  layout.marks = [{ photoId: 0, kind: 'circle', x: first.x + first.w / 2, y: first.y + first.h / 2,
    width: 20, height: 20, rotation: 0, scaleX: 1, scaleY: 1 }]
  const swapped = reflowPhotos(photos, layout, { swap: [0, 2] })
  const moved = swapped.items[2]
  assert.equal(moved.photoId, 0)
  assert.equal(swapped.marks[0].x, moved.x + moved.w / 2)
  assert.equal(swapped.marks[0].y, moved.y + moved.h / 2)
  Object.assign(moved, { offsetX: 9999, offsetY: -9999 })
  const [,x,y,w,h] = draws(photos, swapped)[2]
  assert.deepEqual([x,y,w,h], [moved.x, moved.y - moved.h, moved.w * 2, moved.h * 2])
})
test('explicit zoom can crop, while old compositions retain cover semantics', () => {
  const photos = [{ id: 1, img: { width: 1600, height: 900 } }]
  const layout = { width: 500, height: 500, items: [{ photoId: 1,x: 0,y: 0,w: 500,h: 500,scale: 1 }] }
  assert.ok(draws(photos, layout)[0][3] > 500)
  layout.items[0].fit = 'contain'
  assert.equal(draws(photos, layout)[0][3], 500)
  layout.items[0].scale = 2
  assert.equal(draws(photos, layout)[0][3], 1000)
})
