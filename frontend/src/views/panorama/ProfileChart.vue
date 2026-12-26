<script setup>
import { ref, onMounted, onBeforeUnmount, watch, nextTick } from 'vue'
import { init, use } from 'echarts/core'
import { BarChart, LineChart, ScatterChart, RadarChart, PieChart } from 'echarts/charts'
import { TooltipComponent, GridComponent, RadarComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([
  BarChart,
  LineChart,
  ScatterChart,
  RadarChart,
  PieChart,
  TooltipComponent,
  GridComponent,
  RadarComponent,
  CanvasRenderer,
])
const props = defineProps({ items: Object, type: String, title: String })
const emit = defineEmits(['hit'])
const el = ref()
let chart, observer
const colors = ['#09857c', '#4373cb', '#ef9941', '#ca6362', '#705eb7', '#43acba', '#8298ac']
const shades = { 绿: '#4de2ae', 红: '#ff6571', 蓝: '#66acff', 橙: '#ffba57' }
function render() {
  if (!chart) return
  const names = Object.keys(props.items),
    values = Object.values(props.items),
    type = props.type || 'bar'
  const option = {
    color: colors,
    animationDuration: 260,
    tooltip: { confine: true, renderMode: 'richText' },
    grid: { left: 12, right: 34, bottom: 16, top: 14, containLabel: true },
  }
  const cat = {
    type: 'category',
    data: names,
    axisLabel: { width: 114, overflow: 'truncate', color: '#52637c' },
    axisTick: { show: false },
    axisLine: { show: false },
  }
  const value = { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: '#e6eef4' } } }
  if (type === 'map') {
    const points = values.filter((x) => Number(x.longitude) && Number(x.latitude))
    const axis = { ...value, min: 'dataMin', max: 'dataMax', show: false }
    option.xAxis = axis
    option.yAxis = axis
    option.grid = { left: 32, right: 32, top: 28, bottom: 28 }
    option.series = [
      {
        type: 'scatter',
        symbolSize: 14,
        emphasis: { scale: 1.7 },
        data: points.map((x) => ({
          name: x.name + ' · ' + x.grade + ' · ' + (x.rect == null ? '无反馈' : (x.rect * 100).toFixed(1) + '%'),
          value: [+x.longitude, +x.latitude],
          station: x.id,
          symbol: x.is_consolidated === '是' ? 'diamond' : 'circle',
          itemStyle: {
            color: shades[x.grade] || '#a9b9ce',
            opacity: x.rect == null ? 0.52 : 0.55 + 0.45 * x.rect,
            shadowBlur: 12,
            shadowColor: shades[x.grade] || '#7187a2',
          },
        })),
      },
    ]
    option.tooltip.formatter = (p) => p.name
  } else if (type === 'radar') {
    option.radar = {
      indicator: names.map((name) => ({ name, max: Math.max(1, ...values) })),
      radius: '52%',
      axisName: { color: '#2e4b65', fontSize: 11 },
    }
    option.series = [{ type, name: props.title, areaStyle: { opacity: 0.24 }, data: [{ value: values }] }]
  } else if (type === 'pie') {
    option.series = [
      {
        type,
        radius: ['43%', '69%'],
        avoidLabelOverlap: true,
        data: names.map((name, i) => ({ name, value: values[i] })),
        label: { formatter: '{b} {c}' },
      },
    ]
  } else if (type === 'line') {
    option.xAxis = cat
    option.yAxis = value
    option.series = [{ type, data: values, areaStyle: { opacity: 0.09 }, symbolSize: 9, connectNulls: false }]
  } else {
    option.yAxis = { ...cat, inverse: true, axisLabel: { ...cat.axisLabel, interval: 0 } }
    option.xAxis = value
    option.series = [
      {
        type: 'bar',
        data: values,
        barMaxWidth: 15,
        itemStyle: { borderRadius: 4 },
        label: { show: true, position: 'right' },
      },
    ]
  }
  chart.setOption(option, true)
}
onMounted(() => {
  chart = init(el.value)
  chart.on('click', (p) => emit('hit', props.type === 'map' ? p.data.station : p.name))
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(el.value)
  render()
})
watch(
  () => [props.items, props.type],
  () => nextTick(render),
)
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>
<template>
  <div
    ref="el"
    class="pa-plot"
    :aria-label="title"
    :style="{
      height:
        type === 'map'
          ? 'clamp(310px,48vh,650px)'
          : !type || type === 'bar'
            ? Math.max(226, Object.keys(items).length * 28 + 40) + 'px'
            : '256px',
    }"
  ></div>
</template>
