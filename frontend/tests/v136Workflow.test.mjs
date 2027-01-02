import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { businessNotificationPath } from '../src/utils/notificationTarget.js'
import { roleReviewColumns } from '../src/utils/roleReviewColumns.js'
import { rectificationReturnKind } from '../src/utils/issueWorkflow.js'

const source = name => readFileSync(new URL('../src/views/inspection/' + name, import.meta.url), 'utf8')
test('preliminary negative opinions do not pretend the issue has already returned to station', () => {
  for (const stage of ['field','department','area_return']) {
    assert.equal(rectificationReturnKind({ status:'待复核',non_oil_review_stage:stage,review_result:'整改不通过' }), '')
  }
  assert.equal(rectificationReturnKind({ status:'待整改',review_result:'整改不通过' }), 'review')
})
test('issue and record lists start without date filters for every role', () => {
  for (const name of ['IssuesView.vue', 'RecordsView.vue']) {
    assert.match(source(name), /month: '',\s*dateFrom: '',\s*dateTo: ''/)
    assert.doesNotMatch(source(name), /重置为当月|currentMonthValue|getDefaultDateRange/)
  }
})
test('three independent review groups offer all five fields including export photos', () => {
  assert.equal(new Set(roleReviewColumns.map(column => column.key)).size, 15)
  for (const group of ['area','department','field']) {
    assert.equal(roleReviewColumns.filter(column => column.key.startsWith(group + '_')).length, 5)
    assert.ok(roleReviewColumns.find(column => column.key === group + '_review_photo').photo)
  }
  assert.match(source('IssuesView.vue'), /currentRole === 'non_oil' \? roleReviewColumns : \[\]/)
})
test('non-oil messages link to the authorized review or rectification issue, never an arbitrary URL', () => {
  for (const path of ['/inspection/my-reviews','/inspection/my-rectifications']) {
    assert.deepEqual(businessNotificationPath({ kind:'business',source:'non_oil_review',action_path:path,entity_id:48 }),
      { path,query:{issue_id:'48'} })
  }
  assert.equal(businessNotificationPath({kind:'business',source:'non_oil_review',action_path:'https://bad.test',entity_id:48}), '')
})
