<template>
  <div class="review-queue-switch" role="group" aria-label="切换非油复核清单">
    <InspectionButton kind="queue" v-if="view" class="queue-switch-button return-switch" type="button" @click="emit('select', '')">
      返回待我处理
    </InspectionButton>
    <InspectionButton kind="queue" class="queue-switch-button" type="button"
      title="角标为全部待盛大复核事项数" :aria-pressed="view === 'field'" @click="emit('select', 'field')">
      等待盛大复核
      <span v-if="counts.field != null" class="queue-count">{{ counts.field }}</span>
    </InspectionButton>
    <InspectionButton kind="queue" class="queue-switch-button area-switch" type="button" :aria-pressed="view === 'area'"
      title="角标为全部待片区复核事项数" @click="emit('select', 'area')">
      等待片区复核
      <span v-if="counts.area != null" class="queue-count">{{ counts.area }}</span>
    </InspectionButton>
  </div>
</template>

<script setup>
import InspectionButton from '@/components/InspectionButton.vue'
defineProps({
  view: { type: String, required: true },
  counts: { type: Object, required: true },
})
const emit = defineEmits(['select'])
</script>

<style scoped>
.review-queue-switch { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.queue-count {
  min-width:22px; padding:2px 5px; border-radius:999px; background:#d9e9f1; color:#234e66;
  text-align:center; font-size:11px; font-variant-numeric:tabular-nums;
}
.area-switch .queue-count { background:#ffebc1; color:#804807; }
.queue-switch-button[aria-pressed="true"] .queue-count { background:#fff; color:#1e5973; }
</style>
