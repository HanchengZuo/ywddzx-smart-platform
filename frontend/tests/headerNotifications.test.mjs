import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'
import { nextTick, ref } from 'vue'
import { notificationMessageId } from '../src/utils/notificationTarget.js'

const source = readFileSync(new URL('../src/components/HeaderNotifications.vue', import.meta.url), 'utf8')
const id = '01234567-89ab-cdef-0123-456789abcdef'
const { descriptor } = parse(source)
const script = compileScript(descriptor, { id: 'header-notifications', genDefaultAs: 'component' })
const body = script.content.replace(/^import .*\n/gm, '')

function setup({ get, post }) {
  let token = 'first-session', dispose, api
  const events = []
  const env = { ref, nextTick, notificationMessageId, businessNotificationPath: () => '',
    onBeforeUnmount: f => { dispose = f }, axios: { get, post }, getStoredAuthToken: () => token }
  const component = new Function(...Object.keys(env), body + '\nreturn component')(...Object.values(env))
  const state = component.setup({}, {
    expose: value => { api = value },
    emit: (...args) => events.push(args),
  })
  const dialog = { open: false, showModal() { this.open = true }, close() { this.open = false; state.reset() } }
  state.dialog.value = dialog
  return { state, api, events, dialog, dispose, switchSession: () => { token = 'second-session' } }
}
const flush = async () => { for (let i = 0; i < 15; i++) await Promise.resolve() }

test('header dialog compiles and notification history no longer has a manual read action', () => {
  const template = compileTemplate({ source: descriptor.template.content, id: 'header-notifications',
    compilerOptions: { bindingMetadata: script.bindings } })
  assert.deepEqual(template.errors, [])
  const center = readFileSync(new URL('../src/views/NotificationsView.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(center, /标为已读|@click="mark/)
  assert.match(center, /item.kind === 'test' && !item.confirmed_at/)
})

test('the viewed batch is acknowledged after rendering, and remains on screen until closed', async () => {
  let complete, loaded = 0
  const s = setup({
    get: async (path) => {
      assert.equal(path, '/api/notifications/unread')
      return { data: { items: loaded++ ? [] : [{ id, title: '通知内容' }] } }
    },
    post: (path, payload) => {
      assert.equal(path, '/api/notifications/unread/read')
      assert.deepEqual(payload.ids, [id])
      assert.equal(s.state.items.value[0].title, '通知内容')
      assert.equal(s.dialog.open, true)
      return new Promise(resolve => { complete = resolve })
    },
  })
  s.api.open()
  await flush()
  complete({ data: { success: true, unread: 0 } })
  await flush()
  assert.deepEqual(s.events.at(-1), ['unread', 0, true])
  assert.equal(s.state.items.value[0].id, id)
  s.dialog.close()
  assert.deepEqual(s.state.items.value, [])
  s.api.open()
  await flush()
  assert.deepEqual(s.events.at(-1), ['unread', 0, false])
})

test('closing or switching accounts during the initial fetch does not acknowledge unseen messages', async () => {
  for (const action of ['close', 'switch']) {
    let resolve, posted = 0
    const s = setup({ get: () => new Promise(done => { resolve = done }), post: async () => { posted++ } })
    s.api.open()
    if (action === 'close') s.dialog.close()
    else s.switchSession()
    resolve({ data: { items: [{ id }] } })
    await flush()
    assert.equal(posted, 0)
    assert.deepEqual(s.state.items.value, [])
  }
})

test('acknowledgement failure keeps the notice visible and retry syncs only the same message', async () => {
  const ids = []
  const s = setup({
    get: async () => ({ data: { items: [{ id }] } }),
    post: async (_path, request) => {
      ids.push(request.ids)
      if (ids.length === 1) throw new Error('timeout')
      return { data: { success: true, unread: 1 } }
    },
  })
  s.api.open()
  await flush()
  assert.equal(s.events.some(event => event[0] === 'unread'), false)
  assert.equal(s.state.items.value.length, 1)
  assert.match(s.state.error.value, /未能同步/)
  await s.state.retry()
  assert.deepEqual(ids, [[id], [id]])
  assert.deepEqual(s.events.at(-1), ['unread', 1, true])
})
