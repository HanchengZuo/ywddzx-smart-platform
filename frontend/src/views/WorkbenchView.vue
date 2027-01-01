<template>
  <main class="desk" :aria-busy="loading">
    <section v-if="roles.length" class="perspective">
      <strong>工作台视角</strong>
      <ElSelect :model-value="role" aria-label="预览角色" @change="switchRole">
        <ElOption label="系统管理员" value="root" />
        <ElOption v-for="r in roles" :key="r.role" :label="r.label" :value="r.role" />
      </ElSelect>
      <ElSelect v-if="role !== 'root'" :model-value="target" filterable placeholder="选择预览账号"
        aria-label="预览账号" no-data-text="该角色暂无启用账号" no-match-text="无匹配账号"
        @change="id => { target = id; load() }">
        <ElOption v-for="p in people" :key="p.id" :label="personLabel(p)" :value="p.id" />
      </ElSelect>
      <span v-if="role !== 'root'">只读预览 · 不切换登录身份</span>
      <button v-if="role !== 'root'" type="button" @click="switchRole('root')">退出预览</button>
    </section>

    <header class="welcome">
      <svg class="sky" viewBox="0 0 480 160" fill="none" aria-hidden="true">
        <circle cx="294" cy="87" r="68" fill="#fff" opacity=".52"/>
        <path d="M0 127H90V96h15V79h21v48h14V97h32V59h28v68h90V69h20v-8h11v66h34V90h19v37h106" stroke="#aad2df"/>
        <path d="M26 139h414m-363 9h226m-98-10V73h14v65m108 0V73h14v65" stroke="#70aaba" stroke-width="3"/>
        <path d="m151 61 65-25 181 7-52 25z" fill="#fff" stroke="#64a7b2" stroke-width="2"/>
        <path d="m151 61 194 7 52-25v12l-52 26-194-8z" fill="#4895a4"/>
        <path d="m151 65 194 7 52-25" stroke="#afefe3" stroke-width="3"/>
        <path d="M240 137v-33q0-5 5-5h13q5 0 5 5v33m0-29c15 0 0 22 12 22s0-25 4-31l-6-6m-29 15h15" stroke="#4f95a5" stroke-width="3"/>
        <path d="M123 138v-23m270 23v-29" stroke="#7eafbb" stroke-width="4"/>
        <path d="M123 124c-36-24 9-64 9-22 25-4 8 23-9 22M392 123c-35-4-21-35-10-26 6-48 47 10 10 26" fill="#a0d8d1"/>
      </svg>
      <div>
        <div class="eyebrow">{{ dateText }}<span v-if="data">{{ data.label }}{{ data.scope ? ' · ' + data.scope : '' }}</span></div>
        <h1>我的工作台</h1>
        <p v-if="data">{{ data.name }}，{{ intro }}</p>
        <p v-else-if="loading" role="status">正在汇总今日任务…</p>
      </div>
      <div class="controls">
        <button v-if="role === 'root' || target" type="button" class="refresh" :disabled="loading" @click="load">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6v5h-5M20 11a8 8 0 1 0-2 7"/></svg>
          {{ loading ? '更新中' : '刷新' }}
        </button>
        <small v-if="updated && data">{{ updated }} 更新</small>
      </div>
    </header>
    <div v-if="error" class="panel error" role="alert">{{ error }} <button type="button" @click="load">重新加载</button></div>
    <div v-else-if="role !== 'root' && !target" class="panel empty">该角色暂无启用账号，无法确定业务范围。请切换其他角色。</div>
    <template v-if="data">
      <div class="bar">
        <h2>今日事项</h2>
        <div v-if="!data.preview" class="links">
          <RouterLink v-for="link in data.links" :key="link.path" :to="link.path">{{ link.label }} <b>↗</b></RouterLink>
        </div>
      </div>
      <section class="queues" aria-label="我的工作事项" :style="{ '--columns': columns }">
        <button v-for="q in data.queues" :key="q.key" type="button" class="queue" :class="q.tone"
          :disabled="data.preview" @click="follow(q)">
          <span class="row"><span class="glyph"><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons[q.key]" /></svg></span>
            <strong>{{ q.label }}</strong><span v-if="!data.preview" class="arrow">›</span>
          </span>
          <span class="amount"><b>{{ format(q.count) }}</b> {{ q.unit }}</span>
          <small>{{ q.hint }}</small>
        </button>
        <div v-if="!data.queues.length" class="panel empty">当前账号尚未开放相关业务清单。</div>
      </section>

      <div class="sections">
        <section v-if="data.audits" class="panel">
          <div class="row"><h2>审核与跟进</h2><strong class="badge">{{ data.responsibilities.length ? '负责 ' + data.responsibilities.length + ' 张表' : '全部可见检查表' }}</strong></div>
          <details v-if="data.responsibilities.length" class="scope">
            <summary>查看负责的检查表 · 含历史版本</summary>
            <span v-for="t in data.responsibilities" :key="t">{{ t }}</span>
          </details>
          <p v-else class="note">按检查人确认进度区分，待确认问题暂不能审核。</p>
          <div v-if="data.audits.length" class="ledger">
            <div class="audit labels" :style="{ '--fields': auditColumns.length }"><span>检查表</span><span v-for="col in auditColumns" :key="col.key">{{ col.title }}</span></div>
            <div v-for="r in data.audits" :key="r.name" class="audit" :style="{ '--fields': auditColumns.length }">
              <strong>{{ r.name }}</strong>
              <button v-for="col in auditColumns" :key="col.key" type="button" :class="col.queue.tone"
                :disabled="data.preview || !r[col.key]" :aria-label="r.name + col.title + r[col.key] + '条'"
                @click="follow(col.queue, r.name)">{{ r[col.key] || '0' }}</button>
            </div>
          </div>
          <p v-else class="empty">当前没有待确认或待审核的事项</p>
        </section>

        <section v-if="data.team" ref="teamPanel" class="panel" tabindex="-1">
          <div class="row"><h2>团队巡检进度</h2><span class="badge">今日派工 {{ data.team.today }} 项</span></div>
          <div class="overview">
            <div class="ring" :style="{ '--filled': percent(data.team.completed, data.team.today - data.team.exempted) + '%' }">
              <strong>{{ data.team.today > data.team.exempted ? percent(data.team.completed, data.team.today - data.team.exempted) + '%' : '暂无' }}</strong>
              <small>今日完成率</small>
            </div>
            <div class="figures">
              <span>今日完成<b>{{ data.team.completed }}</b></span>
              <span>今日未完成<b>{{ data.team.pending }}</b></span>
              <span>今日免检<b>{{ data.team.exempted }}</b></span>
              <span>往期未完成<b>{{ data.team.backlog }}</b></span>
            </div>
          </div>
          <p class="note">按人员的检查表任务计数，免检不计入完成率，往期范围沿用排班设置。</p>
          <div v-if="data.members?.length" class="ledger">
            <div class="person labels"><span>未完成任务</span><span>今日剩余</span><span>往期剩余</span></div>
            <div v-for="person in data.members" :key="person.id" class="person">
              <strong>{{ person.name }}</strong><span>{{ person.pending }}</span><span>{{ person.backlog }}</span>
            </div>
          </div>
        </section>

        <section v-if="data.tasks" class="panel" :class="{ wide: data.team && data.audits }">
          <div class="row"><h2>我的派工</h2><strong class="badge">今日档期 · {{ data.availability }}</strong></div>
          <p class="note">现场有记录即完成，视频须检查人确认。免检项单独列示。</p>
          <div v-if="data.tasks.length" class="ledger">
            <div v-for="task in data.tasks" :key="[task.day, task.station, task.mode].join(':')" class="assignment">
              <div><strong>{{ task.station }}</strong><small>{{ task.day === data.day ? '今天' : task.day }} · {{ task.mode === 'online' ? '视频' : '现场' }}</small></div>
              <div><strong>{{ task.pending ? '还剩 ' + task.pending + ' 项' : '已办结' }}</strong>
                <small>共 {{ task.total }} 项{{ task.unconfirmed ? ' · 待确认 ' + task.unconfirmed : '' }}{{ task.exempted ? ' · 免检 ' + task.exempted : '' }}</small>
              </div>
            </div>
          </div>
          <p v-else class="empty">暂无今日派工和往期未完成任务</p>
          <button v-if="!data.preview" type="button" class="action" @click="inbox">打开今日安排 <b>↗</b></button>
        </section>

        <section v-if="data.distribution" class="panel">
          <div class="row"><h2>整改进度与问题分布</h2><span class="badge">按检查表</span></div>
          <div class="legend">
            <span v-for="s in stages" :key="s.key"><i :style="{ background: s.color }"></i>{{ s.label }} <b>{{ format(total(s.key)) }}</b></span>
          </div>
          <div v-for="r in data.distribution" :key="r.name" class="chart">
            <div class="row"><strong>{{ r.name }}</strong><small>{{ format(r.pending + r.review + r.closed) }} 条</small></div>
            <div class="stack"><i v-for="s in stages" :key="s.key" :style="{ flex: r[s.key], background:s.color }"></i></div>
            <div class="breakdown"><span v-for="s in stages" :key="s.key">{{ s.label }} {{ format(r[s.key]) }}</span></div>
          </div>
          <p v-if="!data.distribution.length" class="empty">暂无可统计的问题</p>
          <p class="note">按可见范围累计统计已签收待整改、各环节待复核与已闭环问题，不含待签名、申诉中及站级无法整改。</p>
        </section>

        <section v-if="data.distribution || (data.tasks && !data.team)" class="panel">
          <div class="row"><h2>优先跟进</h2><span class="badge">截至今日</span></div>
          <div v-if="data.aged != null" class="focus">
            <strong>提交整改已满 7 天</strong>
            <b>{{ format(data.aged) }} 条</b>
            <p>当前待复核中，自站点提交整改起已满 7 个自然日。仅作提醒，不代表复核逾期。</p>
          </div>
          <div v-if="data.distribution" class="focus">
            <strong>登记已满 7 天仍待整改</strong>
            <b>{{ format(total('aging')) }} 条</b>
            <p>从问题登记日算起，不等同于站点收到问题后的整改时长。</p>
          </div>
          <div v-if="data.deadlines" class="focus">
            <strong>按流程时限已逾期</strong><b>{{ data.deadlines.sign + (data.deadlines.appeal || 0) }} 项</b>
            <p>有问题的签名验收记录 {{ data.deadlines.sign }} 张<span v-if="data.deadlines.appeal != null"> · 申诉审核 {{ data.deadlines.appeal }} 条</span>。仅统计已启用时限且仍未处理的事项。</p>
          </div>
          <div v-if="data.tasks" class="focus">
            <strong>已登记，待视频确认</strong><b>{{ unconfirmed }} 项</b>
            <p>这些派工已有巡检记录，请核对参与人员的确认进度。</p>
          </div>
        </section>
      </div>
    </template>
  </main>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElSelect, ElOption } from 'element-plus'
import 'element-plus/es/components/select/style/css'
import axios from 'axios'
import './workbench.css'

const router = useRouter()
const teamPanel = ref(null)
const data = ref(null), loading = ref(false), updated = ref(''), error = ref('')
const roles = ref([]), role = ref('root'), target = ref(null)
const people = computed(() => roles.value.find(item => item.role === role.value)?.people || [])
const personLabel = p => [p.station, p.name].filter(Boolean).join(' · ') + '  #' + p.id
const format = n => n.toLocaleString('zh-CN')
const percent = (n, all) => all ? Math.round(n * 100 / all) : 0
const dateText = computed(() => new Date(data.value?.day ? data.value.day + 'T12:00:00+08:00' : Date.now())
  .toLocaleDateString('zh-CN', { timeZone: 'Asia/Shanghai', month: 'long', day: 'numeric', weekday: 'long' }))
const intro = computed(() => {
  const r = data.value.role
  if (r === 'supervisor') return '先核对今日派工，再处理需要你确认的记录。'
  if (r === 'station_manager') return '请先签收巡检记录，优先处理退回的整改事项。'
  if (r.startsWith('area_')) return '查看片区整改进度，跟进尚未办结的问题。'
  if (r === 'root' || r === 'supervisor_manager') return '关注待确认问题，及时处理问题和亮点审核。'
  return '查看本部门复核任务，跟进各检查表的整改进展。'
})
const columns = computed(() => {
  const n = data.value.queues.length
  return n > 4 && n !== 5 ? Math.ceil(n / 2) : Math.max(1, n)
})
const stages = [
  { key: 'pending', label: '待整改', color: '#eaa242' },
  { key: 'review', label: '待复核', color: '#457ace' },
  { key: 'closed', label: '已闭环', color: '#149887' },
]
const total = key => data.value.distribution.reduce((sum, r) => sum + r[key], 0)
const unconfirmed = computed(() => data.value.tasks.filter(r => r.mode === 'online').reduce((sum, r) => sum + r.unconfirmed, 0))
const auditColumns = computed(() => [
  ['waiting','待确认','waiting'], ['ready','待审核','audit'], ['highlights','亮点','highlights'],
].map(([key,title,id]) => ({key,title,queue:data.value.queues.find(q => q.key === id)})).filter(c => c.queue))
const icons = {
  team:'M9 4a4 4 0 1 0 .01 0M2 21v-2q0-5 7-5t7 5v2M16 4a4 4 0 0 1 0 8M18 15q4 1 4 6',
  audit:'M5 3h10l4 4v14H5z M9 13l2 2 4-5', waiting:'M12 3a9 9 0 1 0 .01 0M12 7v5l4 2',
  highlights:'m12 3 2.9 6 6.5 1-4.7 4.5 1.1 6.4-5.8-3-5.8 3 1.1-6.4-4.7-4.5 6.5-1z',
  today:'M3 5h18v16H3z M3 10h18M8 3v4m8-4v4M7 15h4', backlog:'M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l4 2',
  confirm:'M19 12v8H4V5h10M8 12l4 4L21 5', review:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6M7 10l2 2 4-4',
  sign:'M3 21h18M4 16l1-5 10-9 4 4L9 16zM13 4l4 4', rectify:'M4 3h16v18H4zM8 9h8m-8 6h4',
  returned:'M9 4 3 10l6 6M3 10h12a6 6 0 0 1 0 12', appeal:'M4 4h16v13H9l-5 4zM12 7v4m0 3v.1',
  progress:'M4 4v16h16M9 15v-4m5 4V5m5 10V8', follow:'M3 6h18M3 12h12m-12 6h10m3-2 2 2 4-5',
}
function inbox() { window.dispatchEvent(new Event('inspection-tasks-open')) }
function follow(q, table) {
  if (data.value.preview) return
  if (q.path === 'team') {
    teamPanel.value?.focus({ preventScroll: true })
    teamPanel.value?.scrollIntoView({ block: 'center' })
    return
  }
  if (q.path === 'inbox') return inbox()
  router.push({ path: q.path, query: table ? { ...q.query, tables: [table] } : q.query })
}
let requestId = 0, controller, timer
function switchRole(next) {
  role.value = next
  target.value = people.value[0]?.id || null
  load()
}
async function load(quiet = false) {
  const id = ++requestId
  controller?.abort()
  error.value = ''
  if (quiet !== true) data.value = null
  loading.value = false
  if (role.value !== 'root' && !target.value) return
  loading.value = true
  controller = new AbortController()
  try {
    const response = await axios.get('/api/workbench', {
      params: target.value ? { preview: target.value } : {}, signal: controller.signal,
    })
    if (id !== requestId) return
    data.value = response.data
    if (response.data.roles) roles.value = response.data.roles
    updated.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Shanghai' })
  } catch (e) {
    if (id === requestId) {
      data.value = null
      error.value = e.response?.data?.error || '工作台加载失败，请稍后重试。'
    }
  } finally {
    if (id === requestId) loading.value = false
  }
}
function refreshVisible() {
  if (!loading.value && !document.hidden && navigator.onLine) load(true)
}
onMounted(() => {
  load()
  timer = setInterval(refreshVisible, 180000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  requestId++
  controller?.abort()
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
})
</script>
