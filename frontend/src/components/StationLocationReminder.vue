<template>
  <div v-if="waiting && !visible" class="location-progress" role="status">
    <span>正在核对站点位置…</span>
    <button type="button" @click="finish(true)">跳过核对并提交</button>
  </div>
  <dialog v-if="visible" ref="dialog" class="location-dialog" aria-labelledby="location-title" @cancel.prevent="finish(false)">
    <header>
      <span class="location-kicker">站点位置核对 · 仅提醒</span>
      <h3 id="location-title">请核对所选站点</h3>
      <strong>{{ stationName }}</strong>
    </header>
    <div class="location-body" role="status" aria-live="polite">
      <div class="location-message" :class="{ checking }">
        {{ checking ? '正在重新定位…' : retryFailed ? '未能取得新的可靠定位，以下为上次核对结果。' : '当前位置可能在所选站点 1 公里以外，请核对站名。' }}
      </div>
      <div class="location-metrics">
        <div><span>距所选站点约</span><strong>{{ (result.distance / 1000).toFixed(2) }} <small>公里</small></strong></div>
        <div v-if="result.accuracy !== null"><span>设备定位精度约</span><strong>{{ Math.round(result.accuracy) }} <small>米</small></strong></div>
      </div>
      <p>仅供防止选错站点，不限制异地登记或复核。定位可能有偏差，请以实际情况为准。</p>
      <p class="location-privacy">经授权获取一次设备位置，通过高德转换坐标用于本次核对，不写入业务记录或保存位置轨迹。</p>
      <button type="button" class="location-retry" :disabled="checking" @click="locate">重新定位</button>
    </div>
    <footer>
      <button autofocus type="button" class="btn btn-secondary" @click="finish(false)">返回核对</button>
      <button type="button" class="btn btn-primary" @click="finish(true)">仍然提交</button>
    </footer>
  </dialog>
</template>

<script setup>
import { ref, nextTick, onBeforeUnmount } from 'vue'
import { loadAmapSdk } from '@/utils/amapSdk'
import { checkStationProximity, createStationLocator, nearestStation } from '@/utils/stationProximity'

const dialog = ref(null), visible = ref(false), stationName = ref(''), result = ref({})
const waiting = ref(false), checking = ref(false), retryFailed = ref(false)
let resolver, station, controller, progressTimer, sequence = 0, disposed = false
let locator
const readFix = (signal, retry) => {
  locator ??= createStationLocator({
    geolocation: navigator.geolocation, permissions: navigator.permissions,
    secure: window.isSecureContext, loadMap: loadAmapSdk,
  })
  return locator(signal, retry)
}
async function findNearest(stations, signal, retry) {
  if (disposed || !window.matchMedia('(max-width: 768px)').matches) return null
  const fix = await readFix(signal, retry)
  return nearestStation(stations, fix)
}
const finish = accepted => {
  sequence++
  clearTimeout(progressTimer)
  waiting.value = checking.value = false
  controller?.abort()
  dialog.value?.close?.()
  visible.value = false
  result.value = {}
  const resolve = resolver
  resolver = null
  resolve?.(accepted)
}
const locate = async () => {
  if (checking.value || !resolver) return
  const request = ++sequence
  checking.value = true
  retryFailed.value = false
  if (!visible.value) progressTimer = setTimeout(() => { waiting.value = true }, 650)
  let value
  try {
    controller = new AbortController()
    value = await checkStationProximity(station, { readFix, signal: controller.signal, retry: visible.value })
  } catch {
    value = { kind: 'unavailable' }
  }
  if (request !== sequence || !resolver) return
  clearTimeout(progressTimer)
  waiting.value = checking.value = false
  if (value.kind !== 'outside') {
    // A failed manual retry must not submit on behalf of someone reviewing a warning.
    if (visible.value && value.kind !== 'near') retryFailed.value = true
    else finish(true)
    return
  }
  result.value = value
  if (visible.value) return
  visible.value = true
  await nextTick()
  if (request !== sequence || !resolver) return
  try { dialog.value.showModal() }
  catch { finish(true) }
}
const confirm = async value => {
  // Width follows the same mobile breakpoint as the registration/review pages.
  // Desktop never requests permission, loads the map SDK or waits for location.
  if (!window.matchMedia('(max-width: 768px)').matches) return true
  if (disposed || resolver) return false
  if (typeof window.HTMLDialogElement?.prototype.showModal !== 'function') return true
  station = value
  stationName.value = value?.station_name || '所选站点'
  const promise = new Promise(resolve => { resolver = resolve })
  locate()
  return promise
}
defineExpose({ confirm, findNearest })
onBeforeUnmount(() => { disposed = true; finish(false) })
</script>

<style scoped>
.location-progress { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px; color: #526681; font-size: 13px; }
.location-progress button { border: none; background: none; padding: 12px 0; color: #155f80; font: inherit; font-weight: 650; cursor: pointer; }
.location-dialog { width: min(440px, calc(100vw - 28px)); max-height: calc(100dvh - 32px); box-sizing: border-box; padding: 0; border: 1px solid #dbe4ee; border-radius: 20px; color: #243c50; background: #fff; box-shadow: 0 24px 80px #0f172a40; }
.location-dialog[open] { display: flex; flex-direction: column; }
.location-dialog::backdrop { background: #0f172a85; }
header { padding: 22px 20px; color: white; background: linear-gradient(120deg, #133650, #1c6777); }
.location-kicker { font-size: 12px; color: #c3e6ed; font-weight: 600; }
h3 { margin: 10px 0; font-size: 20px; }
header strong { font-size: 16px; overflow-wrap: anywhere; }
.location-body { overflow: auto; padding: 20px; }
.location-message { padding: 12px; border: 1px solid #edd5ab; border-radius: 12px; color: #8b5310; background: #fff7e9; font-size: 14px; font-weight: 600; line-height: 1.7; }
.location-message.checking { background: #eef6fb; border-color: #c8dce9; color: #265d7a; }
.location-metrics { display: flex; flex-wrap: wrap; gap: 14px; margin: 18px 0; }
.location-metrics > div { flex: 1; min-width: 110px; }
.location-metrics span { display: block; font-size: 12px; color: #667b8d; }
.location-metrics strong { display: block; margin-top: 6px; font-size: 23px; font-variant-numeric: tabular-nums; }
.location-metrics small { font-size: 12px; font-weight: 400; }
p { font-size: 13px; line-height: 1.7; margin: 14px 0 0; }
.location-privacy { color: #718294; font-size: 12px; }
.location-retry { margin-top: 14px; border: 0; background: transparent; padding: 6px 0; color: #216a99; font-size: 14px; font-weight: 600; cursor: pointer; }
footer { display: flex; gap: 10px; padding: 16px 20px; border-top: 1px solid #e2e8f0; }
footer .btn { flex: 1; min-height: 44px; height: auto; padding: 10px 8px; font-size: 14px; white-space: normal; }
</style>
