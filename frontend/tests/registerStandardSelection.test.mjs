import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'
import { toggleStandardId, isStandardSelected, buildRegistrationSelections, registrationIssueCount, restoreStandardIds,
  registrationTables, registrationCatalog, registrationDraftMode, registrationDefaults, isRegisterDraftEmpty } from '../src/utils/registerStandardSelection.js'

const a = { standard_id: '100', inspection_table_id: 1 }, b = { standard_id: '200', inspection_table_id: 2 }
const tables = [{ id: 1, checklist_mode: 'offline' }, { id: 2, checklist_mode: 'online' },
  { id: 3, checklist_mode: 'online', is_active: false }]
test('account preferences apply on desktop, mobile starts onsite, tasks override both', () => {
  const saved = {registration_mode: 'panorama', reference_mode: 'ai'}
  assert.deepEqual(registrationDefaults(saved, false), {mode: 'panorama', referenceMode: 'ai'})
  assert.deepEqual(registrationDefaults(saved, true), {mode: 'offline', referenceMode: 'ai'})
  assert.equal(registrationDefaults(saved, true, tables[1]).mode, 'online')
  assert.equal(registrationDefaults(saved, false, tables[0]).mode, 'offline')
  assert.deepEqual(registrationDefaults({}, false), {mode: 'offline', referenceMode: 'manual'})
})
test('defaults and schedule prefills are not unfinished drafts', () => {
  const form = { mode: 'panorama', description: '便利店全景' }
  assert.ok(isRegisterDraftEmpty({ form }))
  assert.ok(isRegisterDraftEmpty({ form: { hasIssue: 'yes', inspectionTableId: 1 }, tableSearch: '任务表' }))
  assert.ok(!isRegisterDraftEmpty({ form, image: {data_url: 'data:image/png'} }))
  assert.ok(!isRegisterDraftEmpty({ form: { hasIssue: 'no', inspectionTableId: 1 } }))
})
test('inspection mode selects active checklists and standards, while highlights span both modes', () => {
  assert.deepEqual(registrationTables(tables, 'highlight'), tables.slice(0, 2))
  assert.deepEqual(registrationTables(tables, 'online'), [tables[1]])
  const catalog = [a, b, { standard_id: '300', inspection_table_id: 3 }]
  assert.deepEqual(registrationCatalog(catalog, tables, 'offline'), [a])
  assert.deepEqual(registrationCatalog(catalog, tables, 'online'), [b])
  assert.deepEqual(registrationCatalog(catalog, tables, 'panorama'), [])
})
test('internal references only expose links, tags and issue counts for the chosen mode', () => {
  const mixed = { internal_standard_id: 'CS1', tags: [{ tag_name: '200' }], linked_externals: [
    { external_standard_id: 100, external_inspection_table_id: '1', inspection_table_name: 'A' },
    { external_standard_id: 200, external_inspection_table_id: 2, inspection_table_name: 'B' }] }
  const onsite = registrationCatalog([mixed], tables, 'offline')
  assert.equal(registrationIssueCount(onsite), 1)
  assert.equal(onsite[0].inspection_table_name, 'A')
  assert.deepEqual(onsite[0].tags, [])
  assert.deepEqual(registrationCatalog(onsite, tables, 'online'), [])
  assert.equal(registrationCatalog([mixed], tables, 'online')[0].linked_externals[0].external_standard_id, 200)
})
test('old drafts infer mode and new drafts cannot restore a foreign selection', () => {
  assert.equal(registrationDraftMode({ mode: 'inspection', standardId: '200' }, tables, [a,b]), 'online')
  assert.equal(registrationDraftMode({ inspectionTableId: 2 }, tables, []), 'online')
  const form = { mode: 'offline', standardIds: ['100', '200'] }
  assert.deepEqual(restoreStandardIds(form, registrationCatalog([a,b], tables, registrationDraftMode(form, tables, [a,b]))), ['100'])
})
test('cross-table selection toggles independently and submits one reference per standard', () => {
  const ids = toggleStandardId(toggleStandardId([], a), b)
  assert.deepEqual(ids, ['100', '200'])
  assert.ok(isStandardSelected(ids, a))
  assert.deepEqual(toggleStandardId(ids, a), ['200'])
  assert.deepEqual(buildRegistrationSelections([a, b]), [{ standard_id: '100', inspection_table_id: '1' }, { standard_id: '200', inspection_table_id: '2' }])
  assert.equal(registrationIssueCount([a, b]), 2)
})
test('internal references expand the preview count without duplicate external targets', () => {
  const internal = { internal_standard_id: 'N1', linked_externals: [{ external_standard_id: 100 }, { external_standard_id: 200 }] }
  assert.equal(registrationIssueCount([internal, a]), 2)
  assert.deepEqual(buildRegistrationSelections([internal]), [{ internal_standard_id: 'N1' }])
})
test('multi-choice drafts survive reload and old single-choice drafts remain usable', () => {
  assert.deepEqual(restoreStandardIds({ standardIds: ['100', '200', '100', 'missing'] }, [a, b]), ['100', '200'])
  assert.deepEqual(restoreStandardIds({ standardId: 100 }, [a, b]), ['100'])
  assert.deepEqual(restoreStandardIds({ standardIds: [] }, [a, b]), [])
  assert.throws(() => toggleStandardId(Array.from({ length: 100 }, (_, i) => String(i + 1)), b), /最多选择100/)
})
test('registration multi-select template and script compile', () => {
  const { descriptor } = parse(readFileSync(new URL('../src/views/inspection/RegisterView.vue', import.meta.url), 'utf8'))
  const script = compileScript(descriptor, { id: 'register-multi-check' })
  const template = compileTemplate({ source: descriptor.template.content, filename: 'RegisterView.vue', id: 'register-multi-check', compilerOptions: { bindingMetadata: script.bindings } })
  assert.deepEqual(template.errors, [])
})
