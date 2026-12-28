import test from 'node:test'
import assert from 'node:assert/strict'
import { emptyReviewFilters, matchesMyIssue, mobileReviewFilterDefinitions, mobileReviewFilters, reviewFilterDefinitions, reviewRequestParams } from '../src/utils/myIssueFilters.js'

const issue = { id: 18, time: '2026-09-05 12:00', month: '2026-09', region: '浦东', station: '杨思', inspector: '测试检查人', station_manager: '测试站长', inspection_table_name: '现场表', standard_id: 1000, standard_detail_text: '安全规定', description: '地面积水', standard_tags: [{ group_name: '区域', tag_name: '加油区' }] }
test('review filters match every supported field together', () => {
  assert.ok(matchesMyIssue(issue, { ...emptyReviewFilters(), id: '18', month: '2026-09', dateFrom: '2026-09-01', dateTo: '2026-09-05', region: ['浦东'], station: ['杨思'], inspector: ['测试检查人'], stationManager: '站长', inspectionTableName: ['现场表'], standardId: '1000', standardDetail: '安全', description: '积水' }))
})
test('external standard ID is exact, dates and selections exclude mismatches', () => {
  for (const extra of [{ standardId: '100' }, { dateTo: '2026-09-04' }, { station: ['别站'] }, { inspector: ['别人'] }]) assert.equal(matchesMyIssue(issue, { ...emptyReviewFilters(), ...extra }), false)
})
test('station filters remain compatible and excluded review filters are absent', () => {
  assert.ok(matchesMyIssue(issue, { region: '浦', station: '杨', inspectionTableName: '' }))
  assert.equal(reviewFilterDefinitions.length, 14)
  assert.ok(reviewFilterDefinitions.some(([key]) => key === 'rectificationResult'))
  for (const key of ['status', 'excellent', 'standardTags', 'reviewResult', 'auditState', 'auditStatus']) assert.ok(!reviewFilterDefinitions.some(([field]) => field === key))
})
test('server review defaults include all dates and serialize full filter values', () => {
  const filters = emptyReviewFilters()
  const request = reviewRequestParams(filters)
  assert.equal(request.month, '')
  assert.equal(request.date_from, '')
  assert.equal(request.date_to, '')
  assert.equal(request.page_size, 20)
  filters.station = ['第一页外站点']
  filters.description = '积水'
  assert.deepEqual(JSON.parse(reviewRequestParams(filters, 2, 5).stations), ['第一页外站点'])
  assert.equal(reviewRequestParams(filters, 2, 5).page, 2)
  assert.equal(reviewRequestParams(filters).issue_description, '积水')
})

test('mobile and desktop review support mode alone or with an explicit historical edition', () => {
  assert.deepEqual(mobileReviewFilterDefinitions, [['id', '问题ID'], ['station', '站点名称'], ['checklistMode', '检查方式'], ['inspectionTableName', '检查表'], ['standardId', '外部规范ID'], ['internalStandardId', '内部规范ID'], ['rectificationResult', '站点整改结果'], ['keyword', '关键词搜索']])
  for (const table of [[], ['旧名称 · v1']]) {
    const filters = { ...emptyReviewFilters(), checklistMode: 'online', inspectionTableName: table }
    for (const source of [filters, mobileReviewFilters(filters)]) {
      const request = reviewRequestParams(source)
      assert.equal(request.checklist_mode, 'online')
      assert.deepEqual(JSON.parse(request.inspection_tables), table)
    }
  }
})

test('rectification results serialize on desktop and mobile and removed tags cannot filter', () => {
  for (const result of ['已整改', '站级无法整改']) {
    const filters = { ...emptyReviewFilters(), rectificationResult: result, standardTags: ['旧标签'] }
    assert.equal(reviewRequestParams(filters).rectification_result, result)
    assert.equal(reviewRequestParams(mobileReviewFilters(filters)).rectification_result, result)
    assert.equal('standard_tags' in reviewRequestParams(filters), false)
    assert.equal(matchesMyIssue({ ...issue, rectification_result: result }, filters), true)
    assert.equal(matchesMyIssue({ ...issue, rectification_result: result === '已整改' ? '站经无法整改' : '已整改' }, filters), false)
  }
})

test('mobile requests ignore hidden desktop conditions and preserve independent selections', () => {
  const desktop = { ...emptyReviewFilters(), id: '18', month: '2026-09', dateFrom: '2026-09-01', dateTo: '2026-09-30', region: ['浦东'], inspector: ['张三'], description: '积水', station: ['杨思'], inspectionTableName: ['现场表'], keyword: ' 接地 锈蚀 ' }
  const snapshot = structuredClone(desktop)
  const mobile = mobileReviewFilters(desktop)
  const request = reviewRequestParams(mobile, 2, 5)
  assert.deepEqual(mobile, { ...emptyReviewFilters(), id: '18', station: ['杨思'], inspectionTableName: ['现场表'], keyword: '接地 锈蚀' })
  assert.equal(request.page_size, 5)
  assert.equal(request.page, 2)
  assert.equal(request.issue_id, '18')
  assert.equal(request.date_from, '')
  assert.equal(request.month, '')
  assert.equal(request.issue_description, '')
  assert.deepEqual(JSON.parse(request.stations), ['杨思'])
  assert.deepEqual(JSON.parse(request.inspection_tables), ['现场表'])
  mobile.station.push('新站')
  mobile.inspectionTableName.push('新表')
  assert.deepEqual(desktop, snapshot)
  assert.ok(!('keyword' in reviewRequestParams(desktop)), 'desktop requests must not inherit mobile keywords')
  assert.deepEqual(mobileReviewFilters({ station: '杨思', inspectionTableName: '' }).station, ['杨思'])
})

test('standard IDs are adjacent and match the displayed cards, including archived links', () => {
  const row = { ...issue, internal_standards: [{ code: 'CS10' }, { code: 'CS2', is_active: false }] }
  for (const fields of [reviewFilterDefinitions, mobileReviewFilterDefinitions]) {
    const external = fields.findIndex(([key]) => key === 'standardId')
    assert.equal(fields[external + 1][0], 'internalStandardId')
  }
  assert.equal(matchesMyIssue(row, { internalStandardId: 'CS1' }), false)
  assert.ok(matchesMyIssue(row, { standardId: '1000', internalStandardId: ' cs2 ' }))
  assert.equal(matchesMyIssue(row, { standardId: '100', internalStandardId: 'CS2' }), false)
  assert.ok(!matchesMyIssue(issue, { internalStandardId: 'CS2' }))
  const query = reviewRequestParams(mobileReviewFilters({ standardId: '1000', internalStandardId: 'CS2' }))
  assert.equal(query.standard_id, '1000')
  assert.equal(query.internal_standard_id, 'CS2')
})
