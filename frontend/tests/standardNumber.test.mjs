import test from 'node:test'
import assert from 'node:assert/strict'
import { standardNumber } from '../src/utils/standardNumber.js'
import { previewExclusion } from '../src/utils/nonOilExclusion.js'

test('external numbers use the checklist prefix after the first 1000 entries', () => {
  assert.equal(standardNumber(5999), '5999')
  assert.equal(standardNumber(3_000_005_000), '5A000')
  assert.equal(standardNumber('3000013001'), '13A001')
  assert.equal(standardNumber(81_000_005_999), '5AA999')
  assert.equal(standardNumber('CS123'), 'CS123')
  assert.equal(standardNumber(null), '')
})

test('report filters match the same extended number shown in the checklist', () => {
  const rows = [{ issue_id: 4, external_standard_id: 3_000_005_000 }]
  assert.deepEqual(previewExclusion(rows, new Set([4]), '5A000', '').removeIds, [4])
})
