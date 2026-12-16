import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

import {
  buildOptimisticAuditIssue,
  mergeCompletedAuditIssue,
  replaceIssueById
} from '../src/utils/issueAudit.js'

const pendingIssue = id => ({
  id,
  audit_status: 'pending',
  audit_status_label: '待审核',
  status: '待审核',
  raw_status: '待整改',
  inspection_completion_done: true,
  inspection_signed: false,
  is_excellent: true
})

test('optimistic approval immediately releases the pending-audit row', () => {
  const issue = buildOptimisticAuditIssue(pendingIssue(1), 'approved')

  assert.equal(issue.audit_status, 'approved')
  assert.equal(issue.audit_status_label, '通过')
  assert.equal(issue.status, '待签名')
  assert.equal(issue.audit_submission_pending, true)
})

test('concurrent audit updates and rollback remain isolated by issue id', () => {
  const originals = [pendingIssue(1), pendingIssue(2), pendingIssue(3)]
  let rows = replaceIssueById(originals, 1, buildOptimisticAuditIssue(originals[0], 'approved'))
  rows = replaceIssueById(rows, 2, buildOptimisticAuditIssue(originals[1], 'rejected'))

  rows = replaceIssueById(rows, 1, originals[0])
  assert.equal(rows[0].audit_status, 'pending')
  assert.equal(rows[1].audit_status, 'rejected')
  assert.equal(rows[1].audit_submission_pending, true)
  assert.equal(rows[2].audit_status, 'pending')
})

test('server response finalizes only the matching optimistic item', () => {
  const original = pendingIssue(7)
  const optimistic = buildOptimisticAuditIssue(original, 'rejected')
  const completed = mergeCompletedAuditIssue(optimistic, {
    id: 7,
    audit_status: 'rejected',
    audit_status_label: '否决',
    audited_by_name: '审核员'
  }, 'rejected')

  assert.equal(completed.audit_submission_pending, false)
  assert.equal(completed.is_excellent, false)
  assert.equal(completed.audited_by_name, '审核员')
  assert.equal(completed.status, '已销毁')
})

test('pending audit presentation preserves the inspection confirmation distinction', () => {
  const unconfirmed = { ...pendingIssue(2), inspection_completion_done: false, status: '待确认' }
  assert.equal(mergeCompletedAuditIssue(unconfirmed, null, 'pending').status, '待确认')
  assert.equal(mergeCompletedAuditIssue(unconfirmed, { inspection_completion_done: true }, 'pending').status, '待审核')
  assert.equal(buildOptimisticAuditIssue(pendingIssue(1), 'pending').status, '待审核')
})

test('both dropdowns use the same multi-select and serialize all choices for list and export', () => {
  const source = readFileSync(new URL('../src/views/inspection/IssuesView.vue', import.meta.url), 'utf8')
  assert.match(source, /const issueStatusOptions = \['待确认', '待审核', '待签名'/)
  for (const field of ['status', 'reviewResult']) {
    assert.match(source, new RegExp(`<FilterChoiceMenu[^>]+v-model="filters\.${field}"`))
    assert.match(source, new RegExp(`serializeIssueMultiFilter\\(source\\.${field}\\)`))
  }
  assert.doesNotMatch(source, /auditState|audit_state|<label>审核状态<\/label>/)
  assert.match(source, /<label>审核结论<\/label>/)
  assert.match(source, /:query="buildIssueQueryParams"/)
  const dialog = readFileSync(new URL('../src/components/InspectionExportDialog.vue', import.meta.url), 'utf8')
  assert.match(dialog, /filter_query: props.query\(\)/)
})
