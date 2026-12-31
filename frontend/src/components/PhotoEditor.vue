<template>
  <Teleport :to="host">
    <dialog ref="dialog" aria-labelledby="editor-title" class="studio" @cancel.prevent="close" @keydown.stop="shortcut">
      <header>
        <button type="button" class="exit" aria-label="取消编辑" title="取消编辑" @click="close" :disabled="saving">
          <svg viewBox="0 0 24 24"><path d="m6 6 12 12M6 18 18 6" /></svg>
        </button>
        <h3 id="editor-title">{{ title }}</h3>
        <div class="history">
          <button type="button" :disabled="!canUndo || blocked" title="撤销 (Ctrl + Z)" aria-label="撤销" @click="restore(-1)">
            <svg viewBox="0 0 24 24"><path d="m8 4-5 5 5 5M3 9h11a6 6 0 0 1 0 12h-3" /></svg>
          </button>
          <button type="button" :disabled="!canRedo || blocked" title="恢复 (Ctrl + Shift + Z)" aria-label="恢复" @click="restore(1)">
            <svg viewBox="0 0 24 24"><path d="m16 4 5 5-5 5M21 9H10a6 6 0 0 0 0 12h3" /></svg>
          </button>
          <button type="button" :disabled="blocked" @click="reset">重置</button>
        </div>
        <button type="button" class="save" :disabled="blocked" @click="save">{{ saving ? '保存中…' : '保存照片' }}</button>
      </header>

      <div class="workspace" :inert="saving">
        <main class="preview">
          <div ref="board" class="board" :class="{ drawing: !['select','swap','crop'].includes(tool) }"
            @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="finish"
            @lostpointercapture="finish" @wheel.prevent="magnify($event.deltaY > 0 ? 0.85 : 1.18, $event)">
            <KStage ref="stage" :config="size">
              <KLayer>
                <KGroup :config="view">
                  <KImage :config="background" />
                  <component :is="nodes[shapeTypes[shape.kind]]" v-for="shape in shapes" :key="shape.config.id"
                    :config="shape.config" />
                  <KRect v-if="guide" :config="guide" />
                </KGroup>
                <KTransformer ref="transformer" :config="transformConfig"
                  @transformstart="transforming = true" @transformend="transformEnd" />
              </KLayer>
            </KStage>
          </div>
          <div v-if="error" role="alert" class="warning">{{ error }}</div>
          <div class="view-controls">
            <span>{{ draft.width }} × {{ draft.height }}</span>
            <button type="button" title="缩小视图" aria-label="缩小视图" @click="magnify(0.8)">−</button>
            <button type="button" class="fit" title="适应窗口" @click="fit">{{ Math.round(zoom * 100) }}%</button>
            <button type="button" title="放大视图" aria-label="放大视图" @click="magnify(1.25)">+</button>
            <button type="button" class="rotate" title="将当前照片顺时针旋转 90 度" :disabled="blocked" @click="rotate">
              <svg viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2 7M20 4v7h-7" /></svg>旋转
            </button>
          </div>
        </main>

        <aside>
          <div v-if="textPoint" class="text-form">
            <label for="photo-label">文字标注</label>
            <input id="photo-label" ref="textInput" v-model="textValue" maxlength="64" placeholder="请输入文字"
              @keydown.enter.prevent="!$event.isComposing && finishText()" />
            <button type="button" @click="textPoint = null">取消</button>
            <button type="button" class="save" :disabled="!textValue.trim()" @click="finishText">确定</button>
          </div>
          <template v-else>
            <div v-if="photos.length > 1" class="layout-strip">
              <button type="button" class="change-layout" :disabled="busy" @click="cycleLayout">
                换布局 <small>{{ (draft.variant || 0) + 1 }}/{{ draft.variants }}</small>
              </button>
              <div class="sources" role="group" aria-label="选择照片">
                <button v-for="(item, i) in draft.items" :key="item.photoId" type="button" :disabled="busy"
                  :aria-label="`照片 ${i + 1}`" :aria-pressed="(swapSource ?? tile.photoId) === item.photoId"
                  :class="{active: (swapSource ?? tile.photoId) === item.photoId}" @click="choosePhoto(item.photoId)">
                  <img :src="photos.find(p => p.id === item.photoId).url" alt="" />{{ i + 1 }}
                </button>
              </div>
            </div>
            <div class="tools" role="group" aria-label="编辑工具">
              <button v-for="[key,label,path] in tools" :key="key" type="button" :aria-pressed="tool === key"
                :disabled="busy || (key === 'swap' && photos.length < 2)" :class="{active:tool === key}" @click="setTool(key)">
                <svg viewBox="0 0 24 24"><path :d="path" /></svg>{{ label }}
              </button>
              <button type="button" class="rotate" :disabled="blocked" @click="rotate">
                <svg viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2 7M20 4v7h-7" /></svg>旋转
              </button>
            </div>
            <div class="context">
              <template v-if="tool === 'crop'">
                <label class="range">裁剪
                  <input type="range" min="1" max="3" step="0.01" :value="tile.scale" aria-label="裁剪缩放"
                    @input="crop(Number($event.target.value))" @change="commit" />
                  {{ Math.round(tile.scale * 100) }}%
                </label>
              </template>
              <template v-else-if="showStyle">
                <div class="palette">
                  <button v-for="[hex,name] in palette" :key="hex" type="button" :aria-label="name"
                    :aria-pressed="color === hex" :style="{ '--swatch': hex }" @click="style('color',hex)" />
                </div>
                <label class="range">{{ textTool ? '字号' : '粗细' }}
                  <input type="range" min="2" max="24" :value="weight" :aria-label="textTool ? '字号' : '标注粗细'"
                    @input="style('weight', Number($event.target.value), false)" @change="commit" />
                  {{ textTool ? weight * 3 + 14 : weight }}
                </label>
              </template>
              <div v-if="mark" class="selection">
                <button v-if="mark.kind === 'text'" type="button" @click="editText()">改文字</button>
                <button type="button" class="remove" @click="removeMark">删除标注</button>
              </div>
            </div>
            <p class="hint">{{ tip }}</p>
          </template>
        </aside>
      </div>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Stage as KStage, Layer as KLayer, Group as KGroup, Rect as KRect, Image as KImage,
  Transformer as KTransformer, Arrow, Text, Ellipse, Line } from 'vue-konva'
import { exportIssuePhotoCompositionFile } from '@/utils/imageComposer'
import { shapeTypes } from '@/utils/photoMarks'
import { lockPhotoPreviewScroll } from '@/utils/photoPreview'
import { usePhotoCanvas } from './usePhotoCanvas'

const props = defineProps({
  photos: { type: Array, required: true },
  composition: { type: Object, required: true },
  title: { type: String, default: '图片编辑' },
  savePhoto: { type: Function, required: true },
})
const emit = defineEmits(['close'])
const host = shallowRef(document.fullscreenElement || document.body)
const dialog = ref(null), textInput = ref(null), saving = ref(false), error = ref('')
const nodes = { Image: KImage, Rect: KRect, Arrow, Ellipse, Text, Line }
const tools = [
  ['select','选择','M4 3 20 13l-7 1 4 6-3 2-4-7-4 5Z'],
  ['crop','裁剪','M7 3v14h14M3 7h14v14'],
  ['swap','换位','M3 7h17l-4-4M21 17H4l4 4'],
  ['circle','圆形','M3 12a9 9 0 1 1 18 0 9 9 0 1 1-18 0'],
  ['box','矩形','M3 5h18v14H3Z'],
  ['arrow','箭头','M4 20 20 4M10 4h10v10'],
  ['pen','画笔','M3 20l1-5L16 3l5 5L9 20ZM13 6l5 5'],
  ['text','文字','M4 7V4h16v3M12 4v16M8 20h8'],
  ['mosaic','马赛克','M3 3h18v18H3ZM3 9h18M3 15h18M9 3v18M15 3v18M4 4l4 4m2 2 4 4m2 2 4 4'],
]
const palette = [
  ['#ef3546','红色'],['#ffbe18','黄色'],['#20d282','绿色'],['#2987ff','蓝色'],['#ffffff','白色'],['#161e30','黑色'],
]
const { board, stage, transformer, draft, size, zoom, view, tool, color, weight, mark, tile, shapes,
  background, guide, transformConfig, transforming, busy, canUndo, canRedo, swapSource, textPoint,
  textValue, editText, finishText, setTool, choosePhoto, style, rotate, crop, reset, removeMark,
  restore, commit, fit, magnify, transformEnd, start, move, finish, cycleLayout } = usePhotoCanvas(props)
const blocked = computed(() => busy.value || saving.value || !!textPoint.value)
const current = computed(() => mark.value?.kind || tool.value)
const textTool = computed(() => current.value === 'text')
const showStyle = computed(() => ['arrow','circle','box','pen','text'].includes(current.value))
const tip = computed(() => {
  if (mark.value) return '拖动标注可移动，拖动圆点调整大小。'
  return {
    select: '点击标注可修改。滚轮或双指缩放视图，不影响成片。',
    crop: '选择照片，拉动滑块放大，再拖动取景。',
    swap: '依次点选两张照片，或拖到另一张照片上。',
    text: '点击画面，选择文字放置位置。',
    mosaic: '拖出矩形，给选中区域打马赛克。',
    pen: '在画面上自由绘制，切到选择可调整。',
    arrow: '从起点拖向需要指出的位置。',
  }[tool.value] || '在画面上拖动绘制，松开后可调整。'
})
watch(textPoint, async point => {
  if (point) { await nextTick(); textInput.value?.focus() }
})

function close() {
  if (saving.value) return
  if (textPoint.value) { textPoint.value = null; return }
  emit('close')
}
async function save() {
  if (blocked.value) return
  saving.value = true
  error.value = ''
  try {
    const layout = JSON.parse(JSON.stringify(draft.value))
    const file = await exportIssuePhotoCompositionFile(props.photos, layout)
    await props.savePhoto(file, layout)
    emit('close')
  } catch (err) {
    error.value = err?.message || '保存失败，请重试。'
  } finally { saving.value = false }
}
function shortcut(event) {
  if (blocked.value || event.target.tagName === 'INPUT') return
  const key = event.key.toLowerCase()
  if (['delete','backspace'].includes(key)) removeMark()
  if ((event.ctrlKey || event.metaKey) && ['z','y'].includes(key)) {
    event.preventDefault()
    restore(event.shiftKey || key === 'y' ? 1 : -1)
  }
}
let unlock
onMounted(() => {
  unlock = lockPhotoPreviewScroll(document.body)
  dialog.value.showModal()
})
onBeforeUnmount(() => { dialog.value?.close(); unlock?.() })
</script>

<style scoped src="./photoEditor.css"></style>
