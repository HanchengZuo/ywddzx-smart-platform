<template>
  <button type="button" class="compare-launch" @click="open">
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M12 2v20M9 5H3v14h6m6 0h6V5h-6M5 12h4m6 0h4" />
    </svg>
    整改前后对比
  </button>
  <dialog ref="dialog" class="comparison" aria-label="整改前后照片对比" @keydown.stop @close="active = false"
    @keydown.esc.prevent="dialog.close()" @click.stop>
    <template v-if="active">
      <header>
        <div role="group" aria-label="对比方式">
          <button type="button" :aria-pressed="!split" @click="split = false">并列查看</button>
          <button type="button" :aria-pressed="split" @click="split = true">滑动对比</button>
        </div>
        <button type="button" class="back" @click="dialog.close()">返回单图</button>
      </header>
      <section :class="{ split }" :style="{ '--position': position + '%' }">
        <figure v-for="(image, i) in images" :key="i">
          <img :src="image.src" :alt="image.alt" draggable="false" @error="failed = true" />
          <figcaption v-if="!split">{{ i ? '整改后' : '整改前' }}</figcaption>
        </figure>
        <template v-if="split">
          <span class="before">整改前</span><span class="after">整改后</span>
          <input v-model.number="position" type="range" min="0" max="100" aria-label="整改前照片显示比例"
            :aria-valuetext="position + '%'" @dblclick="position = 50" />
          <div class="divider" aria-hidden="true"><b>‹ ›</b></div>
        </template>
      </section>
      <footer v-if="failed" role="alert">照片加载失败，请返回单图重试。</footer>
      <footer v-else-if="split">左右拖动查看变化<button type="button" @click="position = 50">分界线居中</button></footer>
    </template>
  </dialog>
</template>

<script setup>
import { nextTick, ref } from 'vue'

defineProps({ images: { type: Array, required: true } })
const dialog = ref(null)
const active = ref(false)
const split = ref(false)
const position = ref(50)
const failed = ref(false)

async function open() {
  active.value = true
  failed.value = false
  await nextTick()
  dialog.value?.showModal()
}
</script>

<style scoped>
.compare-launch, .comparison button {
  border: 1px solid transparent;
  background: transparent;
  color: #e6f2fc;
  border-radius: 9px;
  padding: 0 12px;
  min-height: 40px;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.compare-launch {
  position: absolute;
  top: max(12px, env(safe-area-inset-top));
  left: 50%;
  transform: translateX(-50%);
  z-index: 3000;
  display: flex;
  align-items: center;
  gap: 7px;
  background: #0b3445;
  border-color: #69d9cd;
  white-space: nowrap;
}
.compare-launch:hover { background: #0a565d; }
.comparison {
  position: fixed;
  inset: 0;
  box-sizing: border-box;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left);
  border: 0;
  background: #091421;
  color: white;
  overscroll-behavior: contain;
}
.comparison[open] { display: flex; flex-direction: column; }
.comparison header, .comparison footer, .comparison header div { display: flex; align-items: center; gap: 6px; }
.comparison header { justify-content: space-between; padding: 10px 12px; }
.comparison header div { background: #1b3046; border-radius: 11px; padding: 3px; }
.comparison button[aria-pressed="true"] { color: #082933; background: #74e0cf; }
.comparison .back { border-color: #49667e; }
.comparison section { position: relative; display: flex; flex: 1; min-height: 0; gap: 3px; overflow: hidden; }
.comparison figure { position: relative; margin: 0; flex: 1; min-width: 0; min-height: 0; background: #050b12; }
.comparison img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; user-select: none; }
.comparison figcaption, .comparison section > span {
  position: absolute; top: 12px; left: 12px; border-radius: 7px; background: #213e60f2;
  padding: 6px 12px; font-size: 14px; font-weight: 700; color: #fff;
}
.comparison figure + figure figcaption, .comparison section .after { background: #006854f2; }
.comparison section .after { left: auto; right: 12px; }
.comparison .split figure { position: absolute; inset: 0; }
.split figure:nth-child(2) { clip-path: inset(0 0 0 var(--position)); }
.split input {
  position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; padding: 0;
  opacity: 0; touch-action: none; cursor: ew-resize;
}
.divider {
  position: absolute; inset: 0 auto 0 var(--position); width: 2px;
  background: white; pointer-events: none; box-shadow: 0 0 4px #102535;
}
.divider b {
  display: grid; place-items: center; position: absolute; top: 50%; transform: translate(-50%, -50%);
  width: 44px; height: 44px; border-radius: 50%; background: #086d70; border: 2px solid white;
  font-size: 22px;
}
.split input:focus-visible + .divider b { outline: 3px solid #6ef8dc; }
.comparison footer { justify-content: center; color: #c0cfe0; font-size: 13px; padding: 4px; }
.comparison footer button { color: #78e7d6; }
@media (orientation: portrait) {
  .comparison section { flex-direction: column; }
}
@media (max-width: 360px) {
  .comparison button { padding-inline: 7px; }
}
</style>
