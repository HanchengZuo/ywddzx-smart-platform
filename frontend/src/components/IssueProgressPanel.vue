<template>
  <section class="route" :class="view.tone" aria-label="当前处理进度">
    <div class="heading">
      <div>
        <span class="eyebrow">{{ view.terminal ? '处理结果' : '当前环节' }}</span>
        <h4>{{ view.label }}</h4>
      </div>
      <span v-if="view.owner" class="owner">办理方<strong>{{ view.owner }}</strong></span>
    </div>
    <ol v-if="view.steps.length" aria-label="处理路径">
      <li v-for="(step, i) in view.steps" :key="step"
        :class="{ passed: i < view.index, current: i === view.index }"
        :aria-current="i === view.index ? 'step' : undefined">
        <span class="node" aria-hidden="true">
          <svg v-if="i < view.index || (i === view.index && view.tone === 'done')" width="14" height="14"
            viewBox="0 0 16 16" fill="none"><path d="m3 8 3 3 7-7" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
          <span v-else-if="i === view.index && view.tone === 'stopped'">×</span>
          <i v-else />
        </span>
        {{ step }}
        <span class="sr">{{ i < view.index ? '已过' : i > view.index ? '尚未到达' : view.label }}</span>
      </li>
    </ol>
    <div v-if="trail.length" class="trail">
      <span>本轮复核</span>
      <span v-for="(handler, i) in trail" :key="i">{{ handler }}</span>
    </div>
    <p>{{ view.hint }}</p>
    <IssueTiming v-if="progress.timing" :progress="progress" :compact="compact" />
    <div v-if="progress.rounds || progress.auto_audit || progress.auto_sign" class="facts">
      <span v-if="progress.rounds">已提交整改 {{ progress.rounds }} 次</span>
      <span v-if="progress.auto_audit">系统自动审核</span>
      <span v-if="progress.auto_sign">系统自动验收</span>
    </div>
    <WorkflowDeadline v-if="progress.deadline_ms" :title="deadlineTitle"
      :deadline="progress.deadline_ms" :server-now="progress.server_now_ms"
      :hint="deadlineTitle === '申诉申请时限' ? '仅限申请申诉，不是整改期限。' : '按工作日历计时。'"
      expired-hint="已到期，请刷新查看最新处理结果。" />
  </section>
</template>
<script setup>
import { computed } from 'vue'
import { progressView, reviewTrail } from '@/utils/issueProgress'
import WorkflowDeadline from './WorkflowDeadline.vue'
import IssueTiming from './IssueTiming.vue'
const props = defineProps({ progress: { type: Object, required: true }, events: { type: Array, required: true }, compact: Boolean })
const view = computed(() => progressView(props.progress))
const trail = computed(() => reviewTrail(props.progress, props.events))
const deadlineTitle = computed(() => ({
  sign: '站点验收时限', appeal_area: '申诉初审时限', appeal_quality: '申诉终审时限',
}[props.progress.stage] || '申诉申请时限'))
</script>
<style scoped>
.route { --ink: #165699; --mark: #246bc2; --wash: #e7f2ff; --past: #128574;
  background: linear-gradient(115deg, var(--wash), #fff 78%); border: 1px solid #d8e4ef;
  border-radius: 16px; padding: 18px 20px; margin-bottom: 18px; text-align: left; }
.hold { --ink: #86500c; --mark: #bb690c; --wash: #fff1d8; }
.returned, .stopped { --ink: #a03931; --mark: #bf4d40; --wash: #ffebe6; }
.done { --ink: #066b57; --mark: var(--past); --wash: #def6ee; }
.heading, .owner, .facts { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.heading { justify-content: space-between; }
.eyebrow, .owner { color: #475f77; font-weight: 500; font-size: 12px; }
h4 { margin: 3px 0 0; font-size: 22px; line-height: 1.3; color: var(--ink); }
.owner strong { color: var(--ink); font-size: 14px; background: var(--wash); border-radius: 7px; padding: 5px 9px; }
ol { display: flex; margin: 20px 0 16px; padding: 0; list-style: none; }
li { flex: 1; text-align: center; position: relative; color: #60758a; font-size: 13px; }
li:not(:first-child)::before { content: ''; position: absolute; height: 2px; top: 11px; left: calc(-50% + 15px); right: calc(50% + 15px); background: #dae4ec; }
li.passed::before, li.current::before { background: var(--past); }
.node { margin: 0 auto 7px; width: 24px; height: 24px; display: grid; place-items: center; color: #fff; border: 1px solid #cbd8e3; background: white; border-radius: 50%; }
.node i { width: 6px; height: 6px; border-radius: 50%; background: #b4c3d1; }
.passed { color: #116e63; }
.passed .node { background: var(--past); border-color: transparent; }
.current { font-weight: 700; color: var(--ink); }
.current .node { background: var(--mark); border-color: transparent; box-shadow: 0 0 0 4px var(--wash); }
.current i { background: white; width: 8px; height: 8px; }
.sr { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden; }
p { margin: 10px 0 0; border-left: 3px solid var(--mark); padding-left: 10px; font-size: 14px; line-height: 1.65; color: #263f55; }
.facts { margin-top: 12px; color: #395773; font-size: 12px; }
.facts span { background: #fff; padding: 3px 7px; border: 1px solid #dce6ee; border-radius: 6px; }
.trail { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 13px; color: #315675; }
.trail span:first-child { font-size: 12px; color: #50677e; margin-right: 4px; }
.trail span:nth-child(n+3)::before { content: '→'; margin-right: 6px; color: #688197; }
.trail span:last-child { color: var(--ink); font-weight: 700; }
@media (max-width: 600px) {
  .route { padding: 14px 12px; }
  h4 { font-size: 19px; }
  .owner { gap: 4px; }
  .owner strong { font-size: 13px; padding: 4px 6px; }
  ol { margin-inline: -8px; }
  li { font-size: 12px; }
}
</style>
