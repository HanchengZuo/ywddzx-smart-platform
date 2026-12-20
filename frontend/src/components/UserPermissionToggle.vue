<template>
  <div class="personal-permission-row" :class="{ custom: mode !== 'inherit' }">
    <strong>{{ permission.name }}<em :class="{ enabled }">{{ enabled ? '已开启' : '已关闭' }}</em></strong>
    <p>{{ permission.description }}</p>
    <small>角色默认：{{ inherited ? '开启' : '关闭' }}</small>
    <label><span class="sr-only">{{ permission.name }}的个人设置</span><select :value="mode" :disabled="disabled" @change="$emit('change', $event.target.value)"><option value="inherit">继承角色</option><option value="allow">单独开启</option><option value="deny">单独关闭</option></select></label>
  </div>
</template>
<script setup>
defineProps({ permission: { type: Object, required: true }, mode: { type: String, default: 'inherit' }, enabled: Boolean, inherited: Boolean, disabled: Boolean })
defineEmits(['change'])
</script>
<style scoped>
.personal-permission-row { display: grid; grid-template-columns: 1fr auto; grid-template-rows: auto 1fr auto; align-items: center; gap: 8px; padding: 14px; border: 1px solid #dce4ef; border-radius: 12px; background: #fff; }
.custom { border-color: #accafa; background: #f5f9ff; }
.custom select { color: #1d4ed8; border-color: #accafa; background: #fff; }
strong, p { grid-column: 1 / -1; }
strong { display: flex; align-items: center; justify-content: space-between; gap: 6px; font-size: 14px; line-height: 1.6; color: #1e293b; }
em { flex: none; padding: 2px 7px; border-radius: 6px; font-size: 11px; font-style: normal; font-weight: 600; color: #526681; background: #edf2f7; }
em.enabled { color: #11634e; background: #e3f6ee; }
p { align-self: start; font-size: 12px; line-height: 1.7; color: #526681; margin: 0; }
small { color: #526681; font-size: 12px; }
select { min-height: 36px; border: 1px solid #cbd5e1; border-radius: 8px; color: #334155; background: #f8fafc; padding: 0 8px; font: inherit; font-size: 12px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
select:focus-visible { outline: 2px solid #2563eb; outline-offset: 2px; }
@media(max-width:600px) { .personal-permission-row { padding: 10px; } select { min-height: 40px; } }
</style>
