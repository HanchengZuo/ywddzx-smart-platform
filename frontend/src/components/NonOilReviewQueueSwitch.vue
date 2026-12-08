<template>
  <div class="review-queue-switch" role="group" aria-label="切换非油复核清单">
    <button v-if="view" class="btn btn-secondary queue-switch-button return-switch" type="button" @click="emit('select', '')">
      返回待我处理
    </button>
    <button class="btn btn-secondary queue-switch-button" type="button"
      title="角标为全部待盛大复核事项数" :aria-pressed="view === 'field'" @click="emit('select', 'field')">
      等待盛大复核
      <span v-if="counts.field != null" class="queue-count">{{ counts.field }}</span>
    </button>
    <button class="btn btn-secondary queue-switch-button area-switch" type="button" :aria-pressed="view === 'area'"
      title="角标为全部待片区复核事项数" @click="emit('select', 'area')">
      等待片区复核
      <span v-if="counts.area != null" class="queue-count">{{ counts.area }}</span>
    </button>
  </div>
</template>

<script setup>
defineProps({
  view: { type: String, required: true },
  counts: { type: Object, required: true },
})
const emit = defineEmits(['select'])
</script>

<style scoped>
.review-queue-switch { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.queue-switch-button {
  display:inline-flex; align-items:center; gap:7px; height:var(--review-tool-height, 38px); padding:6px 11px;
  border:1px solid #c6dbe6; border-radius:10px; background:#f1f7fa; color:#234e66;
  font-size:var(--review-tool-font, 13px); font-weight:700; line-height:1.3; cursor:pointer; white-space:nowrap;
}
.queue-switch-button:hover { border-color:#548ca3; background:#e5f1f6; }
.queue-switch-button[aria-pressed="true"] { background:#1e5973; color:#fff; border-color:#1e5973; }
.queue-switch-button:focus-visible { outline:2px solid #297897; outline-offset:2px; }
.queue-count {
  min-width:22px; padding:2px 5px; border-radius:999px; background:#d9e9f1; color:#234e66;
  text-align:center; font-size:11px; font-variant-numeric:tabular-nums;
}
.area-switch .queue-count { background:#ffebc1; color:#804807; }
.queue-switch-button[aria-pressed="true"] .queue-count { background:#fff; color:#1e5973; }
.return-switch { background:#fff; }
</style>
