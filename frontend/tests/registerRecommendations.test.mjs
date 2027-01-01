import test from 'node:test'
import assert from 'node:assert/strict'
import { getHistoryRelevance, getCandidateRelevance, getRegisterStandardPreview, getRegisterStandardLabel } from '../src/utils/registerStandardPresentation.js'
import { createLatestRequest } from '../src/utils/latestRequest.js'

test('历史候选用匹配结果本身判定一致，并按百分比分档', () => {
  assert.equal(getHistoryRelevance({ exact: true }).label, '描述一致')
  for (const [similarity, level] of [[100, 3], [80, 3], [79, 2], [65, 2], [64, 1], [0, 1]]) {
    assert.deepEqual(getHistoryRelevance({ similarity }), { level, label: '相似度 ' + similarity + '%' })
  }
  assert.equal(getHistoryRelevance(null).level, 0)
})

test('recommendation labels and signal levels agree without inventing a confidence score', () => {
  for (const [grade, level] of [['高', 3], ['中', 2], ['低', 1]]) {
    for (const value of [grade, ' ' + grade + '相关 ', grade + '相关性']) {
      assert.deepEqual(getCandidateRelevance(value), { label: grade + '相关', level })
    }
  }
  for (const missing of [undefined, null, '', '不确定']) {
    assert.deepEqual(getCandidateRelevance(missing), { label: '相关性未标注', level: 0 })
  }
})

test('candidate display uses only register-visible fields and table', () => {
  const standard = { standard_id: '1000', inspection_table_name: '计量检查表',
    register_display_text: '检查项目：器具管理', standard_detail_text: '不可用于摘要的字段', check_content: '隐藏字段' }
  assert.equal(getRegisterStandardLabel(standard), '1000｜计量检查表')
  assert.equal(getRegisterStandardPreview(standard), '检查项目：器具管理')
  assert.equal(getRegisterStandardPreview({ ...standard, register_display_text: '' }), '未设置登记展示字段')
  assert.equal(getRegisterStandardPreview({ standard_detail_text: '隐藏字段' }), '未设置登记展示字段')
})

test('a new match or edited description makes prior responses unusable', () => {
  const requests = createLatestRequest()
  const first = requests.start()
  const second = requests.start()
  assert.equal(first.isCurrent(), false)
  assert.equal(first.signal.aborted, true)
  assert.equal(second.isCurrent(), true)
  requests.cancel()
  assert.equal(second.isCurrent(), false)
  assert.equal(second.signal.aborted, true)
  assert.equal(requests.start().isCurrent(), true)
})
