const photoColumns = [
  { key: 'issue_photo', label: '问题照片' },
  { key: 'rectification_photo', label: '站点反馈整改照片' },
  { key: 'review_photo', label: '问题复核照片' },
]

// Never include hidden columns, other records or photos from another workflow step.
export function issuePhotoGallery(item, resolveImage, visible = () => true, reviewColumns = []) {
  if (!item) return []
  const columns = [...photoColumns, ...reviewColumns.filter((column) => column.photo)]
  return columns
    .filter(({ key }) => visible(key) && item[key])
    .map(({ key, label }) => ({ src: resolveImage(item[key]), alt: label }))
    .filter((image) => image.src)
}

export function rectificationPair(images) {
  const [before, after] = photoColumns.map(({ label }) => images.find(image => image.alt === label))
  return before?.src && after?.src ? [before, after] : null
}

export function screenshotGallery(shots, resolveUrl) {
  return shots.map((shot, i) => ({ src: resolveUrl(shot), alt: `反馈截图 ${i + 1}` }))
}

const scrollLocks = new WeakMap()
export function lockPhotoPreviewScroll(body) {
  let lock = scrollLocks.get(body)
  if (!lock) {
    lock = { count: 0, overflow: body.style.overflow }
    scrollLocks.set(body, lock)
  }
  lock.count += 1
  body.style.overflow = 'hidden'
  let released = false
  return () => {
    if (released) return
    released = true
    lock.count -= 1
    if (!lock.count) {
      body.style.overflow = lock.overflow
      scrollLocks.delete(body)
    }
  }
}
