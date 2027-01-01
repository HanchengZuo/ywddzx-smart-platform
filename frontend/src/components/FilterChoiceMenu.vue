<template>
  <InspectionFilterSelect multiple placeholder="全部（可多选）" v-bind="$attrs" />
</template>
<script setup>
import InspectionFilterSelect from './InspectionFilterSelect.vue'
defineOptions({ inheritAttrs: false })
</script>
