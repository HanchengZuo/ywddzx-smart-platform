<template>
  <form class="composer" @submit.prevent="submitFeedback">
    <div class="fb-scroll">
      <div class="author">
        <strong>{{ currentUser.name }}</strong> {{ currentUser.phone }}
        <span>反馈及联系方式对所有登录用户可见</span>
      </div>
      <fieldset :disabled="!ready || submitting">
        <label>反馈类型
          <select v-model="form.feedback_type" class="fb-input">
            <option v-for="type in feedbackTypes" :key="type">{{ type }}</option>
          </select>
        </label>
        <label>问题模块
          <select v-model="form.module" class="fb-input">
            <option v-for="name in moduleOptions" :key="name">{{ name }}</option>
          </select>
        </label>
        <label class="description">
          <span class="field-title">详细说明 <small>{{ form.description.length }} / 3000</small></span>
          <textarea v-model="form.description" rows="5" class="fb-input" required maxlength="3000"
            placeholder="在哪个页面遇到了什么问题？请写明操作步骤、实际情况和期望结果。"></textarea>
        </label>
        <small>系统将根据说明自动生成标题。关闭面板后，草稿保存在本机。</small>
      </fieldset>
      <div ref="feedbackScreenshotUploadSectionRef" class="attachment">
        <div class="field-title">截图 <small>选填 · {{ screenshotFiles.length }} / 6</small></div>
        <div class="upload-zone" :class="{ 'drag-active': isScreenshotDragActive }" role="button" tabindex="0"
          :aria-disabled="busy" @click="openScreenshotPicker"
          @keydown.enter.prevent="openScreenshotPicker" @keydown.space.prevent="openScreenshotPicker"
          @dragenter.prevent="handleScreenshotDragEnter" @dragover.prevent="handleScreenshotDragOver"
          @dragleave.prevent="handleScreenshotDragLeave" @drop.prevent="handleScreenshotDrop"
          @paste="handleScreenshotPaste">
          <input id="feedback-screenshots" class="upload-input" type="file" accept="image/*" multiple
            :disabled="busy" @click.stop @change="handleScreenshotChange" />
          <input id="feedback-screenshots-camera" class="upload-input" type="file" accept="image/*"
            capture="environment" @click.stop :disabled="busy"
            @change="handleScreenshotChange" />
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 4v12m-6-6 6-6 6 6"/></svg>
          <strong>{{ screenshotProcessing ? '正在处理截图...' : '选择、拖拽或粘贴截图' }}</strong>
          <small>上传前自动压缩，请遮挡敏感信息。</small>
          <div class="upload-trigger-group">
            <label for="feedback-screenshots-camera" class="upload-trigger upload-trigger-secondary"
              @click.stop>拍照上传</label>
            <label for="feedback-screenshots" class="upload-trigger" @click.stop>相册选择</label>
          </div>
        </div>

        <div v-if="screenshotPreviews.length" class="screenshot-preview-grid">
          <div v-for="(item, index) in screenshotPreviews" :key="item.url" class="screenshot-preview">
            <button class="enlarge-shot" type="button" @click="previewUrl = item.url">
              <img :src="item.url" :alt="`查看反馈截图 ${index + 1}`" />
            </button>
            <button class="edit-shot" type="button" @click="editScreenshot(index)" :disabled="busy">编辑</button>
            <button class="remove-shot" type="button" @click="removeScreenshot(index)" :disabled="busy">移除</button>
          </div>
        </div>
      </div>
    </div>
    <div v-if="message.text" role="status" class="fb-alert" :class="message.type">{{ message.text }}</div>
    <div class="fb-footer">
      <button class="fb-btn" type="button" :disabled="busy" @click="resetForm">清空</button>
      <button class="fb-btn primary" type="submit" :disabled="busy || !form.description.trim()">
        {{ submitting ? '正在上传并生成标题…' : screenshotProcessing ? '正在处理截图…' : '发布反馈' }}
      </button>
    </div>
    <div ref="previewHost"></div>
    <PhotoEditor v-if="editing" :photos="editing.photos" :composition="editing.layout" title="反馈截图编辑"
      :save-photo="saveScreenshot" @close="editing = null" />
    <InspectionPhotoPreview v-if="previewUrl" :target="previewHost" :url="previewUrl" title="反馈截图"
      :images="previewImages" @close="previewUrl = ''" />
  </form>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import axios from 'axios'
import InspectionPhotoPreview from '@/components/InspectionPhotoPreview.vue'
import PhotoEditor from '@/components/lazyPhotoEditor'
import { createAutoIssuePhotoComposition } from '@/utils/imageComposer'
import { screenshotGallery } from '@/utils/photoPreview'
import {
  clearFileInputsById,
  getImageFilesFromClipboardEvent,
  getImageFilesFromDataTransfer,
  hasImageInDataTransfer,
  isDesktopImageDropEnabled,
  loadImageFromFile,
  prepareImagePreviewList,
  revokeObjectUrl,
  revokePreviewList,
  scrollImageUploadIntoView
} from '@/utils/imageUpload'
import {
  createLocalDraftManager,
  draftAssetToFile,
  fileToDraftAsset
} from '@/utils/localDraft'

const props = defineProps({ feedbackTypes: Array, moduleOptions: Array })
const emit = defineEmits(['published'])
const previewHost = ref(null)
const previewUrl = ref('')
const currentUser = computed(() => ({
  name: localStorage.getItem('real_name') || localStorage.getItem('username') || '未命名用户',
  phone: localStorage.getItem('phone') || '',
}))

const submitting = ref(false)
const screenshotProcessing = ref(false)
const screenshotFiles = ref([])
const screenshotPreviews = ref([])
const previewImages = computed(() => screenshotGallery(screenshotPreviews.value, shot => shot.url))
const screenshotDraftAssets = ref([])
const feedbackScreenshotUploadSectionRef = ref(null)
const isScreenshotDragActive = ref(false)
const form = reactive({
  feedback_type: 'Bug反馈',
  module: '巡检系统',
  description: ''
})

const buildFeedbackDraftData = () => ({
  form: { ...form },
  screenshots: screenshotDraftAssets.value
})

const buildFeedbackDraftFallbackData = (data) => ({
  ...data,
  screenshots: []
})

const isFeedbackDraftEmpty = (data) => {
  const draftForm = data?.form || {}
  return !String(draftForm.description || '').trim() &&
    !data?.screenshots?.length &&
    (!draftForm.feedback_type || draftForm.feedback_type === 'Bug反馈') &&
    (!draftForm.module || draftForm.module === '巡检系统')
}
const message = reactive({
  text: '',
  type: 'info'
})
const ready = ref(false)
const editing = ref(null)
const busy = computed(() => !ready.value || submitting.value || screenshotProcessing.value || !!editing.value)
defineExpose({ busy })
let messageTimer = null
let screenshotDragDepth = 0
const SCREENSHOT_LIMIT = 6
const FEEDBACK_DRAFT_SCOPE = 'system-feedback'


const setMessage = (text, type = 'info') => {
  if (messageTimer) {
    clearTimeout(messageTimer)
    messageTimer = null
  }
  message.text = text
  message.type = type
  if (!text) return
  messageTimer = setTimeout(() => {
    message.text = ''
    messageTimer = null
  }, 2600)
}

const feedbackDraftManager = createLocalDraftManager(FEEDBACK_DRAFT_SCOPE, {
  collect: buildFeedbackDraftData,
  collectFallback: buildFeedbackDraftFallbackData,
  isEmpty: isFeedbackDraftEmpty,
  onFallback: () => setMessage('反馈文字草稿已自动保存，截图较大需重新选择。', 'info')
})

const handleFeedbackBeforeUnload = () => {
  if (ready.value) feedbackDraftManager?.flush()
}

const releasePreviews = () => {
  revokePreviewList(screenshotPreviews.value)
  screenshotPreviews.value = []
}

const scrollToScreenshotUpload = async () => {
  await nextTick()
  scrollImageUploadIntoView(feedbackScreenshotUploadSectionRef.value)
}

const processScreenshotFiles = async (files = [], options = {}) => {
  if (busy.value) return false

  const selectedFiles = Array.from(files || []).filter(Boolean)
  if (!selectedFiles.length) return false

  const remainingCount = Math.max(0, SCREENSHOT_LIMIT - screenshotFiles.value.length)
  if (remainingCount <= 0) {
    setMessage('最多上传 6 张截图，请先移除已有截图后再添加。', 'error')
    return false
  }

  const filesToProcess = selectedFiles.slice(0, remainingCount)
  if (selectedFiles.length > remainingCount) {
    setMessage('最多上传 6 张截图，已自动保留前 6 张。', 'error')
  }

  screenshotProcessing.value = true
  let uploaded = false

  try {
    const result = await prepareImagePreviewList(filesToProcess, {
      limit: SCREENSHOT_LIMIT,
      existingCount: screenshotFiles.value.length,
      maxUploadBytes: 500 * 1024,
      maxWidth: 1600
    })

    if (result.files.length) {
      screenshotFiles.value = [...screenshotFiles.value, ...result.files].slice(0, SCREENSHOT_LIMIT)
      screenshotPreviews.value = [...screenshotPreviews.value, ...result.previews].slice(0, SCREENSHOT_LIMIT)
      const draftAssets = await Promise.all(result.files.map(async (file) => {
        try {
          return await fileToDraftAsset(file)
        } catch {
          return null
        }
      }))
      screenshotDraftAssets.value = [
        ...screenshotDraftAssets.value,
        ...draftAssets
      ].slice(0, SCREENSHOT_LIMIT)
      uploaded = true
    }

    if (result.failedCount) {
      setMessage('部分截图无法读取或格式不支持，请尽量上传 JPG、PNG、WEBP 截图。', 'error')
    } else if (result.files.length) {
      setMessage('截图已压缩处理，可以发布反馈。', 'success')
    }
  } catch (error) {
    setMessage(error?.message || '截图处理失败，请更换图片后重试。', 'error')
  } finally {
    screenshotProcessing.value = false
  }

  if (uploaded && options.follow) {
    await scrollToScreenshotUpload()
  }

  return uploaded
}

const handleScreenshotChange = async (event) => {
  const selectedFiles = Array.from(event.target.files || [])
  event.target.value = ''
  await processScreenshotFiles(selectedFiles)
}

const openScreenshotPicker = () => {
  if (busy.value) return
  document.getElementById('feedback-screenshots')?.click()
}

const handleScreenshotDragEnter = (event) => {
  if (!isDesktopImageDropEnabled() || !hasImageInDataTransfer(event.dataTransfer)) return
  screenshotDragDepth += 1
  isScreenshotDragActive.value = true
}

const handleScreenshotDragOver = (event) => {
  if (!isDesktopImageDropEnabled() || !hasImageInDataTransfer(event.dataTransfer)) return
  event.dataTransfer.dropEffect = 'copy'
  isScreenshotDragActive.value = true
}

const handleScreenshotDragLeave = () => {
  if (!isDesktopImageDropEnabled()) return
  screenshotDragDepth = Math.max(screenshotDragDepth - 1, 0)
  if (screenshotDragDepth === 0) {
    isScreenshotDragActive.value = false
  }
}

const handleScreenshotDrop = async (event) => {
  if (!isDesktopImageDropEnabled()) return
  screenshotDragDepth = 0
  isScreenshotDragActive.value = false
  const files = getImageFilesFromDataTransfer(event.dataTransfer)
  if (!files.length) {
    setMessage('请拖入图片文件。', 'error')
    return
  }
  await processScreenshotFiles(files, { follow: true })
}

const handleScreenshotPaste = async (event) => {
  const files = getImageFilesFromClipboardEvent(event)
  if (!files.length) {
    setMessage('剪贴板里没有可上传的图片。', 'error')
    return
  }
  event.preventDefault()
  screenshotDragDepth = 0
  isScreenshotDragActive.value = false
  await processScreenshotFiles(files, { follow: true })
}

const handleWindowScreenshotPaste = async (event) => {
  if (event.defaultPrevented || busy.value || previewUrl.value) return
  const files = getImageFilesFromClipboardEvent(event)
  if (!files.length) return
  event.preventDefault()
  screenshotDragDepth = 0
  isScreenshotDragActive.value = false
  await processScreenshotFiles(files, { follow: true })
}

async function editScreenshot(index) {
  if (busy.value) return
  screenshotProcessing.value = true
  try {
    const item = screenshotPreviews.value[index]
    const file = screenshotFiles.value[index]
    const photos = item.sources || [{ id: 'shot', file, img: await loadImageFromFile(file) }]
    editing.value = { index, photos, layout: item.layout || createAutoIssuePhotoComposition(photos) }
  } catch {
    setMessage('截图读取失败，请重新选择。', 'error')
  } finally { screenshotProcessing.value = false }
}

async function saveScreenshot(file, layout) {
  const { index, photos } = editing.value
  const asset = await fileToDraftAsset(file)
  const url = URL.createObjectURL(file)
  revokeObjectUrl(screenshotPreviews.value[index].url)
  screenshotPreviews.value[index] = { file, url, layout, sources: photos }
  screenshotFiles.value[index] = file
  screenshotDraftAssets.value = screenshotDraftAssets.value.map((old, i) => i === index ? asset : old)
}

const removeScreenshot = (index) => {
  revokeObjectUrl(screenshotPreviews.value[index]?.url)
  const nextFiles = screenshotFiles.value.filter((_, fileIndex) => fileIndex !== index)
  const nextPreviews = screenshotPreviews.value.filter((_, previewIndex) => previewIndex !== index)
  const nextDraftAssets = screenshotDraftAssets.value.filter((_, assetIndex) => assetIndex !== index)
  screenshotFiles.value = nextFiles
  screenshotPreviews.value = nextPreviews
  screenshotDraftAssets.value = nextDraftAssets
}

const resetForm = () => {
  form.feedback_type = 'Bug反馈'
  form.module = '巡检系统'
  form.description = ''
  screenshotFiles.value = []
  screenshotDraftAssets.value = []
  releasePreviews()
  isScreenshotDragActive.value = false
  screenshotDragDepth = 0
  clearFileInputsById(['feedback-screenshots', 'feedback-screenshots-camera'])
  feedbackDraftManager?.clear()
}

const restoreFeedbackDraft = async () => {
  const draft = feedbackDraftManager?.load()?.data
  if (!draft || isFeedbackDraftEmpty(draft)) return false

  await feedbackDraftManager.pause(async () => {
    const draftForm = draft.form || {}
    form.feedback_type = props.feedbackTypes.includes(draftForm.feedback_type)
      ? draftForm.feedback_type
      : 'Bug反馈'
    form.module = props.moduleOptions.includes(draftForm.module)
      ? draftForm.module
      : '巡检系统'
    form.description = draftForm.description || ''

    const restoredAssets = Array.isArray(draft.screenshots) ? draft.screenshots.slice(0, SCREENSHOT_LIMIT) : []
    const restoredFiles = []
    const restoredPreviews = []
    const restoredDraftAssets = []
    for (const asset of restoredAssets) {
      try {
        const file = await draftAssetToFile(asset)
        if (!file) continue
        restoredFiles.push(file)
        restoredDraftAssets.push(asset)
        restoredPreviews.push({
          file,
          url: URL.createObjectURL(file)
        })
      } catch {
        // 图片草稿损坏时跳过，文字草稿仍然恢复。
      }
    }

    screenshotFiles.value = restoredFiles
    screenshotDraftAssets.value = restoredDraftAssets
    releasePreviews()
    screenshotPreviews.value = restoredPreviews
  })

  setMessage('已恢复上次未提交的反馈草稿。', 'success')
  return true
}

const validateForm = () => {
  if (!form.feedback_type) return '请选择反馈类型。'
  if (!form.module) return '请选择问题模块。'
  if (!form.description.trim()) return '请填写详细说明。'
  return ''
}

const submitFeedback = async () => {
  if (busy.value) return

  const error = validateForm()
  if (error) {
    setMessage(error, 'error')
    return
  }

  try {
    submitting.value = true
    const payload = new FormData()
    payload.append('feedback_type', form.feedback_type)
    payload.append('module', form.module)
    payload.append('description', form.description)
    screenshotFiles.value.forEach((file) => {
      payload.append('screenshots', file)
    })
    const response = await axios.post('/api/feedbacks', payload, {
      timeout: 120000
    })
    resetForm()
    submitting.value = false
    emit('published', response.data?.ai_title_generated === false
      ? '反馈已提交，标题生成失败，已使用默认标题。'
      : '反馈已发布。')
  } catch (error) {
    const isTimeout = error?.code === 'ECONNABORTED'
    setMessage(
      isTimeout
        ? '反馈提交超时，请检查截图大小或稍后重试。'
        : error?.response?.data?.error || '反馈提交失败。',
      'error'
    )
  } finally {
    submitting.value = false
  }
}

watch(
  [() => form.feedback_type, () => form.module, () => form.description, screenshotDraftAssets],
  () => {
    if (!ready.value) return
    feedbackDraftManager?.scheduleSave()
  },
  { deep: true }
)

onMounted(async () => {
  window.addEventListener('paste', handleWindowScreenshotPaste)
  window.addEventListener('beforeunload', handleFeedbackBeforeUnload)
  try {
    await restoreFeedbackDraft()
  } catch {
    setMessage('无法读取本机草稿，可直接填写。', 'error')
  } finally {
    ready.value = true
  }
})

onBeforeUnmount(() => {
  handleFeedbackBeforeUnload()
  feedbackDraftManager?.destroy()
  window.removeEventListener('paste', handleWindowScreenshotPaste)
  window.removeEventListener('beforeunload', handleFeedbackBeforeUnload)
  if (messageTimer) clearTimeout(messageTimer)
  releasePreviews()
})
</script>

<style scoped>
.composer { display: flex; flex-direction: column; min-height: 0; }
.author { display: flex; flex-wrap: wrap; gap: 6px; font-size: 13px; color: var(--muted); margin-bottom: 22px; }
.author strong { color: var(--ink); }
.author span { margin-left: auto; }
fieldset { margin: 0; padding: 0; border: 0; min-width: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
fieldset label, .attachment { display: grid; min-width: 0; font-size: 14px; font-weight: 650; gap: 9px; }
.description, fieldset > small { grid-column: 1 / -1; }
small { color: var(--muted); line-height: 1.6; font-weight: normal; font-size: 12px; }
fieldset > small { margin-top: -12px; }
.field-title { display: flex; align-items: center; justify-content: space-between; }
.attachment { margin-top: 20px; }
.upload-input { display: none; }
.upload-zone {
  display: grid; place-items: center; gap: 6px; padding: 18px 12px; border: 1px dashed #a8c8ce;
  color: var(--teal); border-radius: 14px; background: #f5fafb; cursor: pointer; text-align: center;
}
.upload-zone:hover, .upload-zone.drag-active { border-color: var(--teal); background: #e8f8f6; }
.upload-zone[aria-disabled="true"] { opacity: .65; pointer-events: none; }
.upload-trigger-group { display: none; gap: 10px; }
.upload-trigger { padding: 8px 14px; border: 1px solid #b7dcda; background: #fff; border-radius: 8px; cursor: pointer; }
.screenshot-preview-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(112px,1fr)); gap: 10px; }
.screenshot-preview { position: relative; aspect-ratio: 1; }
.screenshot-preview img { width: 100%; height: 100%; object-fit: cover; border: 1px solid var(--line); border-radius: 10px; }
.enlarge-shot { display: block; width: 100%; height: 100%; padding: 0; border: 0; background: transparent; cursor: zoom-in; }
.remove-shot, .edit-shot { position: absolute; bottom: 5px; right: 5px; color: #fff; font-size: 12px; background: #112c40e6; padding: 8px 10px; border: 0; border-radius: 6px; cursor: pointer; }
.edit-shot { right: auto; left: 5px; background: #066e74; }
@media (pointer: coarse), (max-width: 700px) {
  .upload-trigger-group { display: flex; }
  .upload-zone strong { display: none; }
}
@media (max-width: 540px) {
  .author span { width: 100%; }
  fieldset { grid-template-columns: 1fr; gap: 16px; }
}
</style>
