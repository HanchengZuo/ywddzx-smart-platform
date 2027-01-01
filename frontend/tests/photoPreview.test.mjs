import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import { issuePhotoGallery, lockPhotoPreviewScroll, rectificationPair, screenshotGallery } from '../src/utils/photoPreview.js'

test('compare only before/after photos visible for the same issue, never review photos or feedback', () => {
  const row = { issue_photo: 'a', rectification_photo: 'b', review_photo: 'c' }
  const gallery = hidden => issuePhotoGallery(row, path => path, key => key !== hidden)
  assert.deepEqual(rectificationPair(gallery()).map(image => image.src), ['a', 'b'])
  assert.equal(rectificationPair(gallery('issue_photo')), null)
  assert.equal(rectificationPair(gallery('rectification_photo')), null)
  assert.equal(rectificationPair(screenshotGallery(['a', 'b'], path => path)), null)
})

test('only visible photo columns for a single issue enter the viewer', () => {
  const resolve = path => '/storage/' + path
  const row = {
    issue_photo: 'original.jpg',
    rectification_photo: 'station.jpg',
    review_photo: 'review.jpg',
    area_review_photo: 'area.jpg',
    area_review_note: 'not a photo',
  }
  const extras = [
    { key: 'area_review_photo', label: '片区复核照片', photo: true },
    { key: 'area_review_note', label: '片区复核说明' },
  ]
  assert.deepEqual(issuePhotoGallery(row, resolve, key => key !== 'review_photo', extras), [
    { src: '/storage/original.jpg', alt: '问题照片' },
    { src: '/storage/station.jpg', alt: '站点反馈整改照片' },
    { src: '/storage/area.jpg', alt: '片区复核照片' },
  ])
  assert.deepEqual(issuePhotoGallery(row, resolve).map(image => image.src),
    ['/storage/original.jpg', '/storage/station.jpg', '/storage/review.jpg'])
  assert.deepEqual(issuePhotoGallery({ review_photo: null }, resolve), [])
  assert.deepEqual(issuePhotoGallery(null, resolve), [])
})

test('feedback screenshot order and localized labels survive upload and preview', () => {
  const shots = [{ url: 'blob:1' }, { url: 'blob:2' }]
  assert.deepEqual(screenshotGallery(shots, shot => shot.url), [
    { src: 'blob:1', alt: '反馈截图 1' },
    { src: 'blob:2', alt: '反馈截图 2' },
  ])
})

test('shared viewer delegates gestures to v-viewer and supports parent dialogs and fullscreen', () => {
  const source = readFileSync(new URL('../src/components/InspectionPhotoPreview.vue', import.meta.url), 'utf8')
  assert.match(source, /import \{ useViewer \} from 'v-viewer'/)
  assert.match(source, /useViewer\(\{/)
  assert.match(source, /props.target \|\| parentDialog \|\| fullscreen.value \|\| 'body'/)
  assert.match(source, /@keydown.esc.stop.prevent="hide"/)
  assert.match(source, /hidden: \(\) => emit\('close'\)/)
  assert.doesNotMatch(source, /@wheel|@pointerdown|zoomPhoto|resetPhotoPreview/)
})

test('nested previews lock background scrolling until the last close and preserve old style', () => {
  const body = { style: { overflow: 'auto' } }
  const releaseFirst = lockPhotoPreviewScroll(body),
    releaseSecond = lockPhotoPreviewScroll(body)
  assert.equal(body.style.overflow, 'hidden')
  releaseFirst()
  releaseFirst()
  assert.equal(body.style.overflow, 'hidden')
  releaseSecond()
  assert.equal(body.style.overflow, 'auto')
  lockPhotoPreviewScroll(body)()
  assert.equal(body.style.overflow, 'auto')
})

test('all photo-lightbox pages use the shared viewer instead of their old implementations', () => {
  const pages = [
    'inspection/MyIssuesView',
    'inspection/IssuesView',
    'inspection/HighlightsView',
    'inspection/RegisterView',
    'inspection/RecordsView',
    'inspection/AppealsView',
    'inspection/StationMapView',
    'inspection/ReportGeneratorView',
    'assessment/StationScoreView',
    'certificates/CertificatesView',
    'feedback/FeedbackComposer',
    'feedback/FeedbackThread',
  ]
  for (const page of pages) {
    const source = readFileSync(new URL(`../src/views/${page}.vue`, import.meta.url), 'utf8')
    if (page === 'inspection/RegisterView') {
      assert.match(source, /<InspectionPhotoUpload/)
      const upload = readFileSync(new URL('../src/components/InspectionPhotoUpload.vue', import.meta.url), 'utf8')
      assert.match(upload, /import InspectionPhotoPreview from/)
      assert.match(upload, /<InspectionPhotoPreview[^>]+@close=/s)
      continue
    }
    assert.match(source, /import InspectionPhotoPreview from/, page)
    assert.match(source, /<InspectionPhotoPreview[^>]+@close=/s, page)
    assert.doesNotMatch(
      source,
      /handlePreviewWheel|handleIssuePhotoPreviewWheel|class="(?:report-image-preview|station-image-preview-backdrop|image-preview-backdrop|overlay photo-overlay)"/,
      page,
    )
  }
})

test('shared photo viewer and all consumers compile, including multiple template roots', () => {
  const files = [
    'components/InspectionPhotoPreview',
    'components/InspectionPhotoUpload',
    'components/HelpInlineImage',
    ...[
      'inspection/MyIssuesView',
      'inspection/IssuesView',
      'inspection/HighlightsView',
      'inspection/RegisterView',
      'inspection/RecordsView',
      'inspection/AppealsView',
      'inspection/StationMapView',
      'inspection/ReportGeneratorView',
      'assessment/StationScoreView',
      'certificates/CertificatesView',
      'Feedback',
      'feedback/FeedbackThread',
      'feedback/FeedbackComposer',
      'feedback/FeedbackPager',
    ].map((page) => `views/${page}`),
  ]
  for (const file of files) {
    const filename = new URL(`../src/${file}.vue`, import.meta.url)
    const { descriptor, errors } = parse(readFileSync(filename, 'utf8'))
    assert.deepEqual(errors, [], file)
    assert.deepEqual(
      compileTemplate({
        source: descriptor.template.content,
        filename: filename.pathname,
        id: file,
      }).errors,
      [],
      file,
    )
    assert.doesNotThrow(() => compileScript(descriptor, { id: file }), file)
  }
})
