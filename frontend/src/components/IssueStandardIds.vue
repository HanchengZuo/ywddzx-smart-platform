<template>
  <button v-if="external && (standardNumber(item.standard_id) || item.standard_detail_text)" type="button"
    class="code external" aria-haspopup="dialog" :title="'查看外部规范 ' + (standardNumber(item.standard_id) || '详情')"
    @click="$emit('open', item)">{{ standardNumber(item.standard_id) || '查看详情' }}</button>
  <div v-else-if="!external && cards.length" class="codes">
    <button v-for="card in expanded ? cards : cards.slice(0, limit)" :key="card.code"
      type="button" class="code" aria-haspopup="dialog" :class="{ archived: card.is_active === false }"
      :title="'查看内部规范 ' + card.code + (card.is_active === false ? '（已停用）' : '')"
      @click="$emit('open', item, card)">{{ card.code }}</button>
    <button v-if="cards.length > limit" class="more" type="button" :aria-expanded="expanded"
      @click="expanded = !expanded">{{ expanded ? '收起' : '另 ' + (cards.length - limit) + ' 条' }}</button>
  </div>
  <small v-else>暂无</small>
</template>

<script setup>
import { standardNumber } from '../utils/standardNumber.js'
import { computed, ref } from 'vue'

const props = defineProps({ item: { type: Object, required: true }, external: Boolean })
defineEmits(['open'])
const cards = computed(() => props.item.internal_standards || [])
const expanded = ref(false)
const limit = 3
</script>

<style scoped>
.codes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 5px;
  max-width: 216px;
  margin: auto;
}
small, .more { color: #52667e; font-size: 12px; }
.code, .more {
  font-family: inherit;
  font-weight: 700;
  border-radius: 7px;
  padding: 4px 8px;
  cursor: pointer;
  line-height: 1.4;
  white-space: nowrap;
  background: transparent;
  border: 1px solid transparent;
}
.code {
  color: #2252a8;
  background: #f0f6ff;
  border-color: #cfe1ff;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.external { color: #086763; background: #eefbf8; border-color: #a4dfd5; }
.archived { color: #475569; background: #f1f5f9; border-color: #cbd5e1; }
button:is(:hover, :focus-visible) { border-color: currentColor; text-decoration: underline; text-underline-offset: 3px; }
@media (max-width: 768px) {
  .codes { max-width: 100%; margin: 0; justify-content: flex-start; }
  button { min-height: 36px; }
}
</style>
