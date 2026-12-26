import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { period, pct, topics } from '../src/views/panorama/workspace.js'
import { getVisibleOperationsPages } from '../src/config/operationsCatalog.js'

test('panorama period picker keeps month boundaries across years; zero feedback is not missing', () => {
  assert.deepEqual(period('2026-11', '2027-02'), ['2026-11', '2026-12', '2027-01', '2027-02'])
  assert.deepEqual(period('2026-07', '2026-05'), [])
  assert.equal(pct(0), '0%')
  assert.equal(pct(null), '无样本')
  assert.equal(topics.length, 8)
})

test('panorama has its own route, grant, visibility switch and chunk', () => {
  const path = '/operations/panorama'
  const paths = (role, p, visible = () => true) => getVisibleOperationsPages(role, p, visible).map((x) => x.path)
  assert.deepEqual(paths('supervisor', { view_panorama: true }), [path])
  assert.ok(!paths('supervisor', { view_operations_overview: true }).includes(path))
  assert.ok(!paths('root', {}, (p) => p !== path).includes(path))
  const router = readFileSync(new URL('../src/router/index.js', import.meta.url), 'utf8')
  assert.match(router, /page\.key === 'panorama'\s*\? \(\) => import\('\.\.\/views\/PanoramaView\.vue'\)/)
})
