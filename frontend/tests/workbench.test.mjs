import assert from 'node:assert/strict'
import test from 'node:test'
import { workbenchFilters } from '../src/utils/workbenchFilters.js'

test('审核与待确认分开，跳转不受问题页默认当月限制', () => {
  const tables = ['财务检查表（现场）', '非油检查表（现场）']
  for (const [work, label] of [['waiting', '待确认'], ['audit', '待审核']]) {
    assert.deepEqual(workbenchFilters('issues', { work, tables }), {
      month: '', inspectionTableName: tables, status: [label], region: [],
    })
  }
  assert.deepEqual(workbenchFilters('highlights', { work: 'highlight', tables: tables[0] }),
    { status: 'pending', table: [tables[0]] })
  assert.deepEqual(workbenchFilters('issues', { work: 'audit' }).inspectionTableName, [])
})

test('片区跟进任务同时保留检查表及片区范围', () => {
  const result = workbenchFilters('issues', { work: 'progress', regions: '片区一', tables: ['甲', '甲'] })
  assert.deepEqual(result, { region: ['片区一'], month: '', status: ['待整改'], inspectionTableName: ['甲'] })
  assert.deepEqual(workbenchFilters('issues', { work: 'follow' }).status, ['待复核'])
})

test('待我确认和可签名使用独立选项，普通菜单不覆盖原有筛选', () => {
  assert.deepEqual(workbenchFilters('records', { work: 'mine_pending' }),
    { dateFrom: '', dateTo: '', completionStatus: 'mine_pending' })
  assert.deepEqual(workbenchFilters('records', { work: 'ready_to_sign' }),
    { dateFrom: '', dateTo: '', signStatus: 'ready_to_sign' })
  for (const list of ['records', 'issues', 'highlights']) {
    assert.deepEqual(workbenchFilters(list, {}), {})
    assert.deepEqual(workbenchFilters(list, { work: 'unknown' }), {})
  }
})
