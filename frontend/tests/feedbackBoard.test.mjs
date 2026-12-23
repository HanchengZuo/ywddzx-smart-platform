import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { compileScript, parse } from '@vue/compiler-sfc'
import * as vue from 'vue'
import { createLatestRequest } from '../src/utils/latestRequest.js'

function setup(file, props = {}, overrides = {}, emit = () => {}) {
  const source = readFileSync(new URL(`../src/views/${file}.vue`, import.meta.url), 'utf8')
  const { descriptor } = parse(source)
  const script = compileScript(descriptor, { id: 'feedback', genDefaultAs: 'component' })
  const env = { ...vue, onMounted() {}, onBeforeUnmount() {}, createLatestRequest,
    useRoute: () => ({ query: {} }), useRouter: () => ({}), ...overrides }
  const names = [...new Set([...Object.keys(script.imports), 'localStorage'])]
  const js = script.content.replace(/^import .*$/gm, '')
  const component = new Function(...names, js + '\nreturn component')(...names.map(k => env[k]))
  return component.setup(props, { expose() {}, emit })
}

test('feedback notification opens the targeted thread on the current board and clears the link on close', async () => {
  const route = vue.reactive({ query: { other: 'keep' } })
  const board = setup('Feedback', {}, {
    localStorage: { getItem: () => null },
    useRoute: () => route, useRouter: () => ({ replace: ({ query }) => { route.query = query } }),
  })
  board.panel.value = { showModal() { this.open = true }, close() { this.open = false } }
  route.query.feedback_id = '42'
  await vue.nextTick()
  await vue.nextTick()
  assert.equal(board.panelId.value, 42)
  assert.equal(board.panel.value.open, true)
  await board.closePanel()
  assert.equal(route.query.feedback_id, undefined)
  assert.equal(route.query.other, 'keep')
})

test('feedback pages keep the current page, both ends and a bounded set of neighbours', () => {
  const props = vue.reactive({ pages: 1, page: 1, size: 5 })
  const events = []
  const pager = setup('feedback/FeedbackPager', props, {}, (...args) => events.push(args))
  assert.deepEqual(pager.numbers.value, [1])
  props.pages = 7
  assert.deepEqual(pager.numbers.value, [1,2,3,4,5,6,7])
  props.pages = 100
  props.page = 50
  assert.deepEqual(pager.numbers.value, [1,null,49,50,51,null,100])
  assert.equal(pager.start.value, 246)
  for (const invalid of [0, 50, 101, 3.5, NaN]) pager.go(invalid)
  props.busy = true
  pager.go(1)
  props.busy = false
  pager.go(100)
  assert.deepEqual(events, [['change', 100, 5]])
  props.page = 100
  assert.deepEqual(pager.numbers.value, [1,null,96,97,98,99,100])
})

test('board ignores stale responses and uses the server page and account-specific page size', async () => {
  const storage = new Map([['user_id','17']])
  const localStorage = { getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v) }
  const pending = []
  const axios = { get(url, config) {
    return new Promise(resolve => pending.push({ url, ...config, finish(page, id) {
      resolve({ data: {
        success: true, page, page_size: config.params.page_size, total_pages: 3, total: 42,
        summary: { total: 88 }, items: [{ id }], options: { feedback_types: [], modules: [] },
      } })
    }}))
  }}
  const board = setup('Feedback', {}, { axios, localStorage })
  const old = board.load(2)
  board.filters.module = '巡检系统'
  const latest = board.changePage(4, 20)
  assert.equal(pending[0].signal.aborted, true)
  assert.equal(pending[1].params.module, '巡检系统')
  assert.equal(pending[1].params.page_size, 20)
  pending[1].finish(3, 17)
  await latest
  pending[0].finish(2, 44)
  await old
  assert.equal(board.page.value, 3)
  assert.equal(board.items.value[0].id, 17)
  assert.equal(board.summary.value.total, 88)
  assert.equal(board.total.value, 42)
  assert.equal(setup('Feedback', {}, { localStorage }).pageSize.value, 20)
  storage.set('user_id', '18')
  assert.equal(setup('Feedback', {}, { localStorage }).pageSize.value, 10)
})
