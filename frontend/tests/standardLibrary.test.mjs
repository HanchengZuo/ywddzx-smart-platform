import test from 'node:test'
import assert from 'node:assert/strict'
import {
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
