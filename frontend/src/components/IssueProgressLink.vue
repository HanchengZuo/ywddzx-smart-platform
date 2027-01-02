<template>
  <button type="button" class="progress-link" :class="[view.tone, { wide }]" aria-haspopup="dialog"
    :aria-label="`问题 ${item.id}：${view.caption}，查看处理进度与流转记录`" title="查看处理进度与流转记录">
    <span v-if="view.steps.length" class="track" aria-hidden="true">
      <i v-for="(step, i) in view.steps" :key="step" :class="{ past: i < view.index, now: i === view.index }" />
    </span>
    <span class="caption">{{ view.caption }}</span>
    <span v-if="wide" class="more">处理进度</span>
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="m6 3 5 5-5 5" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"/>
    </svg>
  </button>
</template>
<script setup>
import { computed } from 'vue'
import { progressView } from '@/utils/issueProgress'
const props = defineProps({ item: { type: Object, required: true }, wide: Boolean })
const view = computed(() => progressView(props.item.progress))
</script>
<style scoped>
.progress-link {
  --ink: #18589e; --fill: #3178cc;
  display: inline-grid; grid-template-columns: 1fr auto; align-items: center;
  min-width: 99px; padding: 6px 7px 5px; gap: 5px 2px; border-radius: 9px;
  background: #f8fbfe; border: 1px solid #d9e5ef; color: var(--ink);
  font-family: inherit; font-size: 12px; font-weight: 600; line-height: 1.4;
  white-space: nowrap; text-align: left; cursor: pointer;
}
.progress-link.hold { --ink: #8d5309; --fill: #d78a15; }
.progress-link.returned, .progress-link.stopped { --ink: #ac3f34; --fill: #ce5749; }
.progress-link.done { --ink: #08725f; --fill: #12937c; }
.progress-link:hover, .progress-link:focus-visible { border-color: var(--fill); background: white; }
.track { display: flex; gap: 2px; grid-column: 1/-1; }
.track i { flex: 1; height: 4px; background: #dce5ee; border-radius: 3px; }
.track i.past { background: #40a997; }
.track i.now { background: var(--fill); }
.progress-link.wide { display: flex; width: 100%; min-height: 44px; padding: 9px 12px; gap: 6px; margin: 10px 0; font-size: 13px; }
.wide .track { flex: 0 1 86px; }
.more { margin-left: auto; }
</style>
