<template>
  <section ref="frame" class="coverage-map" :class="{ fullscreen }" :aria-label="viewLabel + '站点分布'">
    <header class="coverage-map-toolbar">
      <div><span class="pin-key" :class="{ incomplete }" aria-hidden="true"></span><strong>{{ viewLabel }}站点</strong><small><b>{{ located.length }}</b> 座可定位</small></div>
      <div>
        <button class="map-tool" type="button" :disabled="!mapReady" title="仅调整地图视野，不重新查询数据" @click="fit">显示全部图钉</button>
        <button class="map-tool primary" type="button" :disabled="!canFullscreen" :aria-pressed="fullscreen" @click="toggleFullscreen"><span aria-hidden="true">{{ fullscreen ? '↙' : '↗' }}</span>{{ fullscreen ? '退出全屏' : '全屏地图' }}</button>
      </div>
    </header>
    <p v-if="fullscreenError" class="fullscreen-error" role="status">{{ fullscreenError }}</p>
    <div class="coverage-map-body">
      <div ref="canvas" class="coverage-map-canvas"></div>
      <div v-if="loading || error" class="coverage-map-state" role="status">
        <span v-if="loading" class="loading-ring" aria-hidden="true"></span>
        <strong>{{ error ? '暂时无法加载地图' : '正在加载地图' }}</strong>
        <p>{{ error || '站点锁定数据与地图资源独立加载，请稍候。' }}</p>
        <button v-if="error" class="map-tool" type="button" @click="initialize">重新加载地图</button>
      </div>
      <div v-else-if="mapReady && !located.length" class="coverage-map-empty" role="status">
        当前视图没有可定位的{{ viewLabel }}站点
      </div>
      <p class="coverage-map-caption">{{ incomplete ? '点击图钉查看未完成的检查表' : '图钉仅显示未锁定站点 · 点击图钉查看站点' }}</p>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { loadAmapSdk, SHANGHAI_CENTER, amapPinIcon, amapStationLabel } from '@/utils/amapSdk'
import { stationCoordinates, stationGapNote, gapLabels } from '@/utils/schedulingCoverage'

const props = defineProps({ incomplete:Boolean, stations: { type: Array, default: () => [] }, viewportKey: { type:String, default:'' }, selectedId: { type: [String, Number], default: '' } })
const viewLabel = computed(() => props.incomplete ? '已锁定未完成' : '未锁定')
const emit = defineEmits(['select'])
const frame = ref(null)
const canvas = ref(null)
const loading = ref(false)
const error = ref('')
const mapReady = ref(false)
const fullscreen = ref(false)
const fullscreenError = ref('')
const canFullscreen = typeof document !== 'undefined' && Boolean(document.documentElement.requestFullscreen)
const located = computed(() => props.stations.filter(station => stationCoordinates(station)))
let map = null
let sdk = null
let layer = null
let markers = []
let info = null
let disposed = false
let observer = null
let resizeFrame = 0
let fittedKey = null

function clearMarkers() {
  info?.close()
  if (layer) { map?.remove(layer); layer.clear(); layer = null }
  else if (markers.length) map?.remove(markers)
  markers = []
}

function fit() {
  if (!map) return
  const positions = located.value.map(stationCoordinates)
  if (positions.length === 1) map.setZoomAndCenter(13, positions[0], true)
  else if (positions.length) {
    // LabelsLayer pins are not ordinary map overlays; fit their coordinates explicitly.
    const lngs = positions.map(point => point[0])
    const lats = positions.map(point => point[1])
    map.setBounds(new sdk.Bounds([Math.min(...lngs), Math.min(...lats)], [Math.max(...lngs), Math.max(...lats)]), true, [65, 45, 70, 45])
  }
  else map.setZoomAndCenter(10.8, SHANGHAI_CENTER, true)
}

function focus(station) {
  if (!map || !stationCoordinates(station)) return
  const content = document.createElement('div')
  content.style.cssText = 'padding:8px 10px;max-width:250px;line-height:1.7;color:#243b53;'
  const title = document.createElement('strong')
  title.textContent = station.station_name
  const text = document.createElement('p')
  text.style.margin = '5px 0 0'
  text.textContent = `${station.region} · 本周期${viewLabel.value}${station.address ? ' · ' + station.address : ''}`
  content.append(title, text)
  if (props.incomplete) {
    const details = document.createElement('div')
    details.style.cssText = 'margin-top:6px;white-space:pre-line;font-size:13px;max-height:160px;overflow:auto'
    details.textContent = [stationGapNote(station), ...station.gaps.map(g => gapLabels[g.status] + ' · ' + g.name)].filter(Boolean).join('\n')
    content.append(details)
  }
  info ||= new sdk.InfoWindow({ offset: new sdk.Pixel(0, -24), autoMove: true, closeWhenClickMap: true })
  info.setContent(content)
  map.setZoomAndCenter(13, stationCoordinates(station), true)
  info.open(map, stationCoordinates(station))
}

function renderMarkers() {
  if (!map) return
  clearMarkers()
  const pin = amapPinIcon(props.incomplete ? '#be4141' : '#d97706')
  if (sdk.LabelsLayer && sdk.LabelMarker) {
    layer = new sdk.LabelsLayer({ zIndex: 120, collision: false })
    markers = located.value.map(station => {
      const marker = new sdk.LabelMarker({ name: String(station.station_id), position: stationCoordinates(station),
        zIndex:120,
        icon: { type: 'image', image: pin, size: [30, 36], anchor: 'bottom-center' },
        text: amapStationLabel(station.station_name) })
      marker.on('click', () => { emit('select', station.station_id); focus(station) })
      return marker
    })
    layer.add(markers)
    map.add(layer)
  } else {
    markers = located.value.map(station => {
      const content = document.createElement('div')
      content.style.cssText = 'display:flex;flex-direction:column;align-items:center;gap:4px;'
      const label = document.createElement('strong')
      label.textContent = station.station_name
      label.style.cssText = 'padding:2px 4px;white-space:nowrap;font-size:12px;color:#0f172a;background:#fffffff0;border-radius:4px;'
      const icon = document.createElement('img')
      icon.src = pin
      icon.width = 30
      icon.height = 36
      icon.alt = ''
      content.append(label, icon)
      const marker = new sdk.Marker({ position:stationCoordinates(station),title:station.station_name,content,anchor:'bottom-center',zIndex:120 })
      marker.on('click', () => { emit('select', station.station_id); focus(station) })
      return marker
    })
    map.add(markers)
  }
  if (fittedKey !== props.viewportKey) {
    fit()
    fittedKey = props.viewportKey
  }
}

async function initialize() {
  if (disposed || loading.value || map) return
  loading.value = true
  error.value = ''
  try {
    sdk = await loadAmapSdk()
    if (disposed || !canvas.value) return
    map = new sdk.Map(canvas.value, { center: SHANGHAI_CENTER, zoom: 10.8, resizeEnable: true, animateEnable: false })
    fittedKey = null
    mapReady.value = true
    renderMarkers()
  } catch (cause) {
    if (!disposed) {
      clearMarkers()
      map?.destroy()
      map = null
      mapReady.value = false
      error.value = cause.message || '请检查网络后重试，站点清单仍可正常查看。'
    }
  } finally {
    loading.value = false
  }
}

function resize() {
  cancelAnimationFrame(resizeFrame)
  resizeFrame = requestAnimationFrame(() => map?.resize())
}
async function toggleFullscreen() {
  fullscreenError.value = ''
  try {
    if (document.fullscreenElement === frame.value) await document.exitFullscreen()
    else await frame.value?.requestFullscreen()
  } catch { fullscreenError.value = '浏览器暂时无法切换全屏，请使用普通地图视图。' }
}
function fullscreenChanged() {
  fullscreen.value = document.fullscreenElement === frame.value
  nextTick(resize)
}
watch([() => props.stations, () => props.viewportKey], renderMarkers)
watch(() => props.selectedId, id => {
  const station = located.value.find(item => String(item.station_id) === String(id))
  if (station) focus(station)
})
defineExpose({ focus })
onMounted(() => {
  initialize()
  document.addEventListener('fullscreenchange', fullscreenChanged)
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(canvas.value) }
})
onBeforeUnmount(() => {
  disposed = true
  observer?.disconnect()
  cancelAnimationFrame(resizeFrame)
  document.removeEventListener('fullscreenchange', fullscreenChanged)
  clearMarkers()
  info?.close()
  map?.destroy()
  map = null
})
</script>

<style scoped>
.coverage-map { display: flex; flex-direction: column; min-width: 0; min-height: 0; height: 100%; overflow: hidden; border: 1px solid #acbfd0; border-radius: 12px; background: #e5edf4; }
.coverage-map.fullscreen { height: 100dvh; min-height: 0; border: 0; border-radius: 0; }
.coverage-map.fullscreen .coverage-map-body { min-height: 0; }
.fullscreen-error { margin: 0; padding: 11px 16px; background: #fff4de; color: #79521a; font-size: 13px; }
.coverage-map-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 16px; background: #eaf1f7; border-bottom: 1px solid #b6cadb; }
.coverage-map-toolbar > div { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.coverage-map-toolbar strong { color: #193d58; font-size: 15px; }
.coverage-map-toolbar small { padding: 4px 7px; color: #405a70; border: 1px solid #c3d3e0; border-radius: 5px; background: #fff; font-size: 12px; }
.coverage-map-toolbar small b { color: #79521a; font-variant-numeric: tabular-nums; }
.pin-key { width: 10px; height: 10px; border-radius: 50%; background: #d97706; box-shadow: 0 0 0 4px #ffe8bd; margin-right: 3px; }
.pin-key.incomplete { background: #be4141; box-shadow: 0 0 0 4px #fbe4e4; }
.map-tool { min-height: 39px; padding: 8px 11px; border: 1px solid #91adc3; border-radius: 7px; background: #fff; color: #274f6c; font: inherit; font-size: 13px; font-weight: 650; cursor: pointer; }
.map-tool:hover:not(:disabled) { background: #dceaf5; }
.map-tool.primary { color: #fff; border-color: #173f5d; background: #173f5d; }
.map-tool.primary:hover:not(:disabled) { background: #245c7f; }
.map-tool.primary > span { margin-right: 6px; }
.map-tool:disabled { cursor: not-allowed; opacity: .5; }
.map-tool:focus-visible { outline: 2px solid #126d9c; outline-offset: 3px; }
.coverage-map-body { position: relative; flex: 1; min-height: 0; }
.coverage-map-canvas { position: absolute; inset: 0; }
.coverage-map-state { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 14px; padding: 24px; color: #284e69; text-align: center; background: radial-gradient(ellipse at 30% 25%, #dce8f1, #eff4f8); }
.coverage-map-state strong { font-size: 17px; }
.coverage-map-state p { max-width: 360px; margin: 0; font-size: 14px; line-height: 1.8; }
.loading-ring { width: 30px; height: 30px; border: 3px solid #aec7da; border-top-color: #235f85; border-radius: 50%; animation: coverage-spin .8s linear infinite; }
.coverage-map-caption { position: absolute; left: 12px; bottom: 12px; max-width: calc(100% - 24px); margin: 0; padding: 8px 10px; border: 1px solid #bacddb; border-radius: 7px; color: #284f69; background: #fffffff5; font-size: 12px; line-height: 1.7; pointer-events: none; }
.coverage-map-empty { position: absolute; top: 20px; left: 50%; transform: translateX(-50%); width: max-content; max-width: calc(100% - 32px); padding: 13px 16px; border: 1px solid #b4cadb; border-radius: 9px; background: #fffffff5; color: #284f69; font-size: 14px; line-height: 1.8; text-align: center; box-shadow: 0 5px 24px #123b581a; pointer-events: none; }
@keyframes coverage-spin { to { transform: rotate(360deg); } }
@media (max-width: 1100px) { .coverage-map { height: 560px; min-height: 0; } .coverage-map.fullscreen { height: 100dvh; } }
@media (max-width: 600px) { .coverage-map { height: clamp(480px, 70dvh, 560px); } .coverage-map.fullscreen { height: 100dvh; } .coverage-map-toolbar { padding: 12px; gap: 10px; } .map-tool { min-height: 44px; } }
@media (prefers-reduced-motion: reduce) { .loading-ring { animation: none; } }
</style>
