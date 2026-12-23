<template>
  <div ref="cockpit" class="operations-cockpit" :class="{ 'screen-mode': expanded, 'station-view': stationView }">
    <header class="cockpit-header">
      <div class="brand-mark">
        <span class="brand-glyph" aria-hidden="true">◈</span>
        <div>业务督导中心<small>OPERATIONS COMMAND</small></div>
      </div>
      <div class="cockpit-title">
        <p>巡检采集 · 审核准备 · 问题分布</p>
        <h1>运营数据驾驶舱</h1>
        <div class="title-beam" aria-hidden="true"></div>
      </div>
      <div class="header-actions">
        <span class="data-status"><i></i> {{ refreshStatus }}</span
        ><button class="screen-button" :aria-pressed="expanded" @click="toggleScreen">
          {{ expanded ? '退出大屏' : '全屏驾驶舱' }}
          <span aria-hidden="true">{{ expanded ? '↙' : '↗' }}</span>
        </button>
      </div>
    </header>

    <div v-if="stationView" class="command-bar station-bar">
      <span class="station-tag">本站</span>
      <strong>{{ data?.station_name || '运营概况' }}</strong>
      <span v-if="data">历史累计 · 截至 {{ data.date_to }}</span>
      <span v-if="data" class="snapshot-time">数据更新 {{ formatTime(data.generated_at) }}</span>
    </div>
    <form v-else class="command-bar" @submit.prevent="load()">
      <span class="command-label">数据窗口 <small>TIME WINDOW</small></span>
      <label
        ><span class="sr-only">开始日期</span
        ><input v-model="draft.date_from" type="date" required /></label
      ><span class="range-dash">—</span>
      <label
        ><span class="sr-only">结束日期</span><input v-model="draft.date_to" type="date" required
      /></label>
      <OperationsScopePicker v-model="draftScope" class="region-select" :options="scopeOptions" />
      <button type="button" class="console-button" @click="reset">本月</button
      ><button class="console-button primary" :disabled="loading">
        {{ loading ? '汇总中…' : '开始分析' }}
      </button>
      <span class="snapshot-time">{{
        data ? '数据更新 ' + formatTime(data.generated_at) + ' · ' + refreshStatus : refreshStatus
      }}</span>
    </form>
    <p v-if="dirty" class="cockpit-notice">
      筛选尚未应用。点击“开始分析”后更新，当前图表仍使用上次分析范围。
    </p>
    <p v-if="error" class="cockpit-notice error" role="alert">
      {{ error }} <button class="console-button" @click="load()">重试</button>
    </p>
    <p v-if="refreshError" class="cockpit-notice" role="status">{{ refreshError }}</p>
    <div v-if="loading" class="cockpit-loading" role="status">
      <div class="loading-orbit" aria-hidden="true"></div>
      <strong>正在汇总运营数据</strong><span>服务端聚合 · 不加载问题全库</span>
    </div>

    <main v-else-if="data" class="cockpit-main">
      <div v-if="stationView" class="scope-line">
        <span>本站现场及视频检查 <b>/</b> 全部历史版本</span>
        <span>待确认和待审核仅显示数量，明细及分布仅含已审核登记</span>
      </div>
      <div v-else class="scope-line">
        <span
          >{{ applied.date_from }} — {{ applied.date_to }} <b>/</b>
          {{ appliedScopeLabel }}</span
        ><span>含可见待审核登记 · 点击条目查看关联问题</span>
      </div>
      <section class="kpi-strip" aria-label="核心运营指标">
        <article
          v-for="(metric, index) in metrics"
          :key="metric.label"
          class="kpi"
          :class="metric.tone"
        >
          <span class="kpi-index">0{{ index + 1 }}</span>
          <div class="kpi-label">{{ metric.label }}</div>
          <div class="kpi-value">
            {{ metric.value }}<small>{{ metric.unit }}</small>
          </div>
          <p>{{ metric.hint }}</p>
          <div class="kpi-rule" aria-hidden="true"></div>
        </article>
      </section>

      <section class="command-grid">
        <div class="wing left-wing">
          <article class="instrument trend-instrument">
            <div class="instrument-title">
              <h2>{{ stationView ? '每月问题登记' : '每日问题登记' }}</h2>
              <span>{{ stationView ? 'MONTHLY SIGNAL' : 'DAILY SIGNAL' }}</span>
            </div>
            <div class="panel-caption">
              <span>{{ stationView ? '按登记月份统计已审核问题' : '全部登记 / 不等待月底审核' }}</span
              ><strong>{{ data.summary.total }}<small> 项</small></strong>
            </div>
            <svg
              v-if="trend.length"
              ref="trendChart"
              class="trend-chart"
              :viewBox="`0 0 ${chartSize.width} ${chartSize.height}`"
              role="img"
              aria-label="所选期间全部问题登记趋势"
            >
              <defs>
                <linearGradient id="cockpit-trend-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" stop-color="#32d8f2" stop-opacity=".35" />
                  <stop offset="1" stop-color="#32d8f2" stop-opacity="0" />
                </linearGradient>
              </defs>
              <g v-for="tick in [0, 1, 2, 3]" :key="tick">
                <line
                  :x1="plot.left"
                  :x2="plot.right"
                  :y1="trendY((trendMax * tick) / 3)"
                  :y2="trendY((trendMax * tick) / 3)"
                  stroke="#24495e"
                  stroke-dasharray="3 5"
                />
                <text
                  :x="plot.left - 8 * chartSize.unit"
                  :y="trendY((trendMax * tick) / 3) + 4 * chartSize.unit"
                  text-anchor="end"
                >
                  {{ Math.round((trendMax * tick) / 3) }}
                </text>
              </g>
              <path :d="trendArea" fill="url(#cockpit-trend-fill)" />
              <path
                :d="trendPath"
                fill="none"
                stroke="#48dff2"
                :stroke-width="2 * chartSize.unit"
              />
              <circle
                v-for="(point, index) in trend"
                :key="point.day"
                :cx="trendX(index)"
                :cy="trendY(point.registered)"
                :r="2.2 * chartSize.unit"
                fill="#a6f6ff"
              >
                <title>
                  {{ point.day }}：登记{{ point.registered }}项{{ stationView ? '' : ' / 当前待审核' + (point.pending_audit || 0) + '项' }}
                </title>
              </circle>
              <text :x="plot.left" :y="chartSize.height - 7 * chartSize.unit">
                {{ stationView ? trend[0].day : applied.date_from }}
              </text>
              <text :x="plot.right" :y="chartSize.height - 7 * chartSize.unit" text-anchor="end">
                {{ stationView ? data.date_to.slice(0, 7) : applied.date_to }}
              </text>
            </svg>
            <p v-else class="empty-state">所选期间暂无问题登记</p>
            <div class="trend-insights">
              <div>
                <span>{{ stationView ? '单月登记峰值' : '单日登记峰值' }}</span>
                <strong>{{ signals.peak?.registered ?? '—' }}<small>项</small></strong>
                <em>{{ signals.peak?.day || '暂无登记' }}</em>
              </div>
              <div>
                <span>活跃日均登记</span>
                <strong>{{ signals.activeDayAverage }}<small>项 / 天</small></strong>
                <em>仅按有登记的日期计算</em>
              </div>
            </div>
          </article>
          <article class="instrument aging-instrument">
            <div class="instrument-title">
              <h2>{{ stationView ? '现场触达与采集方式' : '审核准备与采集方式' }}</h2>
              <span>INTAKE MONITOR</span>
            </div>
            <div v-if="stationView" class="visit-calendar">
              <span v-for="month in data.records.onsite_months" :key="month">{{ month }}</span>
              <p v-if="!data.records.onsite_visits" class="empty-state">暂无现场巡检记录</p>
            </div>
            <template v-else>
            <button class="age-alert" @click="showDetails('待审核', { phase: '待审核' })">
              <span>待审核工作量</span
              ><strong>{{ data.summary.pending_audit }}<small>项</small></strong
              ><i aria-hidden="true"></i>
            </button>
            <div v-if="data.ages.length" class="age-bars">
              <div v-for="row in data.ages" :key="row.label">
                <span>{{ row.label }}</span>
                <div class="segmented-track">
                  <i
                    :class="{ amber: row.rank === 3 }"
                    :style="{ width: barWidth(row.count, data.ages) }"
                  ></i>
                </div>
                <b>{{ row.count }}</b>
              </div>
            </div>
            <p v-else class="empty-state">当前可见范围暂无待审核登记</p>
            </template>
            <div v-if="signals.modeTotal" class="capture-breakdown">
              <div class="mode-donut">
                <svg viewBox="0 0 140 140" role="img" aria-label="在库问题采集方式占比">
                  <circle cx="70" cy="70" r="54" fill="none" stroke="#163c50" stroke-width="10" />
                  <circle
                    v-for="row in signals.modes"
                    :key="row.mode"
                    cx="70"
                    cy="70"
                    r="54"
                    fill="none"
                    :stroke="row.color"
                    stroke-width="10"
                    pathLength="100"
                    :stroke-dasharray="`${row.share} ${100 - row.share}`"
                    :stroke-dashoffset="-row.offset"
                    transform="rotate(-90 70 70)"
                  >
                    <title>{{ row.mode }}：{{ row.share.toFixed(1) }}%</title>
                  </circle>
                </svg>
                <div>
                  <strong>{{ signals.modeTotal }}</strong
                  ><span>在库采集 / 项</span>
                </div>
              </div>
              <div class="capture-modes">
                <div
                  v-for="row in signals.modes"
                  :key="row.mode"
                  :style="{ '--mode-color': row.color }"
                >
                  <span
                    ><i></i>{{ row.mode }}巡检 <b>{{ row.share.toFixed(1) }}%</b></span
                  >
                  <strong>{{ row.count }}<small>项</small></strong>
                  <small v-if="!stationView">涉及{{ row.stations }}座站</small>
                </div>
              </div>
            </div>
            <p v-if="stationView" class="instrument-note">每个触达月份计 1 站次，只有视频巡检的月份不计入。</p>
            <p v-else class="instrument-note">账龄仅指待审核登记的自然日等待时间，非超时或考核结论。</p>
          </article>
        </div>

        <article class="instrument command-core">
          <div class="instrument-title">
            <h2>问题采集与审核中枢</h2>
            <span>REGISTRATION CONTROL</span>
          </div>
          <div class="core-hero">
            <div class="core-visual">
              <div class="core-readout left-readout">
                <span>已审核通过</span><strong>{{ data.summary.audit_approved }}</strong
                ><small>项登记问题</small>
              </div>
              <div class="orbital-gauge">
                <svg viewBox="0 0 300 300" role="img" :aria-label="'问题审核进度 ' + auditLabel">
                  <circle
                    class="orbit-slow"
                    cx="150"
                    cy="150"
                    r="141"
                    fill="none"
                    stroke="#28758c"
                    stroke-width="1"
                    stroke-dasharray="55 18 5 18"
                  />
                  <circle
                    cx="150"
                    cy="150"
                    r="129"
                    fill="none"
                    stroke="#224857"
                    stroke-width="5"
                    stroke-dasharray="1 8"
                  />
                  <circle
                    cx="150"
                    cy="150"
                    r="111"
                    fill="none"
                    stroke="#153e50"
                    stroke-width="10"
                  />
                  <circle
                    cx="150"
                    cy="150"
                    r="111"
                    fill="none"
                    stroke="#4bdedc"
                    stroke-width="10"
                    pathLength="100"
                    :stroke-dasharray="auditPercent + ' 100'"
                    transform="rotate(-90 150 150)"
                    stroke-linecap="butt"
                  />
                  <circle
                    cx="150"
                    cy="150"
                    r="91"
                    fill="#092437"
                    fill-opacity=".85"
                    stroke="#28647a"
                  />
                  <path
                    d="M 143 48 h 14 M 143 252 h 14 M 48 143 v 14 M 252 143 v 14"
                    stroke="#93eff4"
                    stroke-width="2"
                  />
                </svg>
                <div class="gauge-label">
                  <span>当前在库问题</span><strong>{{ data.summary.live }}<small>项</small></strong
                  ><em>LIVE OBSERVATIONS</em>
                </div>
              </div>
              <div class="core-readout right-readout">
                <span>待审核</span><strong>{{ data.summary.pending_audit }}</strong
                ><small>项待集中判定</small>
              </div>
            </div>
            <div class="intake-callout">
              <span class="intake-eyebrow">当前采集概况</span>
              <div v-if="stationView" class="intake-facts">
                <div><strong>{{ data.summary.open }}<small>项</small></strong><span>处理中</span></div>
                <div><strong>{{ data.summary.closed }}<small>项</small></strong><span>已闭环</span></div>
              </div>
              <div v-else class="intake-facts">
                <div>
                  <strong>{{ data.summary.discovery_stations }}<small>座</small></strong
                  ><span>有问题站点</span>
                </div>
                <div>
                  <strong>{{ data.units.length }}<small>个</small></strong
                  ><span>登记涉及片区 / 单位</span>
                </div>
              </div>
              <div class="audit-caption">
                <span>登记审核进度</span><b>{{ auditLabel }}</b>
              </div>
              <div class="signal-track"><i :style="{ width: auditPercent + '%' }"></i></div>
              <span>待审核登记为巡检发现线索，尚未审核确认。</span>
              <button class="console-button" @click="showDetails(stationView ? '本站已审核登记' : '全部登记问题', {})">
                {{ stationView ? '查看已审核登记' : '查看全部登记' }} ›
              </button>
            </div>
          </div>
          <details class="downstream" :open="stationView">
            <summary>
              审核后流转概况
              <span>有效 {{ data.summary.valid }} 项 · 已闭环 {{ data.summary.closed }} 项</span>
            </summary>
            <div class="flow-controls">
              <button
                v-for="(phase, index) in stationView ? stationPhases : openPhases"
                :key="phase"
                @click="showDetails(phase, { phase })"
              >
                <small>0{{ index + 1 }}</small
                ><span>{{ phase }}</span
                ><strong>{{ phaseCount(phase) }}</strong>
                <span v-if="stationView" class="signal-track">
                  <i :style="{ width: percent(phaseCount(phase), data.summary.valid) + '%' }"></i>
                </span>
              </button>
            </div>
            <div class="core-meta">
              <button v-if="!stationView" @click="showDetails('站级无法整改', { phase: '站级无法整改' })">
                站级无法整改 <b>{{ data.summary.unable }}</b></button
              ><button @click="showDetails('已销毁', { phase: '已销毁' })">
                已销毁 <b>{{ data.summary.destroyed }}</b></button
              ><span>已审核问题的当前状态，不影响上方登记统计</span>
            </div>
          </details>
          <template v-if="!stationView">
          <div class="region-head">
            <h3>
              片区运行矩阵 <small>{{ data.units.length }} 个</small>
            </h3>
            <span>登记分布 · 非绩效排名</span>
          </div>
          <div v-if="data.units.length" class="region-matrix">
            <button v-for="row in data.units" :key="row.region" @click="openRegion(row.region)">
              <span :title="row.region"
                >{{ row.region
                }}<small>{{ percent(row.registered, data.summary.total) }}%</small></span
              >
              <div>
                <strong>{{ row.registered }}<small> 项</small></strong
                ><em>待审{{ row.pending_audit }}</em>
              </div>
              <div class="matrix-track">
                <i :style="{ width: percent(row.registered, data.summary.total) + '%' }"></i>
              </div>
              <small class="matrix-status"
                >审核进度 <b>{{ percent(row.reviewed, row.registered) }}%</b></small
              >
            </button>
          </div>
          <p v-else class="empty-state">暂无片区问题数据</p>
          </template>
        </article>

        <div class="wing right-wing">
          <article class="instrument mix-instrument">
            <div class="instrument-title">
              <h2>在库问题检查表构成</h2>
              <span>BUSINESS MIX</span>
            </div>
            <div v-if="data.tables.length" class="table-signals panel-scroll">
              <button
                v-for="row in data.tables"
                :key="row.inspection_table_id"
                @click="
                  showDetails(row.table_name + '（' + row.mode + '）', {
                    table_id: row.inspection_table_id,
                    live: '1',
                  })
                "
              >
                <div>
                  <span
                    >{{ row.table_name }}<small> / {{ row.mode }}</small></span
                  ><b>{{ row.count }}</b>
                </div>
                <div class="signal-track">
                  <i :style="{ width: barWidth(row.count, data.tables) }"></i>
                </div>
                <small
                  ><template v-if="!stationView">{{ row.stations }}座站 · 待审{{ row.pending_audit }}项 · </template>占比{{
                    percent(row.count, data.summary.live)
                  }}%</small
                >
              </button>
            </div>
            <p v-else class="empty-state">{{ stationView ? '暂无已审核在库问题' : '暂无在库问题，待审核登记也将计入此处' }}</p>
          </article>
          <article class="instrument standards-instrument">
            <div class="instrument-title">
              <h2>巡检发现高频规范</h2>
              <span>TOP 15</span>
            </div>
            <div v-if="data.standards.length" class="standards-list panel-scroll">
              <button
                v-for="(row, index) in data.standards"
                :key="row.standard_key"
                @click="
                  showDetails('规范 ' + row.standard_key, {
                    standard_key: row.standard_key,
                    live: '1',
                  })
                "
              >
                <span class="rank" :class="{ lead: index < 3 }">{{
                  String(index + 1).padStart(2, '0')
                }}</span
                ><span class="standard-copy"
                  ><strong>{{ row.standard_key }}</strong
                  ><span :title="row.detail">{{ row.detail || '暂无规范描述' }}</span
                  ><small v-if="!stationView">涉及{{ row.stations }}座站</small></span
                ><b>{{ row.count }}<small>次 ›</small></b>
              </button>
            </div>
            <p v-else class="empty-state">暂无规范引用</p>
          </article>
        </div>
      </section>

      <section v-if="!stationView" class="action-deck">
        <article class="instrument regional-detail">
          <div class="instrument-title">
            <h2>片区采集与审核明细</h2>
            <span>REGISTRATION MATRIX · 非绩效排名</span>
          </div>
          <RegionTable :rows="data.units" @open="openRegion" />
        </article>
        <article class="instrument station-instrument">
          <div class="instrument-title">
            <h2>巡检问题集中站点</h2>
            <span>在库问题 TOP 12 · 非风险评级</span>
          </div>
          <div v-if="data.stations.length" class="station-list panel-scroll">
            <button
              v-for="(row, index) in data.stations"
              :key="row.station_id"
              @click="
                showDetails(row.station_name + ' · 在库问题', {
                  station_id: row.station_id,
                  live: '1',
                })
              "
            >
              <span class="rank">{{ String(index + 1).padStart(2, '0') }}</span
              ><span
                ><strong>{{ row.station_name }}</strong
                ><small
                  >{{ row.region }} · 待审{{ row.pending_audit }}项 ·
                  {{ row.standards }}类规范</small
                ></span
              ><b>{{ row.count }}<small>项 ›</small></b>
            </button>
          </div>
          <p v-else class="empty-state">暂无在库问题站点</p>
        </article>
      </section>
      <details class="methodology">
        <summary>统计口径与数据说明 <span>DATA DEFINITIONS</span></summary>
        <template v-if="stationView">
          <p>仅统计绑定站点截至今日的历史数据。按巡检日期汇总现场记录，同一自然月多次检查、多张表只计 1 站次，包括零问题巡检。</p>
          <p>待确认指检查人尚未确认完成的问题，待审核指已确认但尚未审核的问题。两者只计入登记总数和审核进度，不提供明细。趋势、分布与流转展示已审核登记，在库问题不含已否决或销毁的问题。</p>
        </template>
        <template v-else>
        <p>
          登记量和趋势包括所选期间所有可见登记，不必等待审核；在库问题包括待审核及已通过但未销毁的问题，排除已否决/已销毁。
          检查表、规范、站点排行按在库问题统计，是采集线索而非审核结论或风险评级。审核进度 =
          已判定通过或否决的登记 ÷ 全部登记。
          有效问题仅含审核通过且未销毁的问题，验收、整改、复核与申诉展示在“审核后流转概况”。
        </p>
        <p>
          巡检触达按巡检日期对站点去重，含零问题站点；底层巡检记录按站点与检查表计数。问题、亮点、巡检分别沿用原业务数据范围。
          片区账号仅在驾驶舱可查看所属范围内的待审核问题及相关巡检触达，不改变问题列表和巡检记录的流转可见性。不能将可见数据当成公司全量，亮点登记不等于确认亮点。
          问题按登记日期筛选，展示查询时的最新状态，不是历史时点快照；待审核账龄不等同于流程超时，不作为考核结论。
        </p>
        <p>
          单次分析最多366天；可见且联网时每60秒静默刷新已应用范围，切回页面或网络恢复时补刷新。失败后退避重试，最长间隔5分钟；不是秒级推送。未提交的筛选不会自动应用，已打开的明细保留打开时快照，重新打开读取最新数据。图形装饰不代表额外业务指标。未使用证照、站点评分数据，不调用AI。
        </p>
        </template>
      </details>
    </main>
    <dialog
      ref="detailDialog"
      class="cockpit-dialog"
      aria-labelledby="operations-detail-title"
      @click="closeOnBackdrop"
      @close="closeDetails"
    >
      <div class="operations-dialog-head">
        <div>
          <span class="eyebrow">关联问题 / EVIDENCE</span>
          <h3 id="operations-detail-title">{{ detailTitle }}</h3>
          <p>{{ stationView ? '历史累计至 ' + (data?.date_to || '今日') : applied.date_from + ' 至 ' + applied.date_to }} · 共{{ detail.total }}项</p>
          <p>明细按打开或翻页时读取，关闭后重新打开可获取最新数据。</p>
        </div>
        <button class="console-button" aria-label="关闭问题明细" @click="detailDialog.close()">
          关闭
        </button>
      </div>
      <div class="dialog-body" :aria-busy="detailLoading">
        <p v-if="detailLoading" class="empty-state" role="status">正在加载当前页…</p>
        <p v-else-if="detailError" class="error" role="alert">
          {{ detailError }}
          <button class="console-button" @click="loadDetails(detail.page)">重试</button>
        </p>
        <div v-else-if="detail.rows.length" class="detail-items">
          <article v-for="row in detail.rows" :key="row.id">
            <header>
              <strong>#{{ row.id }} · {{ row.station_name }}</strong
              ><span>{{ row.phase }}</span>
            </header>
            <small
              >{{ row.region }} · {{ row.table_name }}（{{ row.mode }}） ·
              {{ row.created_at }}</small
            >
            <p>{{ row.description }}</p>
          </article>
        </div>
        <p v-else class="empty-state">没有符合条件的问题</p>
      </div>
      <footer class="dialog-footer">
        <span
          >每页20项 · 第{{ detail.page }} / {{ Math.max(1, Math.ceil(detail.total / 20)) }}页</span
        >
        <div>
          <button
            class="console-button"
            :disabled="detailLoading || detail.page <= 1"
            @click="loadDetails(detail.page - 1)"
          >
            上一页</button
          ><button
            class="console-button primary"
            :disabled="detailLoading || detail.page * 20 >= detail.total"
            @click="loadDetails(detail.page + 1)"
          >
            下一页
          </button>
        </div>
      </footer>
    </dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import RegionTable from './RegionTable.vue'
import OperationsScopePicker from './OperationsScopePicker.vue'
import { operationsScopeLabel } from '../../utils/operationsScope'
import { createAdaptivePolling } from '../../utils/adaptivePolling'
import { auditProgress, intakeMetrics, intakeSignals, monthlyTrend, registrationTotal } from '../../utils/operationsIntake'
import { setPresentationMode } from '../../utils/presentationSession'

const cockpit = ref(null),
  expanded = ref(false)
let nativeScreen = false
watch(expanded, (active) => setPresentationMode('cockpit', active), { flush: 'sync' })
async function toggleScreen() {
  if (expanded.value) {
    if (document.fullscreenElement === cockpit.value) await document.exitFullscreen()
    expanded.value = false
    nativeScreen = false
    return
  }
  expanded.value = true
  if (cockpit.value?.requestFullscreen) {
    try {
      await cockpit.value.requestFullscreen()
      nativeScreen = true
    } catch {
      nativeScreen = false
    }
  }
}
function syncScreen() {
  if (nativeScreen && document.fullscreenElement !== cockpit.value) {
    expanded.value = false
    nativeScreen = false
  }
}
function escapeScreen(event) {
  if (event.key === 'Escape' && !document.fullscreenElement && !detailDialog.value?.open)
    expanded.value = false
}
const localDate = (date) =>
  String(date.getFullYear()) +
  '-' +
  String(date.getMonth() + 1).padStart(2, '0') +
  '-' +
  String(date.getDate()).padStart(2, '0')
const defaults = () => {
  const now = new Date()
  return {
    date_from: localDate(new Date(now.getFullYear(), now.getMonth(), 1)),
    date_to: localDate(now),
    region: '',
    station_id: '',
  }
}
const draft = ref(defaults()),
  applied = ref(defaults()),
  data = ref(null),
  scopeOptions = ref([])
const stationView = computed(() => data.value?.station_view ?? (localStorage.getItem('user_role') === 'station_manager'))
const draftScope = computed({
  get: () => ({ region: draft.value.region, station_id: draft.value.station_id }),
  set: (scope) => Object.assign(draft.value, scope),
})
const appliedScopeLabel = computed(() => operationsScopeLabel(applied.value, scopeOptions.value))
const loading = ref(false),
  error = ref('')
const refreshing = ref(false),
  refreshError = ref(''),
  online = ref(navigator.onLine),
  authPaused = ref(false)
const refreshStatus = computed(() =>
  authPaused.value
    ? '自动更新已暂停，请检查登录和权限'
    : !online.value
      ? '网络离线 · 自动更新暂停'
      : refreshing.value
        ? '正在同步最新数据…'
        : refreshError.value
          ? '更新延迟 · 等待重试'
          : '每60秒自动更新',
)
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(applied.value))
const openPhases = ['待验收', '待整改', '待复核', '申诉中']
const stationPhases = [...openPhases, '站级无法整改', '已闭环']
const percent = (value, total) => (total ? ((value / total) * 100).toFixed(1) : '0.0')
const phaseCount = (phase) => data.value?.phases.find((row) => row.phase === phase)?.count || 0
const barWidth = (value, rows) =>
  String((value / Math.max(1, ...rows.map((row) => Number(row.count)))) * 100) + '%'
const formatTime = (value) => new Date(value).toLocaleString('zh-CN', { hour12: false })
const auditPercent = computed(() => auditProgress(data.value?.summary))
const auditLabel = computed(() =>
  registrationTotal(data.value?.summary) ? auditPercent.value.toFixed(1) + '%' : '暂无登记',
)
const metrics = computed(() => intakeMetrics(data.value))
const signals = computed(() => intakeSignals(stationView.value && data.value ? { ...data.value, trend: trend.value } : data.value))
const trendChart = ref(null)
const chartSize = ref({ width: 420, height: 190, unit: 1 })
let chartObserver
watch(trendChart, (element) => {
  chartObserver?.disconnect()
  if (!element) return
  // Use the actual panel size so the plot never letterboxes on a wide screen.
  chartObserver = new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect
    if (!width || !height) return
    const unit = parseFloat(getComputedStyle(element).fontSize) / 10 || 1
    chartSize.value = { width, height, unit }
  })
  chartObserver.observe(element)
})
const plot = computed(() => ({
  left: 38 * chartSize.value.unit,
  right: chartSize.value.width - 12 * chartSize.value.unit,
  top: 16 * chartSize.value.unit,
  bottom: chartSize.value.height - 28 * chartSize.value.unit,
}))
const trend = computed(() => {
  if (!data.value?.trend?.length) return []
  if (stationView.value) return monthlyTrend(data.value.trend, data.value.date_to)
  const byDay = new Map(data.value.trend.map((row) => [row.day, row]))
  const rows = [],
    day = new Date(applied.value.date_from + 'T12:00:00'),
    end = new Date(applied.value.date_to + 'T12:00:00')
  while (day <= end) {
    const key = localDate(day)
    rows.push(byDay.get(key) || { day: key, valid: 0, registered: 0 })
    day.setDate(day.getDate() + 1)
  }
  return rows
})
const trendMax = computed(() => Math.max(3, ...trend.value.map((row) => row.registered)))
const trendX = (index) =>
  trend.value.length === 1
    ? (plot.value.left + plot.value.right) / 2
    : plot.value.left + (index / (trend.value.length - 1)) * (plot.value.right - plot.value.left)
const trendY = (value) =>
  plot.value.bottom - (value / trendMax.value) * (plot.value.bottom - plot.value.top)
const trendPath = computed(() =>
  trend.value
    .map((row, index) => (index ? 'L' : 'M') + ' ' + trendX(index) + ' ' + trendY(row.registered))
    .join(' '),
)
const trendArea = computed(
  () =>
    trendPath.value +
    ' L ' +
    trendX(trend.value.length - 1) +
    ' ' +
    plot.value.bottom +
    ' L ' +
    trendX(0) +
    ' ' +
    plot.value.bottom +
    ' Z',
)
let requestController, detailController
async function load({ background = false } = {}) {
  if (background && (loading.value || refreshing.value || authPaused.value)) return
  requestController?.abort()
  const controller = new AbortController()
  requestController = controller
  refreshing.value = background
  loading.value = !background
  if (!background) {
    error.value = ''
    detailDialog.value?.close()
  }
  const filters = stationView.value ? {} : { ...(background ? applied.value : draft.value) }
  try {
    const response = await axios.get('/api/operations/overview', {
      params: filters,
      signal: controller.signal,
      timeout: 30000,
    })
    if (controller.signal.aborted) return
    data.value = response.data
    applied.value = response.data.station_view ? {} : filters
    if (response.data.station_view) draft.value = {}
    scopeOptions.value = response.data.scope_options || []
    refreshError.value = ''
    error.value = ''
    authPaused.value = false
    if (!background) polling.start()
  } catch (err) {
    if (controller.signal.aborted || axios.isCancel(err)) return
    if ([401, 403].includes(err.response?.status)) {
      authPaused.value = true
      polling.pause()
      data.value = null
      scopeOptions.value = []
      detail.value = { rows: [], total: 0, page: 1 }
      detailDialog.value?.close()
      error.value = '登录状态或查看权限已失效，请重新登录或联系管理员。'
      refreshError.value = ''
    } else if (background) {
      refreshError.value =
        '自动更新暂时失败，保留上次成功数据，稍后自动重试。请以上方数据更新时间为准。'
      throw err
    } else {
      error.value = err.response?.data?.error || '驾驶舱数据加载失败，请重试。'
      data.value = null
    }
  } finally {
    if (requestController === controller) {
      loading.value = false
      refreshing.value = false
    }
  }
}
const polling = createAdaptivePolling({
  task: () => load({ background: true }),
  canRun: () => !document.hidden && navigator.onLine && !authPaused.value,
})
function syncAutoRefresh() {
  online.value = navigator.onLine
  if (document.hidden || !online.value || authPaused.value) polling.pause()
  else polling.start({ immediate: true })
}
function reset() {
  draft.value = defaults()
}
const detailDialog = ref(null),
  detailTitle = ref(''),
  detail = ref({ rows: [], total: 0, page: 1 }),
  detailLoading = ref(false),
  detailError = ref('')
let detailFilters = {}
function showDetails(title, filters) {
  detailTitle.value = title
  detailFilters = { ...filters }
  detail.value = { rows: [], total: 0, page: 1 }
  detailDialog.value.showModal()
  loadDetails(1)
}
function openRegion(region) {
  showDetails(region + ' · 全部登记问题', { region })
}
function closeOnBackdrop(event) {
  if (event.target === detailDialog.value) detailDialog.value.close()
}
function closeDetails() {
  detailController?.abort()
}
async function loadDetails(pageNumber) {
  detailController?.abort()
  const controller = new AbortController()
  detailController = controller
  detailLoading.value = true
  detailError.value = ''
  try {
    const response = await axios.get('/api/operations/overview/issues', {
      params: { ...applied.value, ...detailFilters, page: pageNumber },
      signal: controller.signal,
    })
    if (!controller.signal.aborted) detail.value = response.data
  } catch (err) {
    if (!axios.isCancel(err)) detailError.value = err.response?.data?.error || '明细加载失败。'
  } finally {
    if (detailController === controller) detailLoading.value = false
  }
}
onMounted(() => {
  load()
  polling.start()
  document.addEventListener('visibilitychange', syncAutoRefresh)
  window.addEventListener('online', syncAutoRefresh)
  window.addEventListener('offline', syncAutoRefresh)
  document.addEventListener('fullscreenchange', syncScreen)
  document.addEventListener('keydown', escapeScreen)
})
onBeforeUnmount(() => {
  chartObserver?.disconnect()
  setPresentationMode('cockpit', false)
  polling.dispose()
  document.removeEventListener('visibilitychange', syncAutoRefresh)
  window.removeEventListener('online', syncAutoRefresh)
  window.removeEventListener('offline', syncAutoRefresh)
  requestController?.abort()
  detailController?.abort()
  detailDialog.value?.close()
  document.removeEventListener('fullscreenchange', syncScreen)
  document.removeEventListener('keydown', escapeScreen)
  if (document.fullscreenElement === cockpit.value) document.exitFullscreen().catch(() => {})
})
</script>

<style scoped>
.station-bar { color: #accddc; font-size: calc(12 * var(--c-unit)); }
.station-bar strong { color: #effcff; font-size: calc(16 * var(--c-unit)); }
.station-tag, .visit-calendar span {
  color: #86ebdc;
  background: #0d383f;
  border: 1px solid #236167;
  border-radius: 5px;
  padding: 5px 9px;
}
.visit-calendar {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font: calc(12 * var(--c-unit)) Consolas, monospace;
  overflow: auto;
  max-height: calc(115 * var(--c-unit));
  margin-block: 10px;
}
.station-view .scope-line { flex-wrap: wrap; gap: 6px; }
.station-view .flow-controls { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.station-view .flow-controls button { padding-inline: 14px; }
.station-view .flow-controls .signal-track { display: block; margin: 4px 0; }
.station-view .flow-controls button:hover { border-color: #68dcd7; }
.capture-modes {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: calc(8 * var(--c-unit));
  min-width: 0;
}
.capture-modes > div {
  display: grid;
  gap: calc(4 * var(--c-unit));
  padding: calc(8 * var(--c-unit));
  border: 1px solid #24526b;
  background: linear-gradient(130deg, #14364b, #0a2639);
  min-width: 0;
}
.capture-modes > div > span {
  font-size: calc(11 * var(--c-unit));
  display: flex;
  align-items: center;
  gap: calc(5 * var(--c-unit));
}
.capture-modes b {
  margin-left: auto;
  color: var(--mode-color);
  font-size: calc(10 * var(--c-unit));
  font-weight: 400;
}
.capture-modes i {
  width: calc(5 * var(--c-unit));
  height: calc(5 * var(--c-unit));
  background: var(--mode-color);
}
.capture-modes strong {
  color: var(--mode-color);
  font-size: calc(23 * var(--c-unit));
  font-family: 'Consolas', monospace;
  font-weight: 400;
}
.capture-modes small {
  font-size: calc(10 * var(--c-unit));
  color: #8baabc;
  margin-left: 4px;
}
.capture-breakdown {
  display: grid;
  grid-template-columns: calc(84 * var(--c-unit)) minmax(0, 1fr);
  gap: calc(10 * var(--c-unit));
  align-items: center;
  margin-top: calc(8 * var(--c-unit));
}
.mode-donut {
  position: relative;
}
.mode-donut svg {
  display: block;
  width: 100%;
}
.mode-donut > div {
  position: absolute;
  inset: 0;
  display: grid;
  align-content: center;
  justify-items: center;
  gap: calc(5 * var(--c-unit));
}
.mode-donut strong {
  color: #cceef7;
  font:
    calc(23 * var(--c-unit)) 'Consolas',
    monospace;
}
.mode-donut span {
  font-size: calc(8 * var(--c-unit));
  color: #85b2c7;
}
.core-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(170px, 1fr);
  gap: calc(16 * var(--c-unit));
  align-items: center;
}
.intake-callout {
  display: grid;
  gap: calc(6 * var(--c-unit));
  border-left: 1px solid #285369;
  padding-left: calc(18 * var(--c-unit));
  margin-block: calc(6 * var(--c-unit));
}
.intake-callout strong {
  color: #8de8ec;
  font:
    calc(28 * var(--c-unit)) 'Consolas',
    monospace;
}
.intake-facts {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: calc(10 * var(--c-unit));
}
.intake-facts > div {
  display: grid;
  gap: calc(6 * var(--c-unit));
}
.intake-facts strong small {
  font:
    calc(10 * var(--c-unit)) 'Microsoft YaHei',
    sans-serif;
  color: #85b2c7;
  margin-left: calc(4 * var(--c-unit));
}
.intake-callout .intake-eyebrow {
  color: #5ed5e7;
  font-size: calc(10 * var(--c-unit));
  letter-spacing: 2px;
}
.audit-caption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: calc(5 * var(--c-unit));
  font-size: calc(11 * var(--c-unit));
}
.audit-caption b {
  color: #77dbc9;
  font-family: 'Consolas', monospace;
}
.intake-callout .signal-track {
  margin: 0;
}
.intake-callout span {
  color: #8baabc;
  font-size: calc(10 * var(--c-unit));
  line-height: 1.6;
}
.intake-callout button {
  justify-self: start;
}
.downstream {
  border-top: 1px solid #24526b;
  padding-top: calc(12 * var(--c-unit));
  margin-bottom: calc(12 * var(--c-unit));
}
.downstream summary {
  color: #a9c7d6;
  cursor: pointer;
  font-size: calc(11 * var(--c-unit));
}
.downstream summary span {
  display: block;
  margin: 8px 0 14px;
  color: #6e99ae;
  font-size: calc(10 * var(--c-unit));
}
.operations-cockpit {
  --c-unit: 1px;
  --c-bg: #061421;
  --c-panel: #0b2031;
  --c-line: #234759;
  --c-text: #d7ebf5;
  --c-muted: #8cabbf;
  --c-cyan: #50e3f2;
  --c-amber: #f4bb68;
  color: var(--c-text);
  font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif;
  position: relative;
  min-width: 0;
  padding: 22px;
  border: 1px solid #1e4156;
  border-radius: 10px;
  background:
    radial-gradient(ellipse at 50% 20%, #0d344745, transparent 60%),
    linear-gradient(#16354728 1px, transparent 1px),
    linear-gradient(90deg, #16354728 1px, transparent 1px), var(--c-bg);
  background-size:
    auto,
    40px 40px,
    40px 40px,
    auto;
  isolation: isolate;
}
.operations-cockpit.screen-mode {
  position: fixed;
  inset: 0;
  z-index: 8000;
  border-radius: 0;
  overflow: auto;
  padding: 22px 28px;
}
.operations-cockpit:fullscreen {
  width: 100%;
  height: 100%;
  box-sizing: border-box;
}
.cockpit-header {
  display: grid;
  grid-template-columns: 1fr 1.3fr 1fr;
  align-items: center;
  gap: 20px;
  margin-bottom: 19px;
  min-height: 76px;
}
.brand-mark {
  display: flex;
  align-items: center;
  gap: 11px;
  font-size: calc(15 * var(--c-unit));
  letter-spacing: 2px;
  color: #bbdae9;
}
.brand-mark small {
  display: block;
  font-size: calc(9 * var(--c-unit));
  letter-spacing: 1.8px;
  margin-top: 7px;
  color: #648da5;
}
.brand-glyph {
  font-size: calc(38 * var(--c-unit));
  color: var(--c-cyan);
  text-shadow: 0 0 20px #29a4bc;
}
.cockpit-title {
  text-align: center;
  position: relative;
  padding: 0 12px 14px;
}
.cockpit-title p {
  color: #81abbe;
  font-size: calc(11 * var(--c-unit));
  letter-spacing: 8px;
  margin: 0 0 calc(6 * var(--c-unit));
  line-height: 1.2;
}
.cockpit-title h1 {
  font-size: calc(34 * var(--c-unit));
  font-weight: 600;
  line-height: 1.15;
  letter-spacing: 6px;
  margin: 0;
  color: #e3faff;
  text-shadow: 0 0 24px #59cfe048;
}
.title-beam {
  position: absolute;
  bottom: 0;
  left: 8%;
  right: 8%;
  height: 2px;
  background: linear-gradient(90deg, transparent, #48cbdf, transparent);
}
.title-beam:before,
.title-beam:after {
  content: '';
  position: absolute;
  width: 28px;
  height: 5px;
  background: #4dd9ea;
  top: -1px;
  transform: skewX(-35deg);
}
.title-beam:before {
  left: 10%;
}
.title-beam:after {
  right: 10%;
}
.header-actions {
  display: grid;
  gap: 12px;
  justify-items: end;
}
.data-status {
  font-size: calc(10 * var(--c-unit));
  letter-spacing: 1px;
  color: var(--c-muted);
}
.data-status i {
  display: inline-block;
  width: 5px;
  height: 5px;
  background: #58e8c9;
  margin-right: 6px;
  box-shadow: 0 0 8px #58e8c9;
}
.screen-button,
.console-button {
  font: inherit;
  font-size: calc(12 * var(--c-unit));
  border: 1px solid #326074;
  background: #0f2e41;
  color: #caeaf5;
  border-radius: 3px;
  padding: calc(8 * var(--c-unit)) calc(12 * var(--c-unit));
  cursor: pointer;
  white-space: nowrap;
}
.screen-button {
  background: linear-gradient(110deg, #17455c, #092335);
  border-color: #347089;
}
.screen-button span {
  color: var(--c-cyan);
  margin-left: 12px;
}
.console-button.primary {
  background: #14617d;
  border-color: #4dc3dd;
  color: #effcff;
}
.console-button:disabled {
  opacity: 0.5;
  cursor: default;
}
button:focus-visible,
select:focus-visible,
input:focus-visible,
summary:focus-visible {
  outline: 2px solid #aaf5ff;
  outline-offset: 3px;
}
button:hover:not(:disabled) {
  filter: brightness(1.18);
}
.command-bar {
  position: relative;
  z-index: 15;
  border-block: 1px solid #234757;
  background: #0c2433c9;
  padding: 11px 14px;
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.command-label {
  font-size: calc(12 * var(--c-unit));
  letter-spacing: 2px;
  margin-right: 10px;
  display: grid;
  gap: 4px;
}
.command-label small {
  font-size: calc(8 * var(--c-unit));
  color: #6f98ad;
  letter-spacing: 1px;
}
.command-bar input,
.command-bar select {
  color-scheme: dark;
  background: #091c2a;
  color: #c9e6f3;
  border: 1px solid #315366;
  border-radius: 3px;
  height: calc(34 * var(--c-unit));
  padding: calc(5 * var(--c-unit)) calc(8 * var(--c-unit));
  font: inherit;
  font-size: calc(12 * var(--c-unit));
  max-width: 100%;
}
.command-bar select {
  min-width: calc(150 * var(--c-unit));
}
.command-bar label {
  min-width: 0;
}
.range-dash {
  font-size: 11px;
  color: #7491a2;
}
.snapshot-time {
  margin-left: auto;
  color: #7fa4b7;
  font-size: calc(10 * var(--c-unit));
}
.cockpit-notice {
  border-left: 2px solid var(--c-amber);
  padding: 10px 15px;
  background: #65441b33;
  font-size: 12px;
  color: #f4cb8a;
}
.error {
  color: #ffb3a3;
}
.cockpit-loading {
  min-height: 480px;
  display: flex;
  flex-direction: column;
  gap: 17px;
  align-items: center;
  justify-content: center;
  color: var(--c-cyan);
}
.cockpit-loading > span {
  font-size: 12px;
  color: var(--c-muted);
}
.loading-orbit {
  width: 60px;
  height: 60px;
  border: 1px solid #245970;
  border-top: 2px solid #65eaf5;
  border-radius: 50%;
  animation: orbit 1.8s linear infinite;
}
.cockpit-main {
  display: grid;
  gap: 14px;
}
.scope-line {
  font-size: calc(10 * var(--c-unit));
  color: #8cb0c4;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-top: 13px;
}
.scope-line b {
  margin: 0 10px;
  color: #427085;
}
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  border: 1px solid #285168;
  background: linear-gradient(180deg, #103046aa, #09233399);
}
.kpi {
  position: relative;
  padding: 17px 18px 13px;
  border-right: 1px solid #285168;
  min-width: 0;
}
.kpi:last-child {
  border-right: 0;
}
.kpi-index {
  position: absolute;
  right: 12px;
  top: 12px;
  color: #55798c;
  font:
    calc(10 * var(--c-unit)) 'Consolas',
    monospace;
}
.kpi-label {
  color: #a3c3d4;
  font-size: calc(12 * var(--c-unit));
  padding-right: 15px;
}
.kpi-value {
  font-family: 'Bahnschrift', 'DIN Alternate', 'Consolas', sans-serif;
  font-size: calc(38 * var(--c-unit));
  font-variant-numeric: tabular-nums;
  color: #68e7f1;
  margin-top: 8px;
  line-height: 1.15;
  letter-spacing: 1px;
  text-shadow: 0 0 20px #46d3dd33;
}
.kpi-value small {
  font-family: 'Microsoft YaHei', sans-serif;
  font-size: calc(11 * var(--c-unit));
  color: #8fb5c8;
  margin-left: 6px;
}
.kpi.amber .kpi-value {
  color: #f4c27d;
  text-shadow: 0 0 20px #deaa4c30;
}
.kpi.mint .kpi-value {
  color: #6aedc7;
}
.kpi.slate .kpi-value {
  color: #b7c9eb;
}
.kpi p {
  font-size: calc(10 * var(--c-unit));
  line-height: 1.6;
  color: #8ba9bb;
  margin: 9px 0;
}
.kpi-rule {
  height: 2px;
  width: 28px;
  background: #4aafc0;
  box-shadow:
    8px 0 0 #286075,
    16px 0 0 #133c51;
}
.command-grid {
  display: grid;
  grid-template-columns: minmax(235px, 1fr) minmax(390px, 1.5fr) minmax(240px, 1fr);
  gap: 14px;
  align-items: stretch;
}
.wing {
  display: grid;
  grid-template-rows: 1.1fr 1fr;
  gap: 14px;
  min-width: 0;
}
.instrument {
  position: relative;
  border: 1px solid #285168;
  background: linear-gradient(120deg, #0b2335eb, #081b2bea);
  min-width: 0;
  padding: 16px;
  box-shadow: inset 0 0 30px #0a233933;
}
.instrument:before,
.instrument:after {
  content: '';
  position: absolute;
  width: 14px;
  height: 14px;
  pointer-events: none;
}
.instrument:before {
  left: -1px;
  top: -1px;
  border-left: 2px solid #58c5d8;
  border-top: 2px solid #58c5d8;
}
.instrument:after {
  right: -1px;
  bottom: -1px;
  border-right: 2px solid #326c83;
  border-bottom: 2px solid #326c83;
}
.instrument-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(10 * var(--c-unit));
  border-bottom: 1px solid #26465a;
  padding-bottom: calc(9 * var(--c-unit));
  margin-bottom: calc(10 * var(--c-unit));
}
.instrument-title h2 {
  margin: 0;
  font-size: calc(14 * var(--c-unit));
  font-weight: 500;
  line-height: 1.3;
  letter-spacing: 1.5px;
  color: #d5edf7;
  position: relative;
  padding-left: calc(10 * var(--c-unit));
}
.instrument-title h2:before {
  content: '';
  position: absolute;
  left: 0;
  top: calc(3 * var(--c-unit));
  width: calc(3 * var(--c-unit));
  height: calc(12 * var(--c-unit));
  background: #4bcedd;
}
.instrument-title > span {
  font-size: calc(8 * var(--c-unit));
  letter-spacing: 1.1px;
  color: #749bad;
  text-align: right;
}
.panel-caption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: calc(10 * var(--c-unit));
  color: #85acbf;
}
.panel-caption strong {
  font-size: calc(18 * var(--c-unit));
  color: #62ddee;
  font-family: 'Consolas', monospace;
}
.panel-caption small {
  font-size: calc(10 * var(--c-unit));
  font-weight: 400;
}
.trend-chart {
  display: block;
  width: 100%;
  height: calc(165 * var(--c-unit));
  font-size: calc(10 * var(--c-unit));
}
.trend-chart text {
  font-size: calc(10 * var(--c-unit));
  fill: #88aabd;
}
.trend-insights {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: calc(10 * var(--c-unit));
  margin: calc(8 * var(--c-unit)) 0 calc(12 * var(--c-unit));
}
.trend-insights > div {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: baseline;
  gap: calc(3 * var(--c-unit));
  padding: calc(7 * var(--c-unit));
  border: 1px solid #25495d;
  background: linear-gradient(130deg, #12394c99, transparent);
}
.trend-insights span {
  font-size: calc(10 * var(--c-unit));
  color: #8db4c8;
}
.trend-insights strong {
  font:
    calc(18 * var(--c-unit)) 'Consolas',
    monospace;
  color: #b9edf5;
}
.trend-insights small {
  font-size: calc(9 * var(--c-unit));
  color: #83a7ba;
  margin-left: calc(4 * var(--c-unit));
}
.trend-insights em {
  grid-column: 1 / -1;
  font-size: calc(9 * var(--c-unit));
  font-style: normal;
  color: #83a7ba;
}
.age-alert {
  border: 0;
  font: inherit;
  cursor: pointer;
  width: 100%;
  text-align: left;
  display: flex;
  align-items: center;
  gap: 15px;
  padding: calc(8 * var(--c-unit)) calc(10 * var(--c-unit));
  background: linear-gradient(90deg, #8a622324, transparent);
  border-left: 2px solid #c69b57;
}
.age-alert > span {
  font-size: calc(11 * var(--c-unit));
  color: #e4be81;
}
.age-alert strong {
  font-family: 'Consolas', monospace;
  font-size: calc(25 * var(--c-unit));
  font-weight: 400;
  color: #f9cb83;
}
.age-alert small {
  font-size: calc(10 * var(--c-unit));
  margin-left: 5px;
}
.age-alert i {
  margin-left: auto;
  width: 6px;
  height: 6px;
  transform: rotate(45deg);
  background: #e5bb78;
  box-shadow: 0 0 12px #e5bb7850;
}
.age-bars {
  display: grid;
  gap: calc(10 * var(--c-unit));
  margin: calc(10 * var(--c-unit)) 0;
}
.age-bars > div {
  display: grid;
  grid-template-columns: calc(62 * var(--c-unit)) 1fr auto;
  align-items: center;
  gap: calc(9 * var(--c-unit));
  font-size: calc(11 * var(--c-unit));
}
.age-bars b {
  color: #c5e8f1;
  font-family: 'Consolas', monospace;
  text-align: right;
}
.segmented-track {
  height: calc(7 * var(--c-unit));
  background: #143446;
}
.segmented-track i {
  display: block;
  height: 100%;
  background: repeating-linear-gradient(90deg, #39b9cf 0, #39b9cf 5px, #0b263b 5px, #0b263b 7px);
}
.segmented-track i.amber {
  background: repeating-linear-gradient(90deg, #e8b776 0, #e8b776 5px, #0b263b 5px, #0b263b 7px);
}
.instrument-note {
  font-size: calc(9 * var(--c-unit));
  line-height: 1.8;
  color: #7ca0b5;
  margin: 12px 0 0;
}
.panel-scroll {
  overflow: auto;
  scrollbar-width: thin;
  scrollbar-color: #2d6278 transparent;
}
.command-core {
  container-type: inline-size;
  background:
    radial-gradient(ellipse at 50% 25%, #12415765, transparent 60%),
    linear-gradient(180deg, #0b2539e8, #081b2ae8);
  display: flex;
  flex-direction: column;
}
.core-visual {
  display: flex;
  align-items: center;
  justify-content: center;
  position: relative;
  min-height: calc(215 * var(--c-unit));
}
.core-visual:after {
  content: '';
  position: absolute;
  left: 15%;
  right: 15%;
  bottom: 4px;
  height: 22px;
  border: 1px solid #35728a55;
  border-radius: 50%;
  box-shadow: 0 5px 20px #16b6c719;
  pointer-events: none;
}
.orbital-gauge {
  width: calc(200 * var(--c-unit));
  position: relative;
  flex-shrink: 1;
  min-width: calc(130 * var(--c-unit));
}
.orbital-gauge svg {
  display: block;
  width: 100%;
  filter: drop-shadow(0 0 12px #44c3d323);
}
.orbit-slow {
  transform-origin: 150px 150px;
  animation: orbit 70s linear infinite;
}
.gauge-label {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  pointer-events: none;
}
.gauge-label > span {
  font-size: calc(11 * var(--c-unit));
  color: #aed1df;
}
.gauge-label strong {
  font-family: 'Bahnschrift', 'DIN Alternate', 'Consolas', sans-serif;
  font-weight: 400;
  font-size: calc(38 * var(--c-unit));
  color: #c8fbff;
  margin: 7px 0;
  letter-spacing: -1px;
}
.gauge-label strong small {
  font-size: calc(12 * var(--c-unit));
  letter-spacing: 0;
}
.gauge-label em {
  font-style: normal;
  font-size: calc(7 * var(--c-unit));
  letter-spacing: calc(1.5 * var(--c-unit));
  color: #5ea0b6;
}
.core-readout {
  display: grid;
  gap: calc(6 * var(--c-unit));
  font-size: calc(10 * var(--c-unit));
  color: #8ab7cb;
  min-width: calc(60 * var(--c-unit));
}
.core-readout strong {
  font-family: 'Consolas', monospace;
  font-size: calc(25 * var(--c-unit));
  font-weight: 400;
  color: #70e6d9;
}
.core-readout small {
  font-size: calc(8 * var(--c-unit));
  color: #739aaf;
}
.right-readout {
  text-align: right;
}
.right-readout strong {
  color: #f2c98a;
}
.flow-controls {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: calc(8 * var(--c-unit));
  margin-top: calc(8 * var(--c-unit));
}
.flow-controls button {
  position: relative;
  border: 1px solid #2c6074;
  background: linear-gradient(130deg, #15425470, #0a253455);
  color: #b9dce9;
  padding: calc(12 * var(--c-unit)) calc(5 * var(--c-unit)) calc(9 * var(--c-unit));
  display: grid;
  gap: 5px;
  cursor: pointer;
  text-align: center;
  min-width: 0;
}
.flow-controls small {
  font-size: calc(8 * var(--c-unit));
  color: #497e95;
  position: absolute;
  top: 3px;
  left: 4px;
}
.flow-controls span {
  font-size: calc(11 * var(--c-unit));
}
.flow-controls strong {
  font-size: calc(23 * var(--c-unit));
  font-weight: 400;
  font-family: 'Consolas', monospace;
  color: #7ee4f1;
}
.core-meta {
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  padding: 11px 0;
  font-size: calc(9 * var(--c-unit));
  border-bottom: 1px solid #214357;
  color: #86a8bd;
}
.core-meta button {
  border: 0;
  background: none;
  color: #95bacd;
  font: inherit;
  cursor: pointer;
  padding: 0;
}
.core-meta b {
  margin-left: 5px;
  color: #d0e9f3;
}
.core-meta > span {
  margin-left: auto;
  color: #7296ab;
}
.region-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: calc(8 * var(--c-unit)) 0 calc(10 * var(--c-unit));
}
.region-head h3 {
  font-size: calc(12 * var(--c-unit));
  font-weight: 400;
  letter-spacing: 2px;
  margin: 0;
}
.region-head > span {
  font-size: calc(9 * var(--c-unit));
  color: #82a9bc;
}
.region-head h3 small {
  margin-left: calc(8 * var(--c-unit));
  font-size: calc(9 * var(--c-unit));
  color: #77b7ca;
  letter-spacing: 0;
}
.region-matrix {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: calc(8 * var(--c-unit));
  max-height: calc(258 * var(--c-unit));
  align-content: start;
  overflow: auto;
  scrollbar-width: thin;
  scrollbar-color: #2d6278 transparent;
}
.region-matrix button {
  padding: calc(9 * var(--c-unit));
  border: 1px solid #234c60;
  background: #0b2a3d99;
  color: #a7ccdd;
  cursor: pointer;
  text-align: left;
  min-width: 0;
  line-height: 1.25;
}
.region-matrix button > span {
  display: flex;
  justify-content: space-between;
  gap: calc(6 * var(--c-unit));
  font-size: calc(11 * var(--c-unit));
  overflow: hidden;
  text-overflow: ellipsis;
  overflow-wrap: anywhere;
}
.region-matrix button > span small {
  flex-shrink: 0;
  font:
    calc(10 * var(--c-unit)) 'Consolas',
    monospace;
  color: #6eb7ce;
}
.region-matrix button > div:not(.matrix-track) {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-top: calc(4 * var(--c-unit));
  gap: 5px;
}
.region-matrix strong {
  color: #c4eff8;
  font-size: calc(22 * var(--c-unit));
  font-weight: 400;
  font-family: 'Consolas', monospace;
}
.region-matrix strong small {
  font-size: calc(9 * var(--c-unit));
  color: #7facc0;
}
.region-matrix em {
  font-size: calc(9 * var(--c-unit));
  font-style: normal;
  color: #e2bb7d;
}
.matrix-track {
  margin-top: calc(4 * var(--c-unit));
  height: calc(3 * var(--c-unit));
  background: #184055;
}
.matrix-track i {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, #296f96, #65d5e8);
}
.matrix-status {
  display: flex;
  justify-content: space-between;
  margin-top: calc(4 * var(--c-unit));
  font-size: calc(9 * var(--c-unit));
  color: #7a9fb6;
}
.matrix-status b {
  font-family: 'Consolas', monospace;
  font-weight: 400;
  color: #8dd6c5;
}
.table-signals {
  max-height: 235px;
  display: grid;
  gap: calc(12 * var(--c-unit));
  align-content: start;
  padding-right: 5px;
}
.table-signals button {
  background: none;
  border: 0;
  padding: 0;
  text-align: left;
  cursor: pointer;
  color: #abcddb;
}
.table-signals button > div:first-child {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: calc(11 * var(--c-unit));
}
.table-signals button span small {
  font-size: calc(9 * var(--c-unit));
  color: #7da0b5;
}
.table-signals b {
  font:
    calc(16 * var(--c-unit)) 'Consolas',
    monospace;
  color: #7dd7ee;
}
.signal-track {
  height: calc(5 * var(--c-unit));
  background: #183747;
  margin: 7px 0 5px;
}
.signal-track i {
  height: 100%;
  display: block;
  background: linear-gradient(90deg, #216b99, #5bd5e9);
}
.table-signals button > small {
  font-size: calc(9 * var(--c-unit));
  color: #7197ac;
}
.standards-list {
  max-height: 235px;
}
.standards-list button,
.station-list button {
  display: flex;
  width: 100%;
  align-items: center;
  gap: calc(10 * var(--c-unit));
  padding: calc(11 * var(--c-unit)) 1px;
  border: 0;
  border-bottom: 1px solid #214256;
  background: transparent;
  text-align: left;
  color: var(--c-text);
  cursor: pointer;
}
.rank {
  font-family: 'Consolas', monospace;
  font-size: calc(12 * var(--c-unit));
  color: #658a9f;
  min-width: calc(20 * var(--c-unit));
}
.rank.lead {
  color: #f0c18a;
}
.standard-copy {
  display: grid;
  gap: calc(4 * var(--c-unit));
  flex: 1;
  min-width: 0;
}
.standard-copy strong {
  font-size: calc(12 * var(--c-unit));
  color: #b9e9f4;
  font-weight: 500;
}
.standard-copy > span {
  font-size: calc(10 * var(--c-unit));
  color: #97b6c9;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.standard-copy small {
  font-size: calc(9 * var(--c-unit));
  color: #7499ae;
}
.standards-list b,
.station-list b {
  font:
    calc(18 * var(--c-unit)) 'Consolas',
    monospace;
  color: #70d2e7;
  white-space: nowrap;
}
.standards-list b small,
.station-list b small {
  font:
    calc(9 * var(--c-unit)) 'Microsoft YaHei',
    sans-serif;
  color: #7da6bd;
  margin-left: 4px;
}
.action-deck {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: 14px;
}
.regional-detail :deep(.region-table) {
  max-height: 240px;
  overflow: auto;
  scrollbar-width: thin;
  scrollbar-color: #2d6278 transparent;
}
.regional-detail :deep(table) {
  color: #b0d0e0;
  font-size: calc(11 * var(--c-unit));
}
.regional-detail :deep(th) {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #102e40;
  color: #8cb3c8;
  font-size: calc(10 * var(--c-unit));
  padding: calc(10 * var(--c-unit)) calc(12 * var(--c-unit));
}
.regional-detail :deep(td) {
  border-color: #1d3b4d;
  padding: calc(10 * var(--c-unit)) calc(12 * var(--c-unit));
}
.regional-detail :deep(td:first-child) {
  color: #bfdbe7;
  font-weight: 400;
}
.regional-detail :deep(.progress) {
  background: #183d4e;
  width: calc(60 * var(--c-unit));
  height: calc(4 * var(--c-unit));
  margin-right: calc(6 * var(--c-unit));
}
.regional-detail :deep(.progress i) {
  background: #54cbb3;
}
.regional-detail :deep(small) {
  color: #8ebdcf;
  font-size: calc(10 * var(--c-unit));
}
.regional-detail :deep(button) {
  background: #15415a;
  color: #84dcef;
  border-radius: 2px;
  font-size: calc(10 * var(--c-unit));
  padding: calc(5 * var(--c-unit)) calc(10 * var(--c-unit));
}
.regional-detail :deep(.pending) {
  color: #f1c28b;
}
.regional-detail :deep(.empty) {
  color: #80a6b9;
}
.station-list {
  max-height: 240px;
}
.station-list button > span:nth-child(2) {
  flex: 1;
  display: grid;
  gap: 5px;
  min-width: 0;
}
.station-list strong {
  font-size: calc(12 * var(--c-unit));
  font-weight: 400;
  overflow-wrap: anywhere;
}
.station-list small {
  font-size: calc(10 * var(--c-unit));
  color: #7da2b7;
}
.methodology {
  font-size: calc(11 * var(--c-unit));
  color: #85a9bd;
  line-height: 1.9;
  border-top: 1px solid #26495d;
  padding-top: 10px;
}
.methodology summary {
  cursor: pointer;
  color: #99bdcd;
  font-size: calc(10 * var(--c-unit));
}
.methodology summary span {
  font-size: calc(8 * var(--c-unit));
  margin-left: 10px;
  letter-spacing: 1px;
  color: #537f96;
}
.empty-state {
  text-align: center;
  padding: 25px 5px;
  font-size: 12px;
  line-height: 1.8;
  color: #8ab0c3;
  margin: 0;
}
.instrument > .empty-state {
  flex: 1;
  display: grid;
  align-content: center;
}
.cockpit-dialog {
  padding: 0;
  width: min(850px, 94vw);
  max-height: 88dvh;
  border: 1px solid #42809a;
  border-radius: 6px;
  background: #0b2031;
  color: #d2e9f4;
  box-shadow: 0 0 60px #2a8dac22;
}
.cockpit-dialog::backdrop {
  background: #010b17bb;
}
.operations-dialog-head {
  padding: 20px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 15px;
  border-bottom: 1px solid #285168;
}
.operations-dialog-head h3 {
  font-size: 18px;
  margin: 7px 0;
}
.eyebrow {
  font-size: 9px;
  letter-spacing: 2px;
  color: #63c7db;
}
.operations-dialog-head p {
  font-size: 11px;
  color: #91b3c8;
  margin: 0;
}
.dialog-body {
  padding: 0 20px;
  max-height: 58dvh;
  overflow: auto;
}
.detail-items article {
  padding: 17px 0;
  border-bottom: 1px solid #26495d;
}
.detail-items header {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: center;
  font-size: 13px;
}
.detail-items header > span {
  font-size: 10px;
  white-space: nowrap;
  color: #8cdae8;
  border: 1px solid #2e6378;
  padding: 4px 8px;
}
.detail-items small {
  display: block;
  margin-top: 9px;
  font-size: 10px;
  color: #8db3c8;
}
.detail-items p {
  font-size: 13px;
  line-height: 1.9;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.dialog-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  gap: 10px;
  color: #91b3c8;
  font-size: 11px;
}
.dialog-footer > div {
  display: flex;
  gap: 7px;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
}
@keyframes orbit {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .orbit-slow,
  .loading-orbit {
    animation: none;
  }
}
/* Scale both typography and instruments, not empty grid tracks, on large displays. */
/* 站点视角没有下方的区域明细，三栏可直接分配工作区剩余高度。 */
@media (min-width: 1361px) {
  .station-view:not(.screen-mode) {
    --c-unit: clamp(1px, min(0.053vw, 0.082dvh), 1.6px);
    display: flex;
    flex-direction: column;
    box-sizing: border-box;
    min-height: 100%;
  }
  .station-view:not(.screen-mode) .cockpit-main {
    flex: 1 0 auto;
    grid-template-rows: auto auto 1fr auto;
  }
  .station-view:not(.screen-mode) .wing .instrument {
    display: flex;
    flex-direction: column;
  }
  .station-view:not(.screen-mode) .trend-chart {
    flex: 1 0 calc(110 * var(--c-unit));
    height: 0;
  }
  .station-view:not(.screen-mode) .panel-scroll {
    flex: 1 0 190px;
    height: 0;
    max-height: none;
  }
  .station-view:not(.screen-mode) .core-hero {
    flex: 1 0 auto;
  }
  .station-view:not(.screen-mode) .orbital-gauge {
    width: min(60%, clamp(200px, 18dvh, 360px));
  }
  .station-view:not(.screen-mode) .flow-controls button {
    padding-block: clamp(12px, 1.3dvh, 28px);
  }
  .station-view:not(.screen-mode) .capture-breakdown {
    flex: 1 0 auto;
    grid-template-columns: min(30%, calc(150 * var(--c-unit))) minmax(0, 1fr);
  }
}
@media (min-width: 1361px) and (max-height: 1199px) {
  .station-view:not(.screen-mode) {
    padding-block: 14px;
  }
  .station-view:not(.screen-mode) .cockpit-header {
    margin-bottom: 10px;
  }
  .station-view:not(.screen-mode) .cockpit-main {
    gap: 10px;
  }
  .station-view:not(.screen-mode) .scope-line {
    margin-top: 6px;
  }
  .station-view:not(.screen-mode) .kpi {
    padding-block: 9px;
  }
  .station-view:not(.screen-mode) .kpi p {
    margin-block: 4px;
  }
  .station-view:not(.screen-mode) .instrument {
    padding-block: 12px;
  }
  .station-view:not(.screen-mode) .downstream {
    margin-bottom: 0;
  }
  .station-view:not(.screen-mode) .downstream summary span {
    display: inline;
    margin-left: 8px;
  }
  .station-view:not(.screen-mode) .flow-controls button {
    padding-block: 10px;
  }
}
@media (min-width: 1361px) and (min-height: 1200px) {
  .station-view:not(.screen-mode) .capture-modes {
    grid-template-columns: 1fr;
  }
  .station-view:not(.screen-mode) .flow-controls span {
    font-size: calc(13 * var(--c-unit));
  }
  .station-view:not(.screen-mode) .flow-controls strong {
    font-size: calc(29 * var(--c-unit));
  }
}
@media (min-width: 1500px) and (min-height: 900px) {
  .station-view.screen-mode .cockpit-main { grid-template-rows: auto auto 1fr auto; }
  .station-view.screen-mode .core-hero { flex: 1; }
  .station-view.screen-mode .orbital-gauge { width: min(64%, calc(264 * var(--c-unit))); }
  .station-view.screen-mode .flow-controls { gap: calc(14 * var(--c-unit)); }
  .station-view.screen-mode .flow-controls button { padding: calc(24 * var(--c-unit)); }
  .station-view.screen-mode .flow-controls span { font-size: calc(14 * var(--c-unit)); }
  .station-view.screen-mode .flow-controls strong { font-size: calc(32 * var(--c-unit)); }
  .station-view.screen-mode .capture-breakdown { flex: 1; grid-template-columns: 30% 1fr; }
  .station-view.screen-mode .capture-modes { grid-template-columns: 1fr; }
  .station-view.screen-mode .visit-calendar { font-size: calc(14 * var(--c-unit)); }
  .operations-cockpit.screen-mode {
    --c-unit: clamp(1px, min(0.05208333vw, 0.09259259dvh), 2px);
    display: flex;
    flex-direction: column;
    height: 100dvh;
    box-sizing: border-box;
    padding: calc(14 * var(--c-unit)) calc(22 * var(--c-unit));
  }
  .screen-mode .cockpit-header {
    min-height: calc(68 * var(--c-unit));
    margin-bottom: calc(10 * var(--c-unit));
    flex-shrink: 0;
  }
  .screen-mode .command-bar {
    flex-shrink: 0;
    padding: calc(6 * var(--c-unit)) calc(14 * var(--c-unit));
    gap: calc(10 * var(--c-unit));
  }
  .screen-mode .cockpit-main {
    flex: 1;
    min-height: 0;
    grid-template-rows:
      auto auto minmax(calc(390 * var(--c-unit)), 2.1fr) minmax(calc(190 * var(--c-unit)), 1fr)
      auto;
    gap: calc(10 * var(--c-unit));
  }
  .screen-mode .kpi {
    padding: calc(8 * var(--c-unit)) calc(16 * var(--c-unit));
  }
  .screen-mode .kpi-label {
    line-height: 1.2;
  }
  .screen-mode .kpi-value {
    font-size: calc(36 * var(--c-unit));
    margin-top: calc(5 * var(--c-unit));
  }
  .screen-mode .kpi p {
    margin: calc(3 * var(--c-unit)) 0;
    font-size: calc(9 * var(--c-unit));
    line-height: 1.4;
  }
  .screen-mode .scope-line {
    margin-top: calc(6 * var(--c-unit));
  }
  .screen-mode .command-grid,
  .screen-mode .wing,
  .screen-mode .action-deck {
    min-height: 0;
    gap: calc(10 * var(--c-unit));
  }
  .screen-mode .wing {
    grid-template-rows: minmax(0, 1.05fr) minmax(0, 1fr);
  }
  .screen-mode .instrument {
    display: flex;
    flex-direction: column;
    min-height: 0;
    padding: calc(12 * var(--c-unit));
  }
  .screen-mode .aging-instrument,
  .screen-mode .command-core {
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: #2d6278 transparent;
  }
  .screen-mode .core-hero {
    flex-shrink: 0;
  }
  .screen-mode .downstream {
    margin-bottom: calc(6 * var(--c-unit));
    padding-top: calc(8 * var(--c-unit));
    flex-shrink: 0;
  }
  .screen-mode .downstream summary span {
    display: inline;
    margin-left: calc(8 * var(--c-unit));
    font-size: calc(9 * var(--c-unit));
  }
  .screen-mode .instrument-title {
    flex-shrink: 0;
    margin-bottom: calc(8 * var(--c-unit));
    padding-bottom: calc(8 * var(--c-unit));
  }
  .screen-mode .panel-scroll,
  .screen-mode .region-matrix,
  .screen-mode .regional-detail :deep(.region-table) {
    flex: 1;
    min-height: 0;
    max-height: none;
    overflow-y: auto;
    overflow-x: hidden;
  }
  .screen-mode .regional-detail :deep(.region-table) {
    overflow-x: auto;
  }
  .screen-mode .core-visual {
    min-height: calc(175 * var(--c-unit));
  }
  .screen-mode .orbital-gauge {
    width: calc(180 * var(--c-unit));
  }
  .screen-mode .region-matrix {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    flex: 1 1 calc(130 * var(--c-unit));
  }
  .screen-mode .region-matrix button {
    padding: calc(7 * var(--c-unit)) calc(9 * var(--c-unit));
  }
  .screen-mode .trend-chart {
    flex: 1 1 auto;
    min-height: calc(65 * var(--c-unit));
    height: 0;
    max-height: none;
  }
  .screen-mode .panel-caption,
  .screen-mode .trend-insights {
    flex-shrink: 0;
  }
  .screen-mode .trend-insights {
    margin-block: calc(5 * var(--c-unit)) calc(8 * var(--c-unit));
  }
  .screen-mode .age-alert {
    margin-block: calc(4 * var(--c-unit));
    padding-block: calc(3 * var(--c-unit));
  }
  .screen-mode .age-bars {
    gap: calc(7 * var(--c-unit));
    margin-block: calc(6 * var(--c-unit));
    flex-shrink: 0;
  }
  .screen-mode .instrument-note {
    margin-bottom: 0;
    margin-top: auto;
    padding-top: calc(2 * var(--c-unit));
    line-height: 1.5;
  }
  .screen-mode .regional-detail :deep(td) {
    padding-block: calc(8 * var(--c-unit));
  }
  .screen-mode .station-list {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-content: start;
    column-gap: calc(16 * var(--c-unit));
  }
  .screen-mode .station-list button {
    padding-block: calc(9 * var(--c-unit));
  }
  .screen-mode .methodology {
    padding-top: calc(5 * var(--c-unit));
  }
  .screen-mode .methodology summary {
    line-height: 1.3;
  }
}
@container (min-width: 650px) {
  .region-matrix {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
@container (max-width: 560px) {
  .core-hero {
    grid-template-columns: 1fr;
  }
  .intake-callout {
    border-left: 0;
    border-top: 1px solid #285369;
    padding: 12px 0 0;
    grid-template-columns: 1fr 1fr;
    grid-template-areas: 'eyebrow audit' 'facts track' 'facts note' 'facts action';
  }
  .intake-eyebrow {
    grid-area: eyebrow;
  }
  .intake-facts {
    grid-area: facts;
    align-self: start;
  }
  .intake-callout > .signal-track {
    grid-area: track;
  }
  .intake-callout > span:not(.intake-eyebrow) {
    grid-area: note;
  }
  .intake-callout > button {
    grid-area: action;
  }
  .audit-caption {
    grid-area: audit;
    padding-top: 0;
  }
}
@media (max-width: 1360px) {
  .command-grid {
    grid-template-columns: minmax(215px, 1fr) minmax(330px, 1.5fr);
  }
  .right-wing {
    grid-column: 1/-1;
    grid-template-columns: 1fr 1fr;
    grid-template-rows: auto;
  }
  .kpi {
    padding: 15px 12px;
  }
  .kpi-label {
    font-size: 10px;
  }
  .kpi p {
    font-size: 9px;
  }
  .kpi-value {
    font-size: 30px;
  }
  .brand-mark {
    font-size: 12px;
  }
  .brand-mark small {
    font-size: 8px;
  }
  .cockpit-title h1 {
    font-size: 25px;
    letter-spacing: 3px;
  }
  .cockpit-title p {
    letter-spacing: 4px;
  }
  .brand-glyph {
    font-size: 30px;
  }
  .action-deck {
    grid-template-columns: 1.4fr 1fr;
  }
}
@media (max-width: 850px) {
  .operations-cockpit {
    padding: 16px;
  }
  .cockpit-header {
    grid-template-columns: 1fr auto;
    gap: 15px;
  }
  .brand-mark {
    display: none;
  }
  .cockpit-title {
    text-align: left;
    padding-left: 0;
  }
  .cockpit-title p {
    font-size: 9px;
  }
  .cockpit-title h1 {
    font-size: 23px;
  }
  .header-actions .data-status {
    display: none;
  }
  .kpi-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .kpi:nth-child(3) {
    border-right: 0;
  }
  .kpi:nth-child(-n + 3) {
    border-bottom: 1px solid #285168;
  }
  .command-grid {
    grid-template-columns: 1fr;
  }
  .command-core {
    grid-row: 1;
  }
  .left-wing,
  .right-wing {
    grid-template-columns: 1fr 1fr;
    grid-template-rows: auto;
  }
  .action-deck {
    grid-template-columns: 1fr;
  }
  .core-visual {
    min-height: 240px;
  }
  .orbital-gauge {
    width: 245px;
  }
  .gauge-label strong {
    font-size: 43px;
  }
  .core-readout {
    min-width: 70px;
  }
  .region-matrix {
    max-height: 200px;
  }
  .snapshot-time {
    width: 100%;
    margin-left: 0;
  }
  .scope-line {
    flex-wrap: wrap;
  }
  .instrument-title h2 {
    font-size: 13px;
  }
}
@media (max-width: 520px) {
  .operations-cockpit {
    padding: 12px;
    border-radius: 5px;
  }
  .operations-cockpit.screen-mode {
    padding: 12px;
  }
  .cockpit-header {
    display: flex;
    justify-content: space-between;
    margin-bottom: 13px;
    gap: 8px;
  }
  .cockpit-title h1 {
    font-size: 19px;
    letter-spacing: 2px;
  }
  .cockpit-title p {
    font-size: 8px;
    letter-spacing: 3px;
  }
  .header-actions {
    gap: 0;
  }
  .screen-button {
    font-size: 10px;
    padding: 8px;
  }
  .screen-button span {
    margin-left: 2px;
  }
  .command-bar {
    padding: 10px;
    gap: 8px;
  }
  .command-label {
    width: 100%;
    display: flex;
    align-items: center;
    margin-bottom: 3px;
  }
  .command-bar label {
    flex: 1 1 40%;
  }
  .command-bar input {
    width: 100%;
    font-size: 11px;
    padding: 4px;
  }
  .command-bar .region-select {
    flex-basis: 50%;
  }
  .command-bar select {
    width: 100%;
    min-width: 0;
    font-size: 11px;
  }
  .command-bar .console-button {
    padding: 8px;
    font-size: 11px;
  }
  .snapshot-time {
    font-size: 9px;
    line-height: 1.8;
  }
  .kpi {
    padding: 13px 9px;
  }
  .kpi-index {
    display: none;
  }
  .kpi-label {
    font-size: 10px;
    padding-right: 0;
  }
  .kpi-value {
    font-size: 27px;
  }
  .kpi-value small {
    font-size: 9px;
    margin-left: 3px;
  }
  .kpi p {
    font-size: 8px;
    min-height: 26px;
  }
  .left-wing,
  .right-wing {
    grid-template-columns: 1fr;
  }
  .instrument {
    padding: 13px;
  }
  .core-visual {
    min-height: 200px;
  }
  .orbital-gauge {
    width: 195px;
    min-width: 150px;
  }
  .core-readout {
    min-width: 45px;
    font-size: 9px;
  }
  .core-readout strong {
    font-size: 21px;
  }
  .core-readout small {
    font-size: 7px;
  }
  .gauge-label > span {
    font-size: 9px;
  }
  .gauge-label strong {
    font-size: 32px;
  }
  .gauge-label em {
    font-size: 7px;
    letter-spacing: 1px;
  }
  .flow-controls {
    gap: 6px;
  }
  .flow-controls strong {
    font-size: 21px;
  }
  .flow-controls span {
    font-size: 10px;
  }
  .region-matrix {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    max-height: 245px;
  }
  .core-meta {
    font-size: 8px;
    gap: 9px;
  }
  .core-meta > span {
    width: 100%;
    margin: 0;
  }
  .instrument-title > span {
    font-size: 7px;
  }
  .scope-line {
    font-size: 9px;
    line-height: 1.7;
  }
  .table-signals,
  .standards-list {
    max-height: 290px;
  }
  .dialog-footer {
    flex-wrap: wrap;
  }
  .cockpit-dialog {
    width: 96vw;
  }
  .operations-dialog-head {
    padding: 15px;
  }
  .dialog-body {
    padding: 0 15px;
  }
  .operations-dialog-head h3 {
    font-size: 16px;
  }
}
</style>
