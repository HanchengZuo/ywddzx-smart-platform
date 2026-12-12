import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'
import { matchesMyIssue } from '../src/utils/myIssueFilters.js'
import { groupOriginalVersions, selectedOriginalVersions } from '../src/utils/checklistOriginalVersions.js'
import { getStandardValue, isLongStandardField, presentChecklistStandard } from '../src/utils/checklistStandardDisplay.js'

test('original directory can select inactive historical editions without changing the active version', () => {
  const rows = [
    { logical_table_id: 11, version_id: 2, version_number: 1, is_active: false },
    { logical_table_id: 11, version_id: 14, version_number: 2, is_active: true },
    { logical_table_id: 12, version_id: 3, version_number: 1, is_active: true }
  ]
  const groups = groupOriginalVersions(rows)
  assert.deepEqual(selectedOriginalVersions(groups, {}).map(item => item.version_id), [14, 3])
  assert.deepEqual(selectedOriginalVersions(groups, { 11: '2' }).map(item => item.version_id), [2, 3])
  assert.equal(rows[0].is_active, false)
  assert.equal(groups.get(11).length, 2)
  assert.equal(rows[0].version_id, 2)
})

test('version filtering narrows within the chosen logical checklist without hiding old snapshots', () => {
  const old = { inspection_table_name: '现场检查明细表（现场）', version_number: 1 }
  const current = { ...old, version_number: 2 }
  assert.equal(matchesMyIssue(old, { inspectionTableName: ['现场检查明细表（现场）'] }), true)
  assert.equal(matchesMyIssue(old, { inspectionTableName: ['现场检查明细表（现场） · v1'] }), true)
  assert.equal(matchesMyIssue(current, { inspectionTableName: ['现场检查明细表（现场） · v1'] }), false)
  assert.equal(matchesMyIssue(old, { inspectionTableName: '现场检查明细表（现场） · v2' }), false)
  assert.equal(matchesMyIssue(old, { inspectionTableName: [] }), true)
})

test('checklist previews keep all dynamic fields and place long standards in wide detail blocks', () => {
  const basis = '《汽车加油加气加氢站技术标准》GB 50156-2021\n' + '完整的管理要求。'.repeat(20)
  const item = { standard_id: 13030, ordinal: 31, topic: '设备设施', score: 0,
    requirement: '接卸油操作规程牌', basis, is_active: true, standard_enabled: true }
  const fields = [
    { field_key: 'ordinal', field_label: '序号' },
    { field_key: 'topic', field_label: '检查主题' },
    { field_key: 'basis', field_label: '依据' },
    { field_key: 'requirement', field_label: '评分项' },
    { field_key: 'score', field_label: '总分值' },
    { field_key: 'blank', field_label: '检查方法' },
  ]
  const row = presentChecklistStandard(item, fields)
  assert.equal(row.preview.value, '接卸油操作规程牌')
  assert.equal(row.context.value, '设备设施')
  assert.deepEqual(row.details.map((field) => field.value), ['31', '设备设施', basis, '接卸油操作规程牌', '0', ''])
  assert.equal(row.details[2].wide, true)
  assert.equal(row.details[4].wide, false)
  assert.equal(getStandardValue(item, 'score'), '0')
  assert.equal(isLongStandardField({ field_label: '自定义文本', is_long_text: true }, '普通内容'), true)
  assert.equal(isLongStandardField({ field_label: '自定义文本' }, '第一行\n下一行'), true)
  assert.deepEqual(row.status, { label: '已启用', key: 'enabled' })
  assert.deepEqual(presentChecklistStandard({ ...item, is_active: false }, fields).status,
    { label: '版本未启用', key: 'historical' })
  assert.deepEqual(presentChecklistStandard({ ...item, is_active: false, standard_enabled: false }, fields).status,
    { label: '已停用', key: 'disabled' })
})

test('custom checklist fields are readable even without familiar labels or values', () => {
  const fields = [{ field_key: 'number', field_label: '流水号' }, { field_key: 'custom', field_label: '自定义项目' }]
  assert.equal(presentChecklistStandard({ number: '17', custom: '加油机留档' }, fields).preview.value, '加油机留档')
  assert.equal(presentChecklistStandard({ number: '0' }, fields).preview.value, '0')
  assert.equal(presentChecklistStandard({}, fields).preview, undefined)
})

for (const path of ['components/ChecklistVersionSelect.vue', 'components/ChecklistStandardList.vue', 'views/management/ChecklistDataManagementView.vue',
  'views/inspection/ChecklistOriginalsView.vue', 'views/inspection/RecordsView.vue', 'views/inspection/MyIssuesView.vue']) {
  test(`${path} compiles against actual component bindings`, () => {
    const { descriptor, errors } = parse(readFileSync(new URL('../src/' + path, import.meta.url), 'utf8'), { filename: path })
    assert.deepEqual(errors, [])
    const script = compileScript(descriptor, { id: path })
    const result = compileTemplate({ source: descriptor.template.content, filename: path, id: path, compilerOptions: { bindingMetadata: script.bindings } })
    assert.deepEqual(result.errors, [])
  })
}
