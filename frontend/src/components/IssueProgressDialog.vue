<template>
  <dialog ref="dialog" class="progress-dialog" aria-labelledby="progress-title"
    @click.self="close" @cancel.prevent="close" @keydown.esc.stop>
    <div class="frame">
      <header>
        <div>
          <h3 id="progress-title">问题处理进度 <span>#{{ issueId }}</span></h3>
          <p v-if="detail.issue">{{ detail.issue.station }} · {{ detail.issue.inspection_table_name }}</p>
        </div>
        <button v-if="!loading" type="button" class="refresh" @click="load">{{ error ? '重试' : '刷新' }}</button>
        <button type="button" autofocus aria-label="关闭处理进度" class="close" @click="close">×</button>
      </header>
      <div class="progress-scroll" :aria-busy="loading">
        <IssueFlowTimeline :loading="loading" :error="error" :events="detail.events"
          :progress="detail.progress" :resolve-photo="resolvePhoto" @photo="photo = $event" />
      </div>
    </div>
    <InspectionPhotoPreview v-if="photo" :url="resolvePhoto(photo.photo_path)" :title="photo.action_label + '照片'"
      :target="dialog" @close="photo = null" />
  </dialog>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import IssueFlowTimeline from './IssueFlowTimeline.vue'
import InspectionPhotoPreview from './InspectionPhotoPreview.vue'
import { lockPhotoPreviewScroll } from '@/utils/photoPreview'

const props = defineProps({
  issueId: { type: [Number, String], required: true },
  resolvePhoto: { type: Function, required: true },
})
const emit = defineEmits(['close'])
const dialog = ref(null)
const photo = ref(null)
const detail = ref({})
const loading = ref(false)
const error = ref('')
let request
let releaseScroll

function close() {
  if (photo.value) photo.value = null
  else emit('close')
}

async function load() {
  request?.abort()
  request = new AbortController()
  const { signal } = request
  loading.value = true
  error.value = ''
  detail.value = {}
  photo.value = null
  try {
    const { data } = await axios.get(`/api/issues/${props.issueId}/flow-history`, { signal })
    if (!signal.aborted) detail.value = data
  } catch (err) {
    if (!signal.aborted) error.value = err.response?.data?.error || '处理进度读取失败，请重试。'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
watch(() => props.issueId, load, { immediate: true })
onMounted(() => {
  dialog.value.showModal()
  releaseScroll = lockPhotoPreviewScroll(document.body)
})
onBeforeUnmount(() => {
  request?.abort()
  dialog.value.close()
  releaseScroll?.()
})
</script>

<style scoped>
/* The fullscreen table's overlay host lets clicks through by default. */
.progress-dialog, .progress-dialog::backdrop { pointer-events: auto; }
.progress-dialog { width: min(780px, 96vw); max-width: none; max-height: none; padding: 0; margin: auto; border: 0; color: #183752; border-radius: 20px; box-shadow: 0 24px 90px #061e3945; background: #fff; }
.progress-dialog::backdrop { background: #081d3875; }
.frame { display: flex; flex-direction: column; max-height: 90vh; max-height: 92dvh; }
header { display: flex; align-items: center; gap: 10px; padding: 16px 20px; border-bottom: 1px solid #e0e8f0; }
header div { flex: 1; min-width: 0; }
h3 { margin: 0; color: #132f4c; font-size: 18px; }
h3 span { color: #1a6991; font-size: 14px; }
p { font-size: 13px; margin: 5px 0 0; color: #506983; overflow-wrap: anywhere; }
header button { cursor: pointer; color: #1e5274; border: 1px solid #d7e4ef; border-radius: 10px; background: #f6fafe; min-height: 38px; font-size: 13px; padding: 0 12px; }
header button:hover { background: #eaf4ff; }
.close { font-size: 23px; width: 38px; padding: 0; }
.progress-scroll { min-height: 0; overflow-y: auto; overscroll-behavior: contain; }
.progress-scroll .flow-timeline-card { border: 0; border-radius: 0; }
@media (max-width: 600px) {
  header { padding: 12px; gap: 6px; }
  h3 { font-size: 16px; }
  .refresh { padding: 0 8px; }
}
</style>
