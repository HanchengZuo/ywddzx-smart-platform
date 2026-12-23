<template>
  <section class="cockpit-access" aria-label="运营驾驶舱数据范围">
    <header><strong>驾驶舱数据范围</strong><span>只读</span></header>
    <p v-if="!enabled">页面未开启，当前无法访问。以下为开启后的范围。</p>
    <dl>
      <div v-for="row in rows" :key="row.label">
        <dt>{{ row.label }}</dt>
        <dd>{{ row.value }}<small v-if="row.scope">{{ row.scope }}</small></dd>
      </div>
    </dl>
    <p v-if="account.role !== 'station_manager' && account.role !== 'root'">
      {{ isAreaSpecialist(account.role) ? '驾驶舱沿用片区经理范围，不按专员所属部门限制检查表。' : '范围随问题和巡检记录权限变化，在此处仅控制页面访问。' }}
    </p>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { cockpitScopeRows } from '../utils/operationsScope.js'
import { isAreaSpecialist } from '../utils/roles.js'

const props = defineProps({
  account: { type: Object, required: true },
  tables: { type: Array, required: true },
  roleTemplate: Boolean,
})
const enabled = computed(() => props.account.role === 'root' || props.account.permissions?.view_operations_overview)
const rows = computed(() => cockpitScopeRows(props.account, props.tables, props.roleTemplate))
</script>

<style scoped>
.cockpit-access {
  margin-block: 12px;
  padding: 14px 16px;
  background: linear-gradient(110deg, #effaf8, #f6faff);
  border: 1px solid #cfe6e6;
  border-radius: 13px;
  color: #193d51;
  font-size: 13px;
  line-height: 1.6;
}
header { display: flex; align-items: center; gap: 9px; }
header span { color: #076a62; background: #d7f2ec; padding: 1px 7px; border-radius: 6px; font-size: 11px; }
dl { margin: 9px 0 0; }
dl div { display: grid; grid-template-columns: 6em 1fr; padding-block: 5px; }
dl div + div { border-top: 1px solid #dcebed; }
dt, p, small { color: #506a7b; }
dd { margin: 0; font-weight: 600; overflow-wrap: anywhere; }
small { display: block; font-weight: 400; font-size: 12px; }
p { margin: 7px 0 0; font-size: 12px; }
</style>
