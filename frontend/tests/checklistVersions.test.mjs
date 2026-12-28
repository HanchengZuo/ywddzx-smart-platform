import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'
import { matchesMyIssue } from '../src/utils/myIssueFilters.js'
import { groupOriginalVersions, selectedOriginalVersions } from '../src/utils/checklistOriginalVersions.js'
import { getStandardValue, isLongStandardField, presentChecklistStandard } from '../src/utils/checklistStandardDisplay.js'

test('paused checklists open the retained edition, not the newest draft', () => {
  const versions = [1, 2].map(id => ({ logical_table_id: 1, version_id: id, version_number: id,
    active_version_id: 1, table_active: false, is_active: false }))
  const groups = groupOriginalVersions(versions)
  assert.equal(selectedOriginalVersions(groups, {})[0].version_id, 1)
  assert.equal(selectedOriginalVersions(groups, { 1: '2' })[0].version_id, 2)
  assert.equal(presentChecklistStandard(versions[0], []).status.label, '整表已停用')
})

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

test('checklist summaries follow the version field order and visibility, keeping long text in wide detail blocks', () => {
  const basis = '《汽车加油加气加氢站技术标准》GB 50156-2021\n' + '完整的管理要求。'.repeat(20)
  const item = { standard_id: 13030, ordinal: 31, topic: '设备设施', content: '油罐区其他相关设备设施',
    requirement: '接卸油操作规程牌', basis, scoringNote: '扣2分', score: 0, extra: '补充条款',
    is_active: true, standard_enabled: true }
  const fields = [
    { field_key: 'ordinal', field_label: '序号', is_register_visible: false },
    { field_key: 'topic', field_label: '检查主题', is_register_visible: true },
    { field_key: 'basis', field_label: '依据' },
    { field_key: 'content', field_label: '检查内容' },
    { field_key: 'requirement', field_label: '评分项' },
    { field_key: 'scoringNote', field_label: '评分说明', is_register_visible: true },
    { field_key: 'score', field_label: '总分值' },
    { field_key: 'extra', field_label: '自定义描述', is_register_visible: true, is_long_text: true },
    { field_key: 'blank', field_label: '检查方法' },
  ]
  const row = presentChecklistStandard(item, fields)
  assert.deepEqual(row.summary.map(({ label, value }) => [label, value]), [
    ['检查主题', '设备设施'], ['检查内容', '油罐区其他相关设备设施'], ['评分项', '接卸油操作规程牌'],
    ['总分值', '0'], ['检查方法', ''],
  ])
  assert.deepEqual(row.details.map((field) => field.value), ['31', '设备设施', basis, '油罐区其他相关设备设施',
    '接卸油操作规程牌', '扣2分', '0', '补充条款', ''])
  assert.deepEqual(row.details.filter(({ wide }) => wide).map(({ key }) => key), ['basis', 'scoringNote', 'extra'])
  assert.equal(getStandardValue(item, 'score'), '0')
  assert.deepEqual(row.status, { label: '已启用', key: 'enabled' })
  assert.deepEqual(presentChecklistStandard({ ...item, is_active: false }, fields).status,
    { label: '版本未启用', key: 'historical' })
  assert.deepEqual(presentChecklistStandard({ ...item, is_active: false, standard_enabled: false }, fields).status,
    { label: '已停用', key: 'disabled' })
})

test('unexpectedly long summary values get room without dropping configured fields', () => {
  const fields = [{ field_key: 'custom', field_label: '自定义项目', is_register_visible: true }]
  const custom = '加油机留档，长文本应保留。\n第二行备注。'
  const item = { custom }
  const row = presentChecklistStandard(item, fields)
  assert.deepEqual(row.summary, [{ key: 'custom', label: '自定义项目', value: custom, wide: true }])
  assert.equal(isLongStandardField(fields[0], '普通内容'), false)
  assert.deepEqual(presentChecklistStandard(item, [{ ...fields[0], is_register_visible: false }]).summary, [])
})

test('version maintenance opens above the page chrome and restores focus after dismissal', async () => {
  const source = readFileSync(new URL('../src/views/management/ChecklistDataManagementView.vue', import.meta.url), 'utf8')
  assert.match(source, /<Teleport to="body">\s*<dialog v-if="editDialog\.visible" ref="editDialogRef"/)
  const start = source.indexOf('const openEditDialog = ')
  const handlers = source.slice(start, source.indexOf('const resetStandardNotice = ', start))
  const editDialog = {}
  const version = { id: 7, version_number: 2, version_name: '现行版', revision: 4, standard_count: 12,
    is_active: true, fields: [{ field_key: 'topic', field_label: '检查主题' }] }
  const calls = []
  let finishRender
  const { openEditDialog, cancelEditDialog } = vm.runInNewContext(`${handlers}\n({ openEditDialog, cancelEditDialog })`, {
    selectedVersion: { value: version }, editDialog, createField: field => ({ ...field }),
    normalizeChecklistMode: mode => mode, setMessage: () => {},
    nextTick: () => new Promise(resolve => { finishRender = resolve }),
    editDialogRef: { value: { showModal: () => calls.push('open'), close: () => calls.push('close') } },
    editVersionTriggerRef: { value: { focus: () => calls.push('focus') } },
  })
  const opening = openEditDialog({ id: 13, table_name: '检查表', table_code: 'qa', checklist_mode: 'offline' })
  assert.deepEqual(calls, [])
  assert.equal(editDialog.version_id, 7)
  assert.equal(editDialog.revision, 4)
  assert.equal(editDialog.structure_locked, true)
  assert.notEqual(editDialog.fields[0], version.fields[0])
  finishRender()
  await opening
  await openEditDialog({ id: 13 })
  editDialog.saving = true
  cancelEditDialog()
  assert.deepEqual(calls, ['open'])
  editDialog.saving = false
  cancelEditDialog()
  assert.equal(editDialog.visible, false)
  assert.deepEqual(calls, ['open', 'close', 'focus'])
})

for (const path of ['components/ChecklistVersionSelect.vue', 'components/ChecklistStandardList.vue', 'components/ChecklistStandardImport.vue', 'views/management/ChecklistDataManagementView.vue',
  'views/inspection/ChecklistOriginalsView.vue', 'views/inspection/RecordsView.vue', 'views/inspection/MyIssuesView.vue']) {
  test(`${path} compiles against actual component bindings`, () => {
    const { descriptor, errors } = parse(readFileSync(new URL('../src/' + path, import.meta.url), 'utf8'), { filename: path })
    assert.deepEqual(errors, [])
    const script = compileScript(descriptor, { id: path })
    const result = compileTemplate({ source: descriptor.template.content, filename: path, id: path, compilerOptions: { bindingMetadata: script.bindings } })
    assert.deepEqual(result.errors, [])
  })
}
