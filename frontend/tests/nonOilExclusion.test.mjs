import test from 'node:test'
import assert from 'node:assert/strict'
import { previewExclusion, exclusionRules } from '../src/utils/nonOilExclusion.js'

test('rules survive editing and work even without matches in the current period', () => {
  const rules = previewExclusion([], new Set(), '5001、cs2', '价签、POS、pos').rules
  assert.deepEqual(rules, { ids: ['5001', 'CS2'], keywords: ['价签', 'pos'] })
  assert.deepEqual(exclusionRules(rules.ids.join('、'), rules.keywords.join('、')), rules)
  assert.deepEqual(exclusionRules('', ''), { ids: [], keywords: [] })
})

const issues = [
  { issue_id: 1, external_standard_id: 5001, internal_standard_ids: ['CS123'], description: '价签错误' },
  { issue_id: 2, external_standard_id: '50010', internal_standard_ids: ['CS9', 'CS12'], description: '盘亏' },
  { issue_id: 3, external_standard_id: 500, description: 'POS 设备故障' },
  { issue_id: 4, station_name: '盘亏', description: null },
]
const selected = new Set([1, 3, 4])

test('Excel columns and mixed internal/external IDs match exactly without duplicates', () => {
  const result = previewExclusion(issues, selected, '外部规范ID\r\n5001\r\n5001、cs12', '')
  assert.equal(result.idCount, 2)
  assert.deepEqual(result.matches.map(row => row.codes), [[5001], ['CS12']])
  assert.deepEqual(result.removeIds, [1])
  assert.deepEqual(previewExclusion(issues, selected, 'CS12', '').removeIds, [])
})

test('IDs and description phrases are alternatives; ignore station names and already excluded rows', () => {
  const result = previewExclusion(issues, selected, '5001', '价签，盘亏；pos 设备\nPOS 设备')
  assert.equal(result.keywordCount, 3)
  assert.equal(result.matches.length, 3)
  assert.deepEqual(result.removeIds, [1, 3])
  assert.deepEqual([...selected], [1, 3, 4])
})

test('empty and unmatched inputs cannot clear the selection', () => {
  assert.equal(previewExclusion(issues, selected, '，', '\n ; ').active, false)
  assert.deepEqual(previewExclusion(issues, selected, '1', '.*').removeIds, [])
})
