<template>
  <div class="thread">
    <div v-if="!item" class="fb-scroll placeholder" role="status">
      {{ loadError || '正在读取反馈…' }}
      <button v-if="loadError" type="button" class="fb-btn" @click="load">重新加载</button>
    </div>
    <template v-else>
      <div ref="body" class="fb-scroll">
        <div class="topic">
          <span class="fb-type" :data-type="item.feedback_type">{{ item.feedback_type }}</span>
          <span>{{ item.module }}</span>
          <AiContentBadge v-if="item.title_ai_generated" ai-label="AI生成标题" compact />
        </div>
        <h3>{{ item.title }}</h3>
        <div class="byline">
          <strong>{{ item.author_name || '未知用户' }}</strong>
          <span>{{ roleLabel(item.author_role) }}</span>
          <span v-if="item.author_phone">{{ item.author_phone }}</span>
          <time>{{ item.created_at }}</time>
        </div>
        <p>{{ item.description }}</p>
        <div v-if="item.screenshots.length" class="photos">
          <button v-for="(shot, i) in item.screenshots" :key="shot.id" type="button"
            @click="previewUrl = resolveStorageUrl(shot.file_path)">
            <img :src="resolveStorageUrl(shot.file_path)" :alt="`查看截图 ${i + 1}`" />
          </button>
        </div>
        <div class="review">
          <span class="fb-status" :class="{ accepted: item.is_accepted }">{{ item.is_accepted ? '已采纳' : '未采纳' }}</span>
          <time v-if="item.is_accepted">{{ item.accepted_at }}</time>
          <div v-if="item.can_accept || item.can_delete" class="actions">
            <button v-if="item.can_accept" type="button" class="fb-btn" :disabled="busy" @click="toggleAccepted">
              {{ action === 'accept' ? '处理中…' : item.is_accepted ? '取消采纳' : '标记采纳' }}
            </button>
            <button v-if="item.can_delete" type="button" class="fb-btn danger" :disabled="busy" @click="deleteFeedback">删除反馈</button>
          </div>
        </div>

        <h4>讨论 <span>{{ item.comments.length }}</span></h4>
        <div v-if="!item.comments.length" class="quiet">还没有讨论，可以在下方补充情况或建议。</div>
        <article v-for="comment in item.comments" :key="comment.id">
          <span class="avatar" aria-hidden="true">{{ comment.author_name?.slice(0, 1) || '?' }}</span>
          <div>
            <div class="byline">
              <strong>{{ comment.author_name || '未知用户' }}</strong>
              <span v-if="comment.author_phone">{{ comment.author_phone }}</span>
              <time>{{ comment.created_at }}</time>
              <button v-if="comment.can_delete" type="button" class="delete" :disabled="busy" @click="deleteComment(comment)">删除</button>
            </div>
            <p>{{ comment.comment_text }}</p>
          </div>
        </article>
      </div>
      <div v-if="error" class="fb-alert error" role="alert">{{ error }}</div>
      <form class="fb-footer" @submit.prevent="reply">
        <textarea v-model="draft" class="fb-input" maxlength="1200" rows="2" :disabled="busy"
          aria-label="回复内容" placeholder="参与讨论，补充现象或建议…" @keydown.ctrl.enter.prevent="reply"></textarea>
        <button class="fb-btn primary" type="submit" :disabled="busy || !draft.trim()">
          {{ action === 'reply' ? '发布中…' : '回复' }}
        </button>
      </form>
    </template>
    <div ref="previewHost"></div>
    <InspectionPhotoPreview v-if="previewUrl && item" :target="previewHost" :url="previewUrl" title="反馈截图"
      :images="previewImages" @close="previewUrl = ''" />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import AiContentBadge from '@/components/AiContentBadge.vue'
import InspectionPhotoPreview from '@/components/InspectionPhotoPreview.vue'
import { screenshotGallery } from '@/utils/photoPreview'
import { AREA_ROLE_LABELS, SUPERVISOR_ROLE_LABELS } from '@/utils/roles'
import { createLatestRequest } from '@/utils/latestRequest'

const props = defineProps({ id: { type: Number, required: true } })
const emit = defineEmits(['changed', 'deleted'])
const draft = defineModel('draft', { type: String, default: '' })
const body = ref(null)
const previewHost = ref(null)
const previewUrl = ref('')
const item = ref(null)
const previewImages = computed(() => screenshotGallery(item.value?.screenshots || [], shot => resolveStorageUrl(shot.file_path)))
const loadError = ref('')
const error = ref('')
const action = ref('')
const busy = computed(() => Boolean(action.value))
defineExpose({ busy })
const url = '/api/feedbacks/' + props.id
const detailRequest = createLatestRequest()

const roleLabel = (role) => {
  const map = {
    root: '系统管理员',
    ...SUPERVISOR_ROLE_LABELS,
    station_manager: '站点账号',
    quality_safety: '质安部',
    development_plan: '发展计划部',
    oil_gas: '油气事业部',
    non_oil: '非油事业部',
    finance: '财务部',
    ...AREA_ROLE_LABELS
  }
  return map[role] || role || '未知角色'
}

const resolveStorageUrl = (path) => {
  const value = String(path || '').trim()
  if (!value) return ''
  if (value.startsWith('http://') || value.startsWith('https://') || value.startsWith('data:') || value.startsWith('blob:')) {
    return value
  }
  if (value.startsWith('/storage/')) return value
  if (value.startsWith('/')) return `/storage${value}`
  return `/storage/${value}`
}

async function load() {
  const request = detailRequest.start()
  loadError.value = ''
  try {
    const { data } = await axios.get(url, { signal: request.signal })
    if (!data?.feedback) throw new Error('Missing feedback')
    if (request.isCurrent()) item.value = data.feedback
  } catch (err) {
    if (request.isCurrent()) loadError.value = err.response?.data?.error || '详情加载失败。'
  }
}

async function perform(name, operation) {
  if (busy.value) return
  action.value = name
  error.value = ''
  try {
    await operation()
  } catch (err) {
    error.value = err.response?.data?.error || '操作失败，请稍后重试。'
    return
  } finally {
    action.value = ''
  }
  if (name === 'delete') emit('deleted')
  else emit('changed')
}

function reply() {
  const text = draft.value.trim()
  if (!text) return
  perform('reply', async () => {
    const { data } = await axios.post(url + '/comments', { comment_text: text })
    item.value.comments.push(data.comment)
    draft.value = ''
    await nextTick()
    if (body.value) body.value.scrollTop = body.value.scrollHeight
  })
}

function toggleAccepted() {
  perform('accept', async () => {
    const { data } = await axios.patch(url + '/acceptance', { accepted: !item.value.is_accepted })
    Object.assign(item.value, data.feedback)
  })
}

function deleteFeedback() {
  if (window.confirm(`确定删除反馈【${item.value.title}】吗？讨论和截图也将删除。`)) {
    perform('delete', () => axios.delete(url))
  }
}

function deleteComment(comment) {
  if (!window.confirm('确定删除这条讨论吗？')) return
  perform('delete-comment', async () => {
    await axios.delete('/api/feedback-comments/' + comment.id)
    item.value.comments = item.value.comments.filter(row => row.id !== comment.id)
  })
}

onMounted(load)
onBeforeUnmount(detailRequest.cancel)
</script>

<style scoped>
.thread { display: flex; flex-direction: column; min-height: 0; }
.placeholder { text-align: center; color: var(--muted); padding-block: 60px; }
.topic, .byline, .review, .actions, .photos {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; font-size: 13px; color: var(--muted);
}
h3 { margin: 12px 0 10px; font-size: 21px; line-height: 1.5; overflow-wrap: anywhere; }
.byline { font-size: 12px; overflow-wrap: anywhere; }
.byline strong { font-size: 14px; color: var(--ink); }
p { margin: 18px 0; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.85; font-size: 15px; color: #283f53; }
.photos { gap: 8px; margin-bottom: 20px; }
.photos button { background: #f4f8fa; padding: 0; width: clamp(74px, 18%, 100px); aspect-ratio: 1; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
.photos button:hover { border-color: var(--teal); }
.photos img { width: 100%; height: 100%; object-fit: cover; object-position: top; }
.review { padding-bottom: 20px; border-bottom: 1px solid var(--line); font-size: 12px; }
.actions { margin-left: auto; gap: 6px; }
.review .actions .fb-btn { min-height: 34px; font-size: 13px; padding: 6px 11px; }
.delete, .review .actions .danger { color: #b33436; }
.delete { margin-left: auto; border: none; background: transparent; }
h4 { margin: 20px 0 4px; font-size: 16px; }
h4 span { color: var(--teal); font-size: 14px; }
.quiet { padding-top: 12px; color: var(--muted); font-size: 14px; }
article { display: grid; grid-template-columns: auto minmax(0,1fr); gap: 12px; padding: 16px 0; }
article + article { border-top: 1px solid #eff3f6; }
.avatar { display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; background: #e1f2f1; color: var(--teal); font-weight: 700; }
article p { margin: 6px 0 0; font-size: 14px; }
.fb-footer textarea { min-height: 52px; max-height: 24dvh; }
@media (max-width: 540px) {
  .actions { width: 100%; margin-top: 4px; }
  .byline { gap: 6px 10px; }
  h3 { font-size: 18px; }
}
</style>
