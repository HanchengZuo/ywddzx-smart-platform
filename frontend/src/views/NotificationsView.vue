<template>
  <div class="notification-page">
    <header class="notification-hero">
      <div>
        <span>公共功能 / NOTIFICATIONS</span>
        <h2>通知中心</h2>
        <p>一个账号，多台设备。授权后，系统消息可通过浏览器推送抵达。</p>
      </div>
      <div class="notification-refresh-control">
        <button
          class="notification-refresh"
          @click="refresh"
          :disabled="refreshing || busy"
          :aria-busy="refreshing"
        >
          <svg
            :class="{ spinning: refreshing }"
            width="17"
            height="17"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M20 7v5h-5M4 17v-5h5M19 12a7 7 0 0 0-12-5L4 10m16 4-3 3A7 7 0 0 1 5 12"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <span aria-live="polite">{{
            refreshing ? '正在同步' : refreshDone ? '状态已更新' : '刷新状态'
          }}</span>
        </button>
        <small v-if="lastUpdated">最近同步 {{ lastUpdated }}</small>
      </div>
    </header>
    <p v-if="error" class="notification-error" role="alert">{{ error }}</p>
    <p v-if="notice" class="notification-success" role="status">{{ notice }}</p>
    <section class="notification-surface">
      <header class="notification-section-title">
        <div>
          <h3>当前设备</h3>
          <p>同一浏览器资料仅为最后登录的账号接收推送，其他设备不受影响。</p>
        </div>
      </header>
      <div class="notification-device-state">
        <span :class="['notification-dot', { ready: device?.active }]" />
        <div>
          <strong>{{ pushDeviceStatus(device) }}</strong>
          <p>
            浏览器权限：{{ permissionLabel }} · 服务端：{{
              configured ? '已配置' : '待管理员配置 VAPID'
            }}
          </p>
        </div>
      </div>
      <p v-if="!configured" class="notification-error" role="status">
        服务器尚未完成推送身份配置，暂无法开通。请管理员完成配置后刷新状态，再为当前设备开启订阅。
      </p>
      <div class="notification-guidance">
        <strong>{{
          capability.code === 'ios_install_required' ? 'iPhone / iPad 开通指引' : '设备接收说明'
        }}</strong>
        <p>{{ capability.hint }}</p>
        <details class="notification-more">
          <summary>兼容性与隐私说明</summary>
          <p>
            关闭标签页后仍可推送；完全退出浏览器、断网、省电模式或系统拦截可能导致延迟或无法接收。华为及其他品牌手机请以实际能力检测和测试结果为准，不代表安装后必定可用。
          </p>
          <p>
            系统通知只展示办理提醒及适用的验收截止时间，不展示站名、问题描述等详情。点击后需登录查看正文。开启通知不会自动授权浏览器。
          </p>
        </details>
      </div>
      <div class="notification-actions">
        <button
          class="primary"
          :disabled="
            busy || refreshing || !configured || !pushReady || capability.code !== 'supported'
          "
          @click="enable"
        >
          开启 / 修复当前设备订阅</button
        ><button :disabled="busy || refreshing || !device?.active || !enabled" @click="testPush">
          发送测试通知
        </button>
      </div>
    </section>
    <section class="notification-surface">
      <header class="notification-section-title">
        <div>
          <h3>
            我的订阅设备 <small>{{ devices.length }}</small>
          </h3>
          <p>
            只展示有效订阅。删除后该设备不再接收新推送，其他设备不受影响；如需恢复，请在对应设备主动开启订阅。
          </p>
        </div>
      </header>
      <div class="notification-device-grid">
        <article v-for="entry in devices" :key="entry.id" class="notification-device">
          <strong
            >{{ entry.platform }} · {{ entry.browser }}
            <small v-if="entry.id === device?.id" class="notification-current-device"
              >当前设备</small
            ></strong
          ><span>{{ pushDeviceStatus(entry) }}</span
          ><small>最近连接 {{ formatTime(entry.last_seen_at) }}</small
          ><small>最近发送 {{ formatTime(entry.last_sent_at) }}</small>
          <p v-if="entry.last_error">{{ entry.last_error }}</p>
          <button
            class="notification-device-delete"
            :disabled="busy || refreshing"
            @click="deletingDevice = entry"
          >
            删除订阅
          </button>
        </article>
        <p v-if="!devices.length" class="notification-muted">
          暂无有效订阅设备，请在当前设备开启通知。停用及历史上报仍保留在管理记录中。
        </p>
      </div>
    </section>
    <Teleport to="body">
      <dialog
        ref="deleteDialog"
        class="notification-delete-dialog"
        aria-labelledby="notification-delete-title"
        @cancel.prevent="deletingDevice = null"
      >
        <h3 id="notification-delete-title">删除设备订阅？</h3>
        <p>{{ deletingDevice?.platform }} · {{ deletingDevice?.browser }}</p>
        <p>删除后此设备将不再接收新推送，其他设备不受影响。已经送达的通知不会撤回。</p>
        <footer>
          <button :disabled="busy" @click="deletingDevice = null">取消</button>
          <button class="notification-device-delete" :disabled="busy" @click="deleteSubscription">
            {{ busy ? '正在删除…' : '确认删除' }}
          </button>
        </footer>
        <p v-if="error" role="alert" class="notification-error">{{ error }}</p>
      </dialog>
    </Teleport>
    <section class="notification-surface">
      <header class="notification-section-title">
        <div>
          <h3>
            系统消息 <small>{{ unread }} 条未读</small>
          </h3>
          <p>这里保留消息历史；通过右上角「通知」查看未读消息时，系统会自动更新已读状态。</p>
        </div>
      </header>
      <article
        v-for="item in items"
        :key="item.id"
        class="notification-message"
        :id="'notification-' + item.id"
        tabindex="-1"
        :class="{ unread: !item.read_at, targeted: item.id === focusedMessage }"
      >
        <header>
          <h4>{{ item.title }}</h4>
          <span v-if="item.id === focusedMessage" class="notification-target-label">本次通知</span>
          <time>{{ formatTime(item.created_at) }}</time>
        </header>
        <p>{{ item.body }}</p>
        <div class="notification-delivery-tags">
          <span>服务已接收 {{ item.accepted }} 台</span
          ><span v-if="item.pending">待发送 / 重试 {{ item.pending }} 台</span
          ><span v-if="item.failed">失败 / 失效 / 跳过 {{ item.failed }} 台</span
          ><span v-if="item.confirmed_at" class="ok">本人已确认收到</span>
        </div>
        <footer>
          <small
            >{{ item.sender_name }} · {{ item.kind === 'test' ? '设备测试' : '系统通知' }}</small
          >
          <div>
            <button v-if="item.source === 'daily_schedule'" @click="openTodayArrangement">
              查看今日安排
            </button>
            <RouterLink
              v-if="businessNotificationPath(item)"
              :to="businessNotificationPath(item)"
              class="notification-action-link"
              >{{ item.action_path === '/feedback' ? '查看反馈' : '前往办理' }}</RouterLink
            >
            <button
              v-if="item.kind === 'test' && !item.confirmed_at"
              :disabled="busy || refreshing"
              @click="confirmTestDelivery(item)"
            >
              确认收到系统推送
            </button>
          </div>
        </footer>
      </article>
      <p v-if="!items.length" class="notification-empty">
        暂无系统消息，可以先发送一条当前设备测试通知。
      </p>
      <nav class="notification-pagination">
        <button :disabled="busy || refreshing || page <= 1" @click="changePage(-1)">上一页</button
        ><span>{{ page }} / {{ Math.max(1, Math.ceil(total / 20)) }}</span
        ><button :disabled="busy || refreshing || page * 20 >= total" @click="changePage(1)">
          下一页
        </button>
      </nav>
    </section>
  </div>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, ref, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { businessNotificationPath, notificationMessageId } from '../utils/notificationTarget'
import axios from 'axios'
import {
  pushCapability,
  isPushPrepared,
  pushDeviceStatus,
  currentDeviceKey,
  enableDevice,
  removeDevice,
  syncDevice,
  newRequestId,
} from '../utils/webPush'
import '../styles/notifications.css'
const route = useRoute()
const deletingDevice = ref(null),
  deleteDialog = ref(null)
watch(deletingDevice, async (value) => {
  await nextTick()
  if (value && !deleteDialog.value?.open) deleteDialog.value?.showModal()
  else if (!value) deleteDialog.value?.close()
})
const focusedMessage = ref('')
let resolvedMessage = ''
const items = ref([]),
  pushReady = ref(false),
  devices = ref([]),
  device = ref(null),
  enabled = ref(true),
  configured = ref(false),
  publicKey = ref(''),
  total = ref(0),
  unread = ref(0),
  page = ref(1),
  busy = ref(false),
  refreshing = ref(false),
  reading = ref(false),
  refreshDone = ref(false),
  lastUpdated = ref(''),
  error = ref(''),
  notice = ref('')
const capability = ref(pushCapability())
const permissionLabel = computed(
  () =>
    ({ granted: '已允许', denied: '已拒绝', default: '尚未授权' })[
      device.value?.permission || window.Notification?.permission
    ] || '不可用',
)
const formatTime = (value) =>
  value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '暂无'
let alive = true,
  timer,
  feedbackTimer,
  readController,
  readSerial = 0
async function read() {
  const serial = ++readSerial
  readController?.abort()
  readController = new AbortController()
  reading.value = true
  try {
    const options = { signal: readController.signal, timeout: 10000 }
    const target = notificationMessageId(route.query.message)
    const locate = target && target !== resolvedMessage
    const [inbox, allDevices] = await Promise.all([
      axios.get('/api/notifications', {
        ...options,
        params: { page: page.value, ...(locate ? { message: target } : {}) },
      }),
      axios.get('/api/notifications/devices', options),
    ])
    if (!alive || serial !== readSerial) return
    const data = inbox.data
    items.value = data.items
    total.value = data.total
    if (unread.value !== data.unread) {
      unread.value = data.unread
      window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
    }
    enabled.value = data.enabled
    configured.value = data.configured
    publicKey.value = data.public_key
    page.value = data.page || page.value
    devices.value = [
      ...new Map(
        allDevices.data.items.filter((entry) => entry.active).map((entry) => [entry.id, entry]),
      ).values(),
    ]
    lastUpdated.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
    if (locate) {
      resolvedMessage = target
      focusedMessage.value = data.focus_found ? target : ''
      if (!data.focus_found) notice.value = '该消息已不可用或不属于当前账号，请确认登录账号。'
      await nextTick()
      if (!alive || serial !== readSerial) return
      const element = document.getElementById('notification-' + target)
      if (data.focus_found && element) {
        element.scrollIntoView({ block: 'center', behavior: 'instant' })
        element.focus({ preventScroll: true })
      }
    }
  } finally {
    if (alive && serial === readSerial) reading.value = false
  }
}
async function action(operation) {
  if (busy.value || refreshing.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (err) {
    if (alive) error.value = err.response?.data?.error || err.message || '通知操作失败，请重试。'
  } finally {
    if (alive) busy.value = false
  }
}
async function refresh() {
  if (refreshing.value || busy.value) return
  refreshing.value = true
  refreshDone.value = false
  error.value = ''
  clearTimeout(feedbackTimer)
  try {
    capability.value = pushCapability()
    await read()
    const current = await syncDevice()
    if (!alive) return
    device.value = current
    pushReady.value = isPushPrepared()
    await read()
    refreshDone.value = true
    feedbackTimer = setTimeout(() => {
      refreshDone.value = false
    }, 2500)
  } catch (err) {
    if (alive && err.code !== 'ERR_CANCELED')
      error.value = err.response?.data?.error || err.message || '状态更新失败，请重试。'
  } finally {
    if (alive) refreshing.value = false
  }
}
const enable = () =>
  action(async () => {
    device.value = await enableDevice(publicKey.value)
    await axios.put('/api/notifications/preference', { enabled: true }, { timeout: 10000 })
    await read()
    notice.value = '当前设备已订阅，请发送测试通知确认实际接收。'
  })
const deleteSubscription = () =>
  action(async () => {
    const selected = deletingDevice.value
    if (!selected) return
    const current = selected.id === device.value?.id
    await removeDevice(selected.id, { current })
    if (!alive) return
    if (current) device.value = { ...device.value, active: false }
    deletingDevice.value = null
    await read()
    notice.value = '已删除该设备订阅，其他设备不受影响。'
  })
const testPush = () =>
  action(async () => {
    await axios.post(
      '/api/notifications/test',
      {
        device_key: currentDeviceKey(),
        request_id: newRequestId(),
      },
      { timeout: 10000 },
    )
    page.value = 1
    await read()
    notice.value = '测试通知已进入队列，通常30秒左右开始投递。收到系统通知后请确认。'
  })
const confirmTestDelivery = (item) =>
  action(async () => {
    await axios.post(`/api/notifications/${item.id}/confirm-delivery`, {}, { timeout: 10000 })
    await read()
  })
const refreshInboxAfterHeader = () => read().catch(() => {})
const changePage = (offset) => {
  if (busy.value || refreshing.value) return
  page.value += offset
  return action(read)
}
const openTodayArrangement = () => window.dispatchEvent(new Event('inspection-tasks-open'))
watch(
  () => route.query.message,
  () => {
    resolvedMessage = ''
    focusedMessage.value = ''
    action(read)
  },
)
onMounted(() => {
  window.addEventListener('header-notifications-read', refreshInboxAfterHeader)
  refresh()
  timer = setInterval(() => {
    if (!document.hidden && !busy.value && !refreshing.value && !reading.value)
      read().catch(() => {
        /* A background refresh preserves the last successful display. */
      })
  }, 15000)
})
onBeforeUnmount(() => {
  window.removeEventListener('header-notifications-read', refreshInboxAfterHeader)
  alive = false
  readSerial++
  readController?.abort()
  clearInterval(timer)
  clearTimeout(feedbackTimer)
})
</script>
