import test from 'node:test'
import assert from 'node:assert/strict'
import {
  distinctInternals, externalLibrary, externalSearchIndex, externalState, externalVersion,
  libraryFilterOptions, librarySearchIndex, pickerCandidates, unpackLibrary
} from '../src/utils/standardLibrary.js'

test('library preserves shared tags, full-text search, archives and reverse links', () => {
  const custom = { id: 12, group_name: '区域', tag_name: '站房' }
  const data = unpackLibrary({
    wire: 'library-v1',
    tag_groups: [{ id: 4, group_name: '区域', tags: [custom] }, { id: 2, group_name: '检查表', tags: [] }],
    system_tags: { 'table:3': { group_name: '检查表', tag_name: '财务' } },
    externals: [5, 6, 7].map(id => ({
      external_standard_id: id, inspection_table_id: 3, inspection_table_name: '财务',
      standard_detail_text: '原文' + id, is_active: id !== 6
    })),
    items: [[5, 6], [5], []].map((ids, id) => ({
      id, internal_standard_id: 'CS' + (id + 1), content: '正文', is_active: id !== 0,
      custom_tag_ids: [12], system_tag_ids: ids.length ? ['table:3'] : [], external_ids: ids
    }))
  })
  const [first, second] = data.items
  assert.equal(first.linked_externals[0], second.linked_externals[0])
  assert.equal(first.linked_externals[0].external_inspection_table_id, 3)
  assert.equal(first.is_active, false)
  assert.equal(first.custom_tags[0], custom)
  assert.deepEqual(first.tags.map(t => t.tag_name), ['站房', '财务'])
  assert.deepEqual(libraryFilterOptions(data.items, data.tag_groups, true)[4], [custom])
  assert.match(librarySearchIndex(data.items, true)[0], /原文6/)
  assert.doesNotMatch(librarySearchIndex(data.items)[0], /原文6/)
  const candidates = pickerCandidates(data.externals, data.items)
  assert.deepEqual(candidates.map(r => r.external_standard_id), [5, 7])
  assert.equal(candidates[0].linked_internal_standard_id, 'CS1、CS2')
  assert.equal(candidates[0].linked_internals[0].content, '正文')
  assert.deepEqual(candidates[1].linked_internals, [])
})

test('pre-upgrade responses are still usable during a deploy', () => {
  const data = { items: [], unbound_externals: [] }
  assert.equal(unpackLibrary(data), data)
})

test('external reader retains inactive versions, all owners, and unbound rows without crossing links', () => {
  const externals = [10, 2, 3].map(id => ({
    external_standard_id: id, inspection_table_name: '非油现场', is_active: id !== 2,
    version_number: id === 2 ? 1 : 2, active_version_number: 2, standard_detail_text: '评分项：陈列' + id
  }))
  const items = [
    { id: 17, internal_standard_id: 'CS17', content: '核对价签', linked_externals: [externals[0], externals[1]] },
    { id: 23, internal_standard_id: 'CS23', content: '核对商品', is_active: false,
      custom_tags: [{ group_name: '区域', tag_name: '站房' }], linked_externals: [externals[1], externals[1]] }
  ]
  const rows = externalLibrary(externals, items)
  assert.deepEqual(rows.map(row => row.id), [2, 3, 10])
  assert.deepEqual(rows[0].linked_internals, items)
  assert.equal(rows[0].linked_internals[1].is_active, false)
  assert.deepEqual(rows[1].linked_internals, [])
  assert.deepEqual(rows[2].linked_internals, [items[0]])
  assert.deepEqual(distinctInternals(rows), items)
  assert.deepEqual(distinctInternals([rows[1]]), [])
  const index = externalSearchIndex(rows)
  assert.match(index[0], /非油现场 v1 评分项：陈列2.*cs23 核对商品 区域 站房/)
  assert.doesNotMatch(index[2], /cs23|站房/)
  assert.equal(externalState(rows[0]), '历史版本')
  assert.equal(externalVersion(rows[2]), 'V2')
  assert.equal(externalState({ table_active: false, standard_enabled: false }), '检查表停用 · 规范停用')
  assert.equal('linked_internals' in externals[1], false)
})

test('reader reconstructs original external details and zero values during a rolling update', () => {
  const rows = externalLibrary(undefined, [{ id: 9, linked_externals: [
    { external_standard_id: 6, external_inspection_table_id: 8 }
  ] }], [{ external_standard_id: 7, original_fields: [{ label: '分值', value: 0 }] }])
  assert.equal(rows[0].inspection_table_id, 8)
  assert.equal(rows[1].standard_detail_text, '分值：0')
})
