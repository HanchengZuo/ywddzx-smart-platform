<template>
  <Teleport :to="teleportTarget">
    <div class="photo-viewer-host" @keydown.esc.stop.prevent="hide" @click.stop>
      <div ref="container" @error.capture="showLoadError"></div>
      <PhotoComparison v-if="pair" :images="pair" />
      <span v-if="failed" class="photo-viewer-error" role="alert">图片加载失败，请关闭后重试。</span>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useViewer } from 'v-viewer'
import { lockPhotoPreviewScroll, rectificationPair } from '@/utils/photoPreview'
import PhotoComparison from './PhotoComparison.vue'

const props = defineProps({
  url: { type: String, required: true },
  title: { type: String, default: '图片预览' },
  images: { type: Array, default: () => [] },
  target: { type: [String, Object], default: null },
})
const emit = defineEmits(['close'])
const container = ref(null)
const fullscreen = shallowRef(document.fullscreenElement)
const parentDialog = document.activeElement?.closest('dialog[open]')
const teleportTarget = computed(() => props.target || parentDialog || fullscreen.value || 'body')
const failed = ref(false)
const images = computed(() =>
  props.images.some((image) => image.src === props.url)
    ? props.images
    : [{ src: props.url, alt: props.title }],
)
const pair = computed(() => rectificationPair(images.value))
const labels = {
  mix: '关闭图片预览',
  prev: '上一张',
  next: '下一张',
  'zoom-in': '放大图片',
  'zoom-out': '缩小图片',
  'one-to-one': '原始大小',
  reset: '适应窗口',
  'rotate-left': '向左旋转',
  'rotate-right': '向右旋转',
}

function labelControls() {
  for (const control of container.value.querySelectorAll('[role="button"][data-viewer-action]')) {
    const label = labels[control.dataset.viewerAction]
    if (label) {
      control.title = label
      control.setAttribute('aria-label', label)
    }
  }
}

function showLoadError(event) {
  if (event.target.closest('.viewer-canvas')) failed.value = true
}

// Keep Viewer.js inside the active native dialog or fullscreen element, never behind it.
const { show, hide, destroy } = useViewer({
  images,
  options: () => ({
    container: container.value,
    focus: !pair.value,
    title: (image) => image.alt,
    navbar: images.value.length > 1,
    navigation: images.value.length > 1,
    toolbar: {
      zoomOut: 'large',
      zoomIn: 'large',
      oneToOne: 'large',
      reset: 'large',
      rotateLeft: 'large',
      rotateRight: 'large',
    },
    transition: false,
    shown: labelControls,
    view: () => { failed.value = false },
    hidden: () => emit('close'),
  }),
})

function open() {
  destroy()
  if (!props.url) return emit('close')
  show(images.value.findIndex((image) => image.src === props.url))
}

function updateFullscreenTarget() {
  fullscreen.value = document.fullscreenElement
}

let previousFocus
let releaseScroll
onMounted(() => {
  previousFocus = document.activeElement
  releaseScroll = lockPhotoPreviewScroll(document.body)
  document.addEventListener('fullscreenchange', updateFullscreenTarget)
  open()
})
watch(() => props.url, open, { flush: 'post' })
onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', updateFullscreenTarget)
  destroy()
  releaseScroll?.()
  if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
})
</script>

<style scoped>
.photo-viewer-host {
  position: fixed;
  inset: 0;
  z-index: 100000;
  pointer-events: auto;
  overscroll-behavior: contain;
}
.photo-viewer-host :deep(.viewer-backdrop) {
  background: rgb(7 17 30 / 88%);
}
.photo-viewer-host :deep(.viewer-title) {
  font-size: 14px;
  font-weight: 600;
  text-shadow: 0 1px 4px #000;
  color: white;
  opacity: 1;
  margin-bottom: 14px;
}
.photo-viewer-host :deep(.viewer-toolbar > ul > li.viewer-large) {
  display: grid;
  place-items: center;
  width: min(40px, 12vw);
  height: 40px;
  margin: 0 3px;
  background-color: rgb(15 32 52 / 85%);
}
.photo-viewer-host :deep(.viewer-toolbar > ul > li.viewer-large::before) {
  margin: 0;
}
.photo-viewer-host :deep(.viewer-navbar),
.photo-viewer-host :deep(.viewer-toolbar),
.photo-viewer-host :deep(.viewer-title) {
  translate: 0 calc(0px - env(safe-area-inset-bottom, 0px));
}
.photo-viewer-host :deep(.viewer-toolbar > ul > li.viewer-large:hover),
.photo-viewer-host :deep(.viewer-toolbar > ul > li.viewer-large:focus-visible) {
  background-color: #166c83;
}
.photo-viewer-error {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 10000;
  width: max-content;
  max-width: 90%;
  color: #fff;
  pointer-events: none;
}
</style>
