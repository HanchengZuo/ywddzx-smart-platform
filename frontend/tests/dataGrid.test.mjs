import test from 'node:test'
import assert from 'node:assert/strict'
import { nextTick, ref } from 'vue'
import { useDataGrid } from '../src/composables/useDataGrid.js'

const fields = [['id', '编号', 110], ['name', '姓名', 165], ['action', '操作', 124, false]]
const items = [{ id: 9, name: 'B10' }, { id: 12, name: 'B2' }, { id: 2, name: 'B1' }]

test('sort all local rows before slicing; sorting is reversible and never mutates the source', () => {
  const page = ref(1)
  const grid = useDataGrid({ fields, items, page, size: 2 })
  const ids = () => grid.rows.map(row => row.id)
  assert.deepEqual(ids(), [9, 12])
  grid.columns[0].toggleSorting()
  assert.deepEqual(ids(), [2, 9])
  page.value = 2
  assert.deepEqual(ids(), [12])
  page.value = 1
  grid.columns[0].toggleSorting()
  assert.deepEqual(ids(), [12, 9])
  grid.columns[0].toggleSorting()
  assert.deepEqual(ids(), [9, 12])
  grid.setSort('name')
  assert.deepEqual(ids(), [2, 12])
  assert.equal(grid.columns[2].getCanSort(), false)
  assert.deepEqual(items.map(row => row.id), [9, 12, 2])
})

test('in-place row additions and deletions refresh the sorted view', () => {
  const rows = ref(items.slice())
  const grid = useDataGrid({ fields, items: rows })
  grid.setSort('id')
  assert.equal(grid.rows[0].id, 2)
  rows.value.splice(2, 1)
  assert.equal(grid.rows[0].id, 9)
  rows.value.push({ id: 4 })
  assert.equal(grid.rows[0].id, 4)
})

test('remote order is passed to the server, not applied to the current page; hiding a sorted field clears the query', async () => {
  const visible = ref(fields)
  const requests = []
  const grid = useDataGrid({ fields: visible, items, remote: true, size: 1, onSort: () => requests.push(grid.query) })
  grid.setSort('name', true)
  assert.deepEqual(grid.rows, items)
  grid.setPin('name')
  visible.value = [fields[0]]
  await nextTick()
  assert.deepEqual(requests, [{ sort_by: 'name', sort_dir: 'desc' }, {}])
  assert.equal(grid.pin, '')
  assert.deepEqual(grid.layout.map(col => col.key), ['id'])
})

test('pin, order, density and bounded widths persist per account and table, subject to current permissions', async () => {
  const store = new Map([['user_id', '1']])
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: key => store.get(key) ?? null, setItem: (key, val) => store.set(key, val)
  } })
  try {
    const make = (key = 'issues', columns = fields) => useDataGrid({ fields: columns, items, key, pin: 'id' })
    const grid = make()
    grid.move('action', 'name')
    grid.resize(grid.columns[0], 999)
    grid.setPin('name')
    grid.setDensity('compact')
    await nextTick()
    assert.deepEqual(make().layout.map(col => col.key), ['name', 'id', 'action'])
    assert.equal(make().totalWidth, 640 + 165 + 124)
    assert.equal(make().density, 'compact')
    assert.equal(make('others').pin, 'id')
    assert.equal(make('issues', [fields[0]]).pin, '')
    store.set('user_id', '2')
    assert.equal(make().density, 'normal')
    store.set('user_id', '1')
    grid.reset()
    await nextTick()
    assert.equal(make().totalWidth, 110 + 165 + 124)
    assert.deepEqual(make().layout.map(col => col.key), ['id', 'name', 'action'])
  } finally {
    if (original) Object.defineProperty(globalThis, 'localStorage', original)
    else delete globalThis.localStorage
  }
})
