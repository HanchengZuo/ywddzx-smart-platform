<template>
  <header class="permission-heading">
    <div>
      <h4><span>{{ group.section }} / </span>{{ group.title }}</h4>
      <small v-if="group.items.length">已开启 {{ countEnabledPermissions(group, permissions, role) }} / {{ group.items.length }} 项</small>
      <small v-else>固定规则</small>
    </div>
    <p v-if="group.note">{{ group.note }}</p>
  </header>
</template>

<script setup>
import { countEnabledPermissions } from '../utils/permissionPanel.js'
defineProps({ group: Object, permissions: Object, role: String })
</script>

<style scoped>
.permission-heading { margin-bottom: 14px; }
.permission-heading div { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 7px; padding: 3px 0 13px; border-bottom: 1px solid #e2e8f0; }
h4 { margin: 0; color: #162d4b; font-size: 16px; line-height: 1.6; }
h4 span { font-size: 13px; color: #526681; font-weight: 500; }
small { padding: 4px 8px; border-radius: 7px; font-size: 12px; color: #1d4ed8; background: #eaf2ff; font-variant-numeric: tabular-nums; }
p { margin: 12px 0 0; font-size: 13px; line-height: 1.75; color: #395675; }
</style>
