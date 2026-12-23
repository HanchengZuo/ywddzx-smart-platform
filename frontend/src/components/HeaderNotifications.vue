<template>
  <Teleport to="body">
    <dialog ref="dialog" id="header-notifications" class="inbox-popover" :style="placement" aria-labelledby="header-inbox-title"
      @close="reset" @click.self="close">
      <section class="inbox-sheet">
        <header class="inbox-heading">
          <div>
            <h2 id="header-inbox-title">未读通知</h2>
            <p>打开查看后自动标为已读</p>
          </div>
          <button type="button" class="inbox-close" aria-label="关闭通知" autofocus @click="close">×</button>
        </header>
        <p v-if="loading" class="inbox-empty" role="status">正在读取未读通知…</p>
        <p v-else-if="error && !items.length" class="inbox-empty" role="alert">{{ error }}</p>
        <p v-else-if="!items.length" class="inbox-empty" role="status">没有新的未读通知。</p>
        <ul v-if="items.length" class="inbox-items" aria-label="本批通知">
          <li v-for="item in items" :key="item.id">
            <article>
              <div class="inbox-item-meta"><span>{{ item.sender_name || '系统通知' }}</span><time>{{ formatTime(item.created_at) }}</time></div>
              <h3>{{ item.title }}</h3>
              <p>{{ item.body }}</p>
              <button v-if="item.source === 'daily_schedule'" type="button" class="inbox-action" @click="openAgenda">查看今日安排</button>
              <RouterLink v-else-if="businessNotificationPath(item)" :to="businessNotificationPath(item)"
                class="inbox-action" @click="close">{{ item.action_path === '/feedback' ? '查看反馈' : '前往办理' }}</RouterLink>
            </article>
          </li>
        </ul>
        <footer v-if="items.length || error" class="inbox-foot">
          <span v-if="error && items.length" role="alert">{{ error }}</span>
          <span v-else-if="submitting" role="status">正在同步已读状态…</span>
          <span v-else-if="items.length" role="status">本批已读<span v-if="remaining"> · 还有 {{ remaining }} 条未读</span></span>
          <button v-if="error" type="button" @click="retry">重试</button>
          <button v-else-if="remaining && !submitting && !loading" type="button" @click="load">查看下一批</button>
        </footer>
      </section>
    </dialog>
  </Teleport>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref } from 'vue'
import axios from 'axios'
import { getStoredAuthToken } from '../utils/authSession'
import { businessNotificationPath, notificationMessageId } from '../utils/notificationTarget'

const emit = defineEmits(['unread', 'visibility'])
const dialog = ref(null)
const items = ref([])
const loading = ref(false)
const submitting = ref(false)
const remaining = ref(0)
const error = ref('')
const placement = ref({})
let anchor
let controller, serial = 0, disposed = false

const timeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
const formatTime = (value) => {
  const date = new Date(value)
  return value && Number.isFinite(date.getTime()) ? timeFormatter.format(date) : ''
}
const validSession = token => !disposed && token && token === getStoredAuthToken()

async function acknowledge(token, ids) {
  submitting.value = true
  error.value = ''
  try {
    const { data } = await axios.post('/api/notifications/unread/read', { ids }, { timeout: 10000 })
    if (!validSession(token)) return
    if (data.success !== true || !Number.isInteger(data.unread) || data.unread < 0)
      throw new Error('Invalid unread response')
    remaining.value = data.unread
    emit('unread', data.unread, true)
  } catch {
    if (validSession(token) && dialog.value?.open) error.value = '已读状态未能同步，请重试。'
  } finally {
    submitting.value = false
  }
}
async function load() {
  if (!dialog.value?.open || loading.value || submitting.value) return
  const token = getStoredAuthToken()
  const ticket = ++serial
  controller = new AbortController()
  dialog.value.scrollTop = 0
  loading.value = true
  items.value = []
  remaining.value = 0
  error.value = ''
  try {
    const { data } = await axios.get('/api/notifications/unread', { signal: controller.signal, timeout: 10000 })
    if (!validSession(token) || ticket !== serial || !dialog.value?.open) return
    if (!Array.isArray(data.items) || data.items.length > 20 || data.items.some(item => !notificationMessageId(item?.id)))
      throw new Error('Invalid unread items')
    items.value = data.items
    loading.value = false
    if (!items.value.length) return emit('unread', 0, false)
    await nextTick()
    if (validSession(token) && ticket === serial && dialog.value?.open)
      await acknowledge(token, data.items.map(item => item.id))
  } catch (err) {
    if (validSession(token) && ticket === serial && dialog.value?.open)
      error.value = err.response?.data?.error || '未能读取通知，请重试。'
  } finally {
    if (ticket === serial) loading.value = false
  }
}
function positionAtTrigger() {
  if (!anchor) return
  const rect = anchor.getBoundingClientRect()
  if (!rect.width) return close()
  const top = Math.min(Math.max(rect.bottom + 8, 12), Math.max(12, window.innerHeight - 160))
  placement.value = {
    '--inbox-top': `${top}px`,
    '--inbox-right': `${Math.max(12, window.innerWidth - rect.right)}px`,
  }
}
function open(trigger) {
  if (!dialog.value || dialog.value.open || submitting.value || !getStoredAuthToken()) return
  reset()
  anchor = trigger
  positionAtTrigger()
  dialog.value.showModal()
  if (anchor) window.addEventListener('resize', positionAtTrigger)
  emit('visibility', true)
  load()
}
function reset() {
  if (dialog.value?.open) return
  if (anchor) window.removeEventListener('resize', positionAtTrigger)
  anchor = null
  serial++
  controller?.abort()
  items.value = []
  remaining.value = 0
  error.value = ''
  loading.value = false
  emit('visibility', false)
}
const close = () => dialog.value?.close()
const retry = () => items.value.length
  ? acknowledge(getStoredAuthToken(), items.value.map(item => item.id))
  : load()
const openAgenda = () => {
  close()
  window.dispatchEvent(new Event('inspection-tasks-open'))
}
onBeforeUnmount(() => {
  disposed = true
  controller?.abort()
  if (anchor) window.removeEventListener('resize', positionAtTrigger)
  close()
  emit('visibility', false)
})
defineExpose({ open })
</script>

<style scoped>
.inbox-popover {
  --inbox-top: 70px; --inbox-right: 20px;
  position: fixed; inset: var(--inbox-top) var(--inbox-right) auto auto; margin: 0; padding: 0;
  width: min(414px, calc(100vw - var(--inbox-right) - 12px)); max-width: none;
  max-height: min(590px, calc(100dvh - var(--inbox-top) - 12px));
  overflow: auto; overscroll-behavior: contain; border: 1px solid #cbdde4; border-radius: 16px;
  background: #fff; color: #183b50; box-shadow: 0 18px 48px #16364936;
}
.inbox-popover::backdrop { background: #142b3c19; }
.inbox-heading, .inbox-foot {
  display: flex; gap: 12px; justify-content: space-between; align-items: center;
  background: #f4f9f9; padding: 14px 17px;
}
.inbox-heading { position: sticky; z-index: 1; top: 0; border-bottom: 1px solid #dae8eb; }
.inbox-heading h2 { font-size: 17px; margin: 0; }
.inbox-heading p, .inbox-foot { margin: 3px 0 0; font-size: 12px; color: #4e6776; }
.inbox-close, .inbox-foot button {
  padding: 5px 10px; border: 1px solid #bdcfda; border-radius: 8px; background: #fff;
  color: #234b5b; font: inherit; font-weight: 650; cursor: pointer;
}
.inbox-close { min-width: 34px; min-height: 34px; font-size: 19px; line-height: 1; }
.inbox-items { margin: 0; padding: 0 17px; list-style: none; }
.inbox-items li { padding: 14px 0; border-bottom: 1px solid #e4eef0; }
.inbox-items li:last-child { border: 0; }
.inbox-item-meta { display: flex; gap: 6px 12px; flex-wrap: wrap; justify-content: space-between; color: #4e6776; font-size: 12px; }
.inbox-item-meta time { font-variant-numeric: tabular-nums; }
.inbox-items h3 { font-size: 14px; margin: 5px 0; overflow-wrap: anywhere; }
.inbox-items p { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; line-height: 1.65; margin: 0; }
.inbox-action { display: inline-block; background: #eaf5f2; color: #116052; border: 0; border-radius: 6px; padding: 5px 9px; margin-top: 8px; font: inherit; font-size: 12px; font-weight: 650; cursor: pointer; }
.inbox-foot { margin: 0; border-top: 1px solid #dae8eb; }
.inbox-foot button { flex-shrink: 0; }
.inbox-empty { margin: 0; padding: 18px; color: #4e6776; font-size: 13px; }
@media (max-width: 560px) {
  .inbox-popover { inset-inline: 10px; width: auto; }
}
</style>
