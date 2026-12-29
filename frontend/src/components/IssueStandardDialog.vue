<template>
  <dialog ref="standardDialog" class="standard-detail-modal" aria-labelledby="standard-title"
    @click.self="standardDialog.close()" @close="detail = null">
    <div v-if="detail">
      <div class="image-modal-header">
        <span id="standard-title">{{ detail.card ? '内部规范' : '外部规范' }} · {{ detail.card?.code || standardNumber(detail.item.standard_id) }}</span>
        <button class="close-btn" type="button" aria-label="关闭规范详情" @click="standardDialog.close()">×</button>
      </div>
      <div class="standard-detail-modal-body">
        <div v-if="detail.card" class="standard-detail-section">
          <div class="standard-detail-section-head">
            <span>{{ detail.item.internal_standard_id ? '问题登记时记录的内部规范' : '当前关联外部规范 ' + standardNumber(detail.item.standard_id) + '，非登记时选定' }}</span>
            <span v-if="detail.card.is_active === false">已停用</span>
          </div>
          <div class="standard-detail-card internal">
            <div class="standard-detail-card-label">规范内容</div>
            <div class="standard-detail-card-value multiline-cell">{{ detail.card.content || '暂无内部规范详情' }}</div>
          </div>
          <h4>规范标签</h4>
          <div class="standard-tag-cloud compact">
            <span v-for="tag in detail.card.tags" :key="tag.id" class="standard-tag-chip"
              :style="{ '--tag-color': tag.color || '#2563eb' }">
              <em>{{ tag.group_name }}</em><span>{{ tag.tag_name }}</span>
            </span>
            <span v-if="!detail.card.tags?.length" class="tag-empty">暂无标签</span>
          </div>
        </div>
        <div v-else class="standard-detail-section external">
          <div class="standard-detail-section-head">
            <strong>{{ detail.item.inspection_table_display_name || detail.item.inspection_table_name }}</strong>
          </div>
          <div class="standard-detail-grid">
            <div v-for="entry in standardExternalEntries" :key="entry.key" class="standard-detail-card external">
              <div class="standard-detail-card-label">{{ entry.label }}</div>
              <div class="standard-detail-card-value multiline-cell">{{ entry.value }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </dialog>
</template>

<script setup>
import { standardNumber } from '../utils/standardNumber.js'
import { computed, ref, shallowRef } from 'vue'
import { parseStandardDetailText } from '@/utils/standardDetail'

const standardDialog = ref(null)
const detail = shallowRef(null)
const standardExternalEntries = computed(() =>
  parseStandardDetailText(detail.value?.item.standard_detail_text || '暂无外部规范详情')
)

function open(item, card = null) {
  detail.value = { item, card }
  standardDialog.value.showModal()
}

defineExpose({ open, visible: computed(() => !!detail.value) })
</script>

<style scoped>
.standard-tag-cloud {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 6px;
  max-width: 220px;
  margin: 0 auto;
}

.standard-tag-cloud.compact {
  justify-content: flex-start;
  max-width: none;
}

.standard-tag-chip {
  display: inline-flex;
  box-sizing: border-box;
  white-space: normal;
  overflow-wrap: anywhere;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  padding: 5px 8px;
  border: 1px solid color-mix(in srgb, var(--tag-color, #2563eb) 35%, #ffffff);
  border-radius: 14px;
  background: color-mix(in srgb, var(--tag-color, #2563eb) 10%, #ffffff);
  color: color-mix(in srgb, var(--tag-color, #2563eb) 72%, #0f172a);
  font-size: 12px;
  font-weight: 900;
  line-height: 1.25;
}

.standard-tag-chip em {
  padding-right: 5px;
  border-right: 1px solid color-mix(in srgb, var(--tag-color, #2563eb) 28%, transparent);
  color: #64748b;
  font-style: normal;
}

.tag-empty {
  color: #94a3b8;
  font-size: 12px;
  font-weight: 800;
}

.image-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid #e5e7eb;
  font-weight: 700;
}

.close-btn {
  border: none;
  background: transparent;
  font-size: 28px;
  line-height: 1;
  cursor: pointer;
}

.standard-detail-modal {
  width: min(880px, calc(100% - 24px));
  padding: 0;
  margin: auto;
  border: 0;
  border-radius: 18px;
  color: #0f172a;
  overflow-wrap: anywhere;
  pointer-events: auto;
}
.standard-detail-modal::backdrop { background: rgb(15 23 42 / 58%); }
.standard-detail-modal h4 { margin: 18px 0 8px; font-size: 13px; }

.standard-detail-modal-body {
  padding: 20px;
  max-height: 70vh;
  overflow: auto;
  line-height: 1.9;
  color: #334155;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.standard-detail-section {
  padding: 16px;
  border-radius: 18px;
  border: 1px solid #bfdbfe;
  background: linear-gradient(180deg, #eff6ff, #ffffff);
}

.standard-detail-section.external {
  border-color: #99f6e4;
  background: linear-gradient(180deg, #ecfeff, #ffffff);
}

.standard-detail-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.standard-detail-section-head span {
  color: #64748b;
  font-size: 12px;
  font-weight: 900;
}

.standard-detail-section-head strong {
  color: #0f172a;
  font-size: 16px;
  font-weight: 950;
}

.standard-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(240px, 1fr));
  gap: 14px;
}

.standard-detail-card {
  padding: 16px 18px;
  border-radius: 16px;
  background: #ffffff;
  border: 1px solid #e7edf4;
}

.standard-detail-card.internal {
  border-color: #dbeafe;
}

.standard-detail-card.external {
  border-color: #ccfbf1;
}

.standard-detail-card-label {
  font-size: 12px;
  font-weight: 700;
  color: #64748b;
  margin-bottom: 8px;
}

.standard-detail-card-value {
  font-size: 14px;
  line-height: 1.9;
  color: #334155;
}

.multiline-cell { white-space: pre-line; }

@media (max-width: 768px) {
  .standard-detail-grid { grid-template-columns: 1fr; }
  .standard-detail-modal-body, .standard-detail-section { padding: 12px; }
}
</style>
