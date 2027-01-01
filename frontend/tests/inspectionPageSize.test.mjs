import test from 'node:test'
import assert from 'node:assert/strict'
import axios from 'axios'
import { effectScope, ref } from 'vue'
import { useInspectionPageSize } from '../src/composables/useInspectionPageSize.js'

function mount(t, list, mobile) {
  const scope = effectScope()
  t.after(() => scope.stop())
  return scope.run(() => useInspectionPageSize(list, mobile))
}

test('page sizes restore before loading, are saved in order, and are not overwritten by resize', async t => {
  const sizes = { issues: 50, 'issues-mobile': 10, records: 100 }
  const writes = []
  const storage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => '7' } })
  t.after(() => {
    if (storage) Object.defineProperty(globalThis, 'localStorage', storage)
    else delete globalThis.localStorage
  })
  t.mock.method(axios, 'get', async () => ({ data: { sizes } }))
  t.mock.method(axios, 'put', async (_, payload) => {
    writes.push(payload)
    sizes[payload.list_key] = payload.page_size
  })
  const mobile = ref(false)
  const list = mount(t, 'issues', mobile)
  await list.startWithPageSize(() => assert.equal(list.pageSize.value, 50))
  mobile.value = true
  assert.equal(list.pageSize.value, 10)
  list.pageSize.value = 100
  assert.equal(list.pageSize.value, 10)
  list.pageSize.value = 5
  list.pageSize.value = 20
  mobile.value = false
  assert.equal(list.pageSize.value, 50)
  const records = mount(t, 'records')
  await records.startWithPageSize(() => assert.equal(records.pageSize.value, 100))
  assert.deepEqual(writes, [
    { list_key: 'issues-mobile', page_size: 5 },
    { list_key: 'issues-mobile', page_size: 20 },
  ])
  mobile.value = true
  const reopened = mount(t, 'issues', mobile)
  await reopened.startWithPageSize(() => assert.equal(reopened.pageSize.value, 20))
})

test('a failed preferences request does not block the list or change defaults', async t => {
  t.mock.method(axios, 'get', async () => { throw new Error('offline') })
  const list = mount(t, 'review', ref(true))
  const loads = []
  await list.startWithPageSize(() => loads.push(list.pageSize.value))
  assert.deepEqual(loads, [5])
})
