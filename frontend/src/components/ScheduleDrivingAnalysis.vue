<template>
  <details class="road-panel" open>
    <summary>
      <span class="step">03</span>
      <span class="heading"><strong>路网校验与外勤分组</strong><small>候选站对 → 路线约束 → 推荐行程</small></span>
      <span class="state" :class="{ limited: remaining }">{{ stale ? '待重新计算' : remaining ? '有未填名额' : selected ? '已完成校验' : '无新增现场任务' }}</span>
    </summary>
    <div class="road-content">
      <div class="metrics">
        <div><small>有效候选站</small><strong>{{ analysis.candidate_count }} <small>站</small></strong><span>其中计量候选 {{ analysis.metering_candidates }} 站</span></div>
        <div><small>可同组候选站对</small><strong>{{ analysis.eligible_pairs }} <small>对</small></strong><span>超限 {{ analysis.over_limit_pairs }} · 不可达 {{ analysis.unreachable_pairs }}</span></div>
        <div><small>本次新增现场站</small><strong>{{ selected }} / {{ analysis.field_slots }} <small>站</small></strong><span>{{ analysis.field_team_count }} 组有新增名额{{ remaining ? ' · 空余 ' + remaining + ' 站' : '' }}</span></div>
      </div>
      <p class="rule">{{ method }}</p>
      <p v-if="analysis.screening" class="context">
        季度现场表 {{ analysis.screening.total }} 站 → 已锁定 {{ analysis.screening.locked }} 站、保留计划
        {{ analysis.screening.reserved }} 站、无可派检查项 {{ analysis.screening.unavailable }} 站；
        普通候选 {{ analysis.screening.ordinary_valid }} 站，另有 {{ analysis.screening.metering_only }} 个仅计量候选站。
      </p>
      <p v-if="analysis.trials" class="context">
        比较 {{ analysis.trials }} 种分组尝试，按计量入选数、总派站数、覆盖参考差额和组内通行成本择优；再按预计用时排列各组站序。
      </p>
      <p v-if="analysis.missing_coordinates || analysis.protected_stations" class="context">
        <span v-if="analysis.missing_coordinates">{{ analysis.missing_coordinates }} 个普通现场候选站坐标无效，未参与计算。</span>
        <span v-if="analysis.protected_stations">{{ analysis.protected_stations }} 个已开始站点占用本组名额并参与新增站的距离校验，原派工不变。</span>
      </p>
      <p v-if="remaining" class="shortfall">
        未填名额不会用远站补齐。采用方案后，这些名额不派新任务；所选日期未开始的旧安排仍按下方确认范围替换。
      </p>
      <div v-if="analysis.team_routes?.length" class="routes">
        <article v-for="(team, index) in analysis.team_routes" :key="index">
          <header>
            <strong>{{ team.name }}</strong>
            <span>新增 {{ team.selected ?? team.route.filter(s => !s.protected).length }}/{{ team.slots }} 站</span>
          </header>
          <p v-if="team.remaining" class="reason">{{ reason(team) }}</p>
          <ol v-if="team.route.length" class="itinerary">
            <li v-for="(station, stop) in team.route" :key="station.station_id">
              <small v-if="stop && team.legs[stop - 1]" class="leg">
                ↓ {{ minutes(team.legs[stop - 1].seconds) }} 分钟 · {{ kilometers(team.legs[stop - 1].meters) }} 公里
                <small v-if="station.protected && team.route[stop - 1].protected"> · 保留行程</small>
              </small>
              <div><span class="stop">{{ stop + 1 }}</span> {{ station.station_name }}
                <small v-if="station.protected" class="tag protected">已开始 · 保留</small>
                <small v-else class="tag">{{ station.metering ? '计量优先' : '普通现场' }}</small>
              </div>
            </li>
          </ol>
          <p v-if="team.legs.length" class="total">
            组内行程合计 <b>{{ minutes(team.seconds) }} 分钟 · {{ kilometers(team.meters) }} 公里</b>
          </p>
          <p v-else-if="team.route.length" class="context">单站任务，无站间行程。</p>
        </article>
      </div>
      <p class="source">
        <strong>高德驾车估算 · 路网数据库</strong>
        <span v-if="driving.dataset_id">批次 #{{ driving.dataset_id }} · {{ datasetTime }}</span>
        <span v-else>无已发布批次</span>
        <small>每周一09:30自动更新；站对只采一个方向，往返共用估算。此处只读数据库，不实时查询高德。行程仅供参考，不含办公室往返和现场检查时间。</small>
      </p>
    </div>
  </details>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  driving: { type: Object, required: true },
  method: { type: String, default: '' },
  stale: Boolean,
})
const analysis = computed(() => props.driving.analysis)
const selected = computed(() => analysis.value.selected_stations || 0)
const remaining = computed(() => Math.max(0, (analysis.value.field_slots || 0) - selected.value))
const minutes = seconds => Math.ceil(seconds / 60)
const kilometers = meters => (meters / 1000).toFixed(1)
const datasetTime = computed(() => props.driving.calculated_at
  ? new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short' })
    .format(new Date(props.driving.calculated_at)) : '采集时间未知')
function reason(team) {
  if (team.reason === 'missing_anchor') return '已开始站点缺少有效坐标，本组不追加站点。'
  if (team.reason === 'road_limit') return `剩余候选中有 ${team.blocked_candidates} 站无法与本组满足路网约束。`
  return '没有剩余可派站点填满本组名额。'
}
</script>

<style scoped>
.road-panel { margin:14px 0 20px; background:#f2f7fa; border:1px solid #afcbd8; border-radius:12px; color:#264859; }
.road-panel summary { display:flex; align-items:center; gap:10px; padding:14px; cursor:pointer; list-style:none; }
.road-panel summary::-webkit-details-marker { display:none; }
.road-panel summary::after { content:'▸'; color:#367184; }
.road-panel[open] summary::after { content:'▾'; }
.step,.stop { display:inline-grid; place-items:center; flex:none; width:28px; height:28px; background:#216b79; color:#fff; border-radius:7px; font-size:11px; font-weight:700; }
.heading { display:grid; gap:4px; flex:1; font-size:14px; }
.heading small,.metrics span,.context,.source small { font-size:12px; color:#4e6877; line-height:1.6; }
.state,.tag { padding:4px 8px; border-radius:6px; color:#176657; background:#e1f2ec; font-size:12px; }
.state.limited,.tag.protected { background:#fff1d7; color:#795317; }
.road-content { padding:0 14px 14px; }
.metrics,.routes { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%, 220px),1fr)); gap:10px; }
.metrics > div,.routes article { background:#fff; border:1px solid #ccdee7; border-radius:9px; padding:12px; min-width:0; }
.metrics > div { display:grid; gap:5px; }
.metrics strong { font-size:24px; color:#145766; font-variant-numeric:tabular-nums; }
.metrics small { font-size:12px; }
.rule,.shortfall,.reason,.total { font-size:13px; line-height:1.65; }
.shortfall { padding:10px 12px; border-left:3px solid #c98d32; background:#fff4de; color:#714b15; border-radius:5px; }
.routes header { display:flex; justify-content:space-between; align-items:baseline; flex-wrap:wrap; gap:6px; border-bottom:1px solid #e0eaf0; padding-bottom:8px; }
.routes header span,.leg { color:#3b6372; font-size:12px; }
.itinerary { list-style:none; margin:10px 0; padding:0; font-size:13px; }
.itinerary li div { display:flex; align-items:center; flex-wrap:wrap; gap:6px; }
.stop { width:21px; height:21px; border-radius:50%; background:#e4f1f4; color:#215e70; }
.leg { display:block; padding:5px 0 5px 9px; }
.reason { color:#795317; }
.total { padding-top:8px; border-top:1px solid #e0eaf0; }
.source { display:flex; align-items:baseline; flex-wrap:wrap; gap:5px 10px; padding-top:10px; margin-bottom:0; font-size:12px; }
.source small { flex-basis:100%; }
</style>
