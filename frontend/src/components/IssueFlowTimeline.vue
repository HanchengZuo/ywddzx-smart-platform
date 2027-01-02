<template>
  <section class="flow-timeline-card">
    <p v-if="loading">正在读取流转记录...</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <template v-else>
      <IssueProgressPanel v-if="progress" :progress="progress" :events="events" :compact="compact" />
      <header>
        <h4>问题流转记录 <small>共 {{ events.length }} 条</small></h4>
        <button v-if="compact && events.length > 1" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
          {{ expanded ? '仅看最新一条' : '展开全部' }}
        </button>
        <button v-if="expanded && events.length > 1" type="button" @click="recentFirst = !recentFirst">
          {{ recentFirst ? '↓ 最新在前' : '↑ 最早在前' }}
        </button>
      </header>
      <div v-if="expanded && groups.length > 1" class="filters" role="group" aria-label="筛选流转记录">
        <button v-for="name in ['全部', ...groups]" :key="name" type="button" :aria-pressed="filter === name"
          @click="filter = name">{{ name }}</button>
      </div>
      <ol>
        <li v-for="{ event, number } in visible" :key="event.id" :class="event.tone || 'info'">
          <span class="event-number">{{ number }}</span>
          <div class="event-top"><span class="stage-pill">{{ event.stage_label || '巡检流程' }}</span><time>{{ event.created_at || '时间未记录' }}</time></div>
          <div class="flow-event-heading"><strong>{{ event.action_label }}</strong></div>
          <p v-if="event.result && event.result !== event.action_label" class="event-result">处理结果：{{ rectificationResultLabel(event.result) }}</p>
          <div class="flow-event-meta"><span v-if="event.actor_department" class="actor-department">{{ event.actor_department }}</span>{{ event.action_type === 'review_submitted' ? '问题复核人员' : '操作人' }}：{{ event.actor_display_name }}<span v-if="event.round_no"> · 第 {{ event.round_no }} 轮整改复核</span></div>
          <div v-if="event.from_label || event.from_status" class="status-path"><span>{{ event.from_label || event.from_status }}</span><b>→</b><strong>{{ event.to_label || event.to_status }}</strong></div>
          <dl v-if="event.changes?.length" class="edit-list">
            <div v-for="change in event.changes" :key="change.label">
              <dt>{{ change.label }}<span v-if="change.action">{{ change.action }}</span></dt>
              <template v-if="!change.action">
                <dd><span>修改前</span><div>{{ change.before ?? '未填写' }}</div></dd>
                <dd><span>修改后</span><div>{{ change.after ?? '未填写' }}</div></dd>
              </template>
            </div>
          </dl>
          <p v-if="event.note" class="event-note"><span>{{ event.action_type === 'review_transferred_to_quality' ? '转交原因' : '处理说明' }}</span>{{ event.note }}</p>
          <p v-if="event.history_notice" class="history-notice">{{ event.history_notice }}</p>
          <button v-if="event.photo_path" class="flow-photo-thumb" type="button" :aria-label="`放大查看${event.action_label}照片`" @click="$emit('photo', event)">
            <img :src="resolvePhoto(event.photo_path)" :alt="`${event.action_label}照片`" loading="lazy" />
          </button>
        </li>
        <li v-if="!events.length">暂无流转记录</li>
      </ol>
    </template>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { rectificationResultLabel } from '../utils/issueWorkflow'
import { eventGroup } from '../utils/issueProgress'
import IssueProgressPanel from './IssueProgressPanel.vue'
const props = defineProps({
  loading: Boolean, error: String, progress: Object, compact: Boolean,
  events: { type: Array, default: () => [] },
  resolvePhoto: { type: Function, default: path => path },
})
defineEmits(['photo'])
const expanded = ref(!props.compact)
const recentFirst = ref(true)
const filter = ref('全部')
const groups = computed(() => [...new Set(props.events.map(eventGroup))])
watch(groups, values => { if (!values.includes(filter.value)) filter.value = '全部' })
const visible = computed(() => {
  if (!expanded.value && props.events.length) return [{ event: props.events.at(-1), number: props.events.length }]
  const rows = props.events.map((event, i) => ({ event, number: i + 1 }))
    .filter(({ event }) => filter.value === '全部' || eventGroup(event) === filter.value)
  return recentFirst.value ? rows.reverse() : rows
})
</script>
<style scoped>
.flow-timeline-card { padding: 16px; background: #f6f9fd; border: 1px solid #dce6f1; border-radius: 16px; font-size: 14px; white-space: normal; overflow-wrap: anywhere; }
header, .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 12px; }
header { justify-content: space-between; }
header button, .filters button { font: inherit; font-size: 12px; color: #3a5873; cursor: pointer; background: transparent; border: 1px solid transparent; padding: 6px; border-radius: 7px; }
.filters button { background: white; border-color: #dce6f1; }
.filters [aria-pressed=true], header button:hover { background: #e3f1fb; color: #144e85; border-color: #b3d2ed; font-weight: 600; }
.flow-event-meta,time { color: #64748b; font-size: 12px; }
h4 { margin: 0; font-size: 16px; }
h4 small { font-weight: 400; font-size: 12px; color: #64748b; }
ol { margin: 0 0 0 12px; padding: 0 0 0 24px; list-style: none; border-left: 2px solid #d1e1f1; }
li { --event-color: #2985be; position: relative; padding: 16px; margin-bottom: 18px; background: white; border: 1px solid #e2e8f0; border-radius: 12px; }
li.returned { --event-color: #c7463f; border-color: #f1ceca; } li.success { --event-color: #238668; }
.event-number { position: absolute; display: grid; place-items: center; left: -38px; top: 16px; width: 24px; height: 24px; background: var(--event-color); color: white; font-size: 12px; border-radius: 50%; }
.event-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.stage-pill { border-radius: 6px; padding: 4px 8px; background: #f0f5fa; color: var(--event-color); font-size: 12px; }
.status-path { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 12px 0; font-size: 13px; }.status-path span { color: #64748b; }.status-path strong { color: var(--event-color); }
.event-note { padding: 10px 12px; background: #f7f9fc; border-radius: 8px; font-size: 14px; }.event-note > span { display: block; color: #718096; font-size: 11px; margin-bottom: 4px; }.history-notice { color: #9a642c; font-size: 12px; }
.flow-event-heading { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.flow-event-meta { margin-top: 8px; }
.edit-list { margin: 12px 0 0; font-size: 13px; line-height: 1.6; }
.edit-list > div { padding: 10px 0; border-top: 1px solid #e2e8f0; }
.edit-list > div:last-child { padding-bottom: 0; }
.edit-list dt { font-weight: 700; }
.edit-list dt span { margin-left: 10px; color: #147367; }
.edit-list dd { display: grid; grid-template-columns: 3.6em minmax(0, 1fr); margin: 5px 0 0; color: #64748b; }
.edit-list dd div { white-space: pre-wrap; overflow-wrap: anywhere; }
.edit-list dd:last-child { color: #155e57; }
.actor-department { display: inline-block; margin-right: 8px; padding: 2px 7px; border-radius: 5px; color: #245973; background: #edf5f8; font-weight: 600; }
p { line-height: 1.65; overflow-wrap: anywhere; white-space: pre-wrap; margin: 8px 0; }
.flow-photo-thumb { display: block; width: 180px; max-width: 100%; height: 128px; padding: 4px; margin-top: 12px; background: #f6f9fd; border: 1px solid #dce6f1; border-radius: 10px; cursor: zoom-in; }
.flow-photo-thumb img { display: block; width: 100%; height: 100%; object-fit: contain; border-radius: 6px; }
.flow-photo-thumb:focus-visible { outline: 2px solid #2985be; outline-offset: 3px; }
li:last-child { margin-bottom: 0; }
@media(max-width:640px) { .flow-timeline-card { padding: 10px; } li { padding: 12px; } header button, .filters button { min-height: 36px; } }
</style>
