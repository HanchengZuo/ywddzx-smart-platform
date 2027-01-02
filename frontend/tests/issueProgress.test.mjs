import test from 'node:test'
import assert from 'node:assert/strict'
import { progressView, eventGroup, reviewTrail, elapsedRows, elapsedText } from '../src/utils/issueProgress.js'

test('分轮计时保留退回整改，当前停留按服务端时钟计算，缺失时间不显示为零', () => {
  const timing = { current_since_ms: 121000, intervals: [
    { stage: 'rectify', start_ms: 0, end_ms: 60000 },
    { stage: 'review', start_ms: 60000, end_ms: 121000 },
  ] }
  const rows = elapsedRows({ stage: 'rework', timing }, 182000)
  assert.deepEqual(rows.map(row => row.round), [1, 1, 2])
  assert.equal(rows[2].active, true)
  assert.equal(elapsedText(rows[2].duration), '1分 1秒')
  assert.equal(elapsedText(null), '时间未记录')
  assert.equal(elapsedText(90060000), '1天 1小时 1分')
})

test('待签名与同表未就绪同属验收节点，办理说明不同', () => {
  for (const stage of ['sign', 'record_confirm', 'record_audit', 'record_wait']) {
    const view = progressView({ stage })
    assert.equal(view.steps[view.index], '验收')
    assert.equal(view.terminal, false)
  }
  assert.match(progressView({ stage: 'record_confirm' }).hint, /暂不能签名/)
  assert.equal(progressView({ stage: 'review', owner: '财务部' }).caption, '财务部复核')
  assert.equal(progressView(null).steps.length, 0)
})

test('审核否决不经过整改，申诉终审中不是申诉通过，退回也不是办结', () => {
  assert.deepEqual(progressView({ stage: 'rejected' }).steps, ['登记', '确认', '审核'])
  for (const stage of ['appeal_won', 'closed', 'unable', 'rejected']) {
    assert.equal(progressView({ stage }).terminal, true)
  }
  for (const stage of ['appeal_quality', 'area_return', 'appeal_return', 'rework', 'field']) {
    assert.equal(progressView({ stage }).terminal, false)
  }
  const appeal = progressView({ stage: 'appeal_quality' })
  assert.equal(appeal.steps[appeal.index], '终审')
  assert.equal(progressView({ stage: 'rework' }).index, 4)
})

test('本轮转交不串入上轮，盛大通过和不通过都回到非油事业部', () => {
  const events = (...actions) => actions.map(action_type => ({ action_type }))
  for (const decision of ['non_oil_field_review_passed', 'non_oil_field_review_returned']) {
    const history = events('rectification_submitted', 'non_oil_department_returned', 'non_oil_area_returned_to_station',
      'rectification_submitted', 'non_oil_area_review_passed', 'non_oil_field_review_requested', decision, 'issue_updated')
    assert.deepEqual(reviewTrail({ stage: 'department' }, history), ['片区', '非油事业部', '盛大', '非油事业部'])
    assert.deepEqual(reviewTrail({ stage: 'closed' }, history), [])
  }
  assert.deepEqual(reviewTrail({ stage: 'field' }, events('non_oil_field_review_requested')), [])
  assert.deepEqual(reviewTrail({ stage: 'quality' }, events('rectification_submitted', 'review_transferred_to_quality')), ['督导中心', '质安部'])
})

test('按事件类型分组，区分审核、复核、申诉和信息修改', () => {
  assert.deepEqual(['audit_changed', 'review_submitted', 'non_oil_department_returned',
    'appeal_timeout_approved', 'issue_updated'].map(action_type => eventGroup({ action_type })),
  ['登记与审核', '整改复核', '整改复核', '申诉', '信息修改'])
})
