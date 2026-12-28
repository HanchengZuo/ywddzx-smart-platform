import test from 'node:test'
import assert from 'node:assert/strict'
import { splitStandardIds, standardIdParams, requestIssuePage, standardIdFilters } from '../src/utils/standardIdFilters.js'
import { matchesMyIssue, mobileReviewFilters, reviewRequestParams } from '../src/utils/myIssueFilters.js'
import { buildFilterSummary } from '../src/utils/filterSummary.js'
import { issueExportFilterChips } from '../src/utils/issueExport.js'

test('Excel columns, repeated IDs, spaces and punctuation normalize to exact codes', () => {
  const filters = { standardId: '外部规范ID\r\n11039\r\n\r\n11040\t11039', internalStandardId: ' cs2，CS3；CS2、cs4 CS5\n' }
  assert.deepEqual(splitStandardIds(filters.standardId), ['11039', '11040'])
  const params = standardIdParams(filters)
  assert.deepEqual(params, { standard_id: '11039,11040', internal_standard_id: 'CS2,CS3,CS4,CS5' })
  const request = reviewRequestParams(mobileReviewFilters(filters))
  assert.equal(request.internal_standard_id, params.internal_standard_id)
  assert.equal(request.standard_id, params.standard_id)
  const item = { standard_id: 11040, internal_standards: [{code:'CS8'}, {code:'CS4'}] }
  assert.ok(matchesMyIssue(item, filters))
  assert.equal(matchesMyIssue({ ...item, standard_id: 1104 }, filters), false)
  assert.equal(matchesMyIssue({ ...item, internal_standards: [{code:'CS40'}] }, filters), false)
  const [ext, int] = buildFilterSummary(standardIdFilters, filters, { standardId:'11040,11039', internalStandardId:'CS2' })
  assert.equal(ext.changed, false)
  assert.equal(int.changed, true)
})

test('issue IDs accept Excel headers and intersect with standard IDs in both queues', () => {
  const id = '问题 ID\r\n123\r\n456\r\n123\r\n'
  const filters = { id, standardId: '90,91' }
  assert.ok(matchesMyIssue({ id: 456, standard_id: 91 }, filters))
  assert.ok(!matchesMyIssue({ id: 1234, standard_id: 91 }, filters))
  assert.ok(!matchesMyIssue({ id: 123, standard_id: 92 }, filters))
  const params = reviewRequestParams(mobileReviewFilters({ id }))
  assert.equal(params.issue_id, '123,456')
  const client = { post: (...args) => args }
  assert.equal(requestIssuePage(client, '/api/issues', params)[0], '/api/issues/query')
  assert.equal(issueExportFilterChips({ issueId: id })[0].value, '123、456')
})

test('long columns post the full query and only abbreviate the displayed summary', () => {
  const column = Array.from({length: 2000}, (_, i) => 'CS' + i).join('\n')
  const params = { ...standardIdParams({ internalStandardId:column }), page:3, review_view:'area' }
  const client = { get: (...args) => args, post: (...args) => args }
  const [url, body] = requestIssuePage(client, '/api/my-review-issues', params)
  assert.equal(url, '/api/my-review-issues/query')
  assert.equal(body.page, 3)
  assert.equal(body.review_view, 'area')
  assert.equal(body.internal_standard_id.split(',').length, 2000)
  const [chip] = issueExportFilterChips({ internalStandardId:column })
  assert.equal(chip.label, '内部规范ID')
  assert.match(chip.value, /等 2000 个/)
  assert.equal(requestIssuePage(client, '/api/issues', { standard_id:'12' })[0], '/api/issues')
})
