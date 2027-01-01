<template>
  <main class="desk duty" :aria-busy="busy">
    <header class="welcome">
      <div>
        <div class="eyebrow">管理系统 <span>审核职责分配</span></div>
        <h1>工作台管理</h1>
        <p>只调整管理人员工作台的待确认问题、待审核问题和亮点提醒，不改变原有查看和审核权限。</p>
      </div>
      <button class="refresh" type="button" :disabled="busy" @click="reload">刷新</button>
    </header>
    <div v-if="error" class="panel error" role="alert">{{ error }}</div>
    <div v-if="model && !model.managers.length" class="empty panel">暂无启用的督导组管理人员账号</div>
    <div v-if="manager" class="assignment-grid">
      <aside class="panel">
        <div class="row"><h2>督导组管理人员</h2><small>{{ model.managers.length }} 人</small></div>
        <input v-model="search" type="search" aria-label="查找管理人员" placeholder="搜索姓名或账号" />
        <div class="people">
          <button v-for="p in matches" :key="p.id" type="button" :disabled="busy"
            :aria-pressed="manager.id === p.id" @click="choose(p)">
            <strong>{{ p.name }}</strong>
            <span>{{ p.table_ids.length ? p.table_ids.length + ' 张表' : '全部' }}</span>
            <small>{{ p.username }}</small>
          </button>
          <p v-if="!matches.length" class="empty">未找到管理人员</p>
        </div>
      </aside>
      <section class="panel">
        <div class="row"><h2>{{ manager.name }} 的审核分工</h2><span class="badge">{{ mode === 'all' ? '全部可见检查表' : '已选择 ' + selected.length + ' 张' }}</span></div>
        <div class="modes">
          <button type="button" :aria-pressed="mode === 'all'" :disabled="busy" @click="mode = 'all'">
            <strong>全部可见检查表</strong><small>默认范围，新增检查表也会纳入</small>
          </button>
          <button type="button" :aria-pressed="mode === 'some'" :disabled="busy" @click="mode = 'some'">
            <strong>指定检查表</strong><small>按表分工，包含该表所有版本</small>
          </button>
        </div>
        <p class="note">同一张检查表可由多人共同跟进。停用表仍可分配，以便处理历史遗留事项。</p>
        <div v-for="group in groups" :key="group.label" class="table-group">
          <div class="row"><h3>{{ group.label }}</h3><small>{{ group.items.length }} 张</small></div>
          <div class="table-choices">
            <label v-for="item in group.items" :key="item.id"
              :class="{ checked: mode === 'some' && selected.includes(item.id) }">
              <input type="checkbox" :checked="mode === 'all' || selected.includes(item.id)"
                :disabled="busy || mode === 'all'" @change="toggle(item.id)" />
              {{ item.table_name }} <small v-if="!item.is_active">停用</small>
            </label>
          </div>
        </div>
        <footer>
          <span role="status">{{ notice || (invalid ? '请至少选择一张表，或切换回全部范围。' : dirty ? '有未保存的修改' : '当前分工已生效') }}</span>
          <button type="button" class="refresh" :disabled="busy || !dirty" @click="reset">撤销修改</button>
          <button type="button" class="action" :disabled="busy || invalid || !dirty" @click="save">{{ busy ? '保存中…' : '保存分工' }}</button>
        </footer>
      </section>
    </div>
    <p v-else-if="busy" role="status">正在读取分工…</p>
  </main>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import axios from 'axios'
import '../workbench.css'

const model = ref(null), current = ref(null), search = ref(''), selected = ref([]), mode = ref('all')
const busy = ref(false), error = ref(''), notice = ref('')
const manager = computed(() => model.value?.managers.find(p => p.id === current.value))
const matches = computed(() => model.value.managers.filter(p =>
  (p.name + ' ' + p.username).toLowerCase().includes(search.value.trim().toLowerCase())))
const groups = computed(() => ['offline', 'online'].map(value => ({
  label: value === 'online' ? '视频检查' : '现场检查',
  items: model.value.tables.filter(t => (t.checklist_mode || 'offline') === value),
})))
const ids = computed(() => mode.value === 'all' ? [] : [...selected.value].sort((a,b) => a-b))
const invalid = computed(() => mode.value === 'some' && !selected.value.length)
const dirty = computed(() => !!manager.value && (invalid.value || ids.value.join() !== manager.value.table_ids.join()))
watch([mode, selected], () => { notice.value = '' }, { flush: 'sync' })

function reset() {
  selected.value = [...(manager.value?.table_ids || [])]
  mode.value = selected.value.length ? 'some' : 'all'
  error.value = ''
}
function toggle(id) {
  selected.value = selected.value.includes(id) ? selected.value.filter(i => i !== id) : [...selected.value, id]
}
function discard() {
  return !dirty.value || window.confirm('分工修改尚未保存，放弃本次修改？')
}
function choose(p) {
  if (p.id === current.value || !discard()) return
  current.value = p.id
  reset()
}
async function submit(save) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try {
    const api = '/api/management/workbench'
    const result = save
      ? await axios.put(api + '/' + current.value, { previous: manager.value.table_ids, table_ids: ids.value })
      : await axios.get(api)
    model.value = result.data
    if (!manager.value) current.value = model.value.managers[0]?.id
    reset()
    if (save) notice.value = '分工已保存，工作台刷新后生效。'
  } catch (e) {
    error.value = e.response?.data?.error || '分工读取或保存失败，请重试。'
  } finally {
    busy.value = false
  }
}
function save() { if (!invalid.value && dirty.value) submit(true) }
function reload() { if (discard()) submit(false) }
onMounted(reload)
onBeforeRouteLeave(discard)
</script>
