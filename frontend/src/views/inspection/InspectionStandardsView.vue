<template>
  <div v-if="hasPermission" class="library">
    <section class="library-tools panel" aria-label="规范查询与导出">
      <div class="masthead">
        <div class="identity">
          <span class="book-mark">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1Zm0 0v14M5 9l4 1m-4 3 4 1m6-4 4-1m-4 5 4-1"/>
            </svg>
          </span>
          <div>
            <h2>巡检规范库</h2>
            <div class="stats">共 <b>{{ standards.length }}</b> 条{{ primaryLabel }}<span></span>已关联 <b>{{ linkedCount }}</b> 条</div>
          </div>
        </div>
        <div class="perspectives" role="group" aria-label="规范查看方式">
          <button v-for="mode in modes" :key="mode.value" type="button"
            :aria-pressed="mode.value === viewMode" :disabled="loading || savingMode || exporting"
            @click="changeMode(mode.value)">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path v-if="mode.value === 'internal'" d="M4 5h16v14H4zM9 5v14M13 10h3m-3 4h3"/>
              <path v-else d="M4 5h16v14H4zM15 5v14M8 10h3m-3 4h3"/>
            </svg>
            {{ mode.label }}
          </button>
        </div>
        <div class="actions">
          <button class="refresh" type="button" :disabled="loading || savingMode" @click="fetchStandards" aria-label="刷新数据" title="刷新数据">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-1.6 5M20 5v6h-6"/></svg>
          </button>
          <div class="formats" role="group" aria-label="导出格式">
            <button v-for="format in formats" :key="format.value" type="button" :disabled="exporting"
              :aria-pressed="exportFormat === format.value" @click="exportFormat = format.value">{{ format.label }}</button>
          </div>
          <button class="download" type="button" :disabled="loading || exporting || !exportItems.length"
            :title="isExternal ? '导出筛选结果关联的内部规范，跨页去重' : '导出全部符合筛选条件的规范，包含其他页'" @click="exportFilteredStandards">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg>
            <span v-if="exporting">生成中…</span>
            <span v-else>导出<template v-if="isExternal"><span class="wide-label">关联</span>内部<span class="wide-label">规范</span></template> {{ exportItems.length }} 条</span>
          </button>
        </div>
      </div>
      <div v-if="saveError" class="save-warning" role="alert">
        已切换视角，但未能保存到当前账号。<button type="button" :disabled="savingMode || loading" @click="saveMode">重新保存</button>
      </div>
      <UnboundExternalStandards v-if="!isExternal" :items="unbound" :busy="loading" />
      <div class="query">
        <label class="search-box">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
          <input v-model.trim="keyword" type="search" aria-label="搜索规范"
            :placeholder="isExternal ? '搜索外部 ID、原文、检查表或关联的内部规范' : '搜索规范 ID、正文、标签或检查表'" />
        </label>
        <button type="button" class="toggle" aria-controls="standard-filters"
          :aria-expanded="filtersOpen" @click="filtersOpen = !filtersOpen">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="17" r="2"/></svg>
          {{ filtersOpen ? '收起' : '筛选' }}<b v-if="activeFilterCount">{{ activeFilterCount }}</b>
        </button>
        <button class="reset" type="button" :disabled="!keyword && !activeFilterCount" @click="resetFilters()">重置</button>
      </div>
      <div v-show="filtersOpen" id="standard-filters" class="filters">
        <label>
          <span>规范状态</span>
          <select v-model="status" :class="{ applied: status }">
            <option value="">全部</option><option value="on">启用</option><option value="off">{{ isExternal ? '停用或未启用' : '停用 · 已封存' }}</option>
          </select>
        </label>
        <template v-if="isExternal">
          <label>
            <span>检查表</span>
            <select v-model="tableId" :class="{ applied: tableId }" @change="versionId = ''">
              <option value="">全部检查表</option>
              <option v-for="[id, name] in tables" :key="id" :value="id">{{ name }}</option>
            </select>
          </label>
          <label>
            <span>所属版本</span>
            <select v-model="versionId" :class="{ applied: versionId }">
              <option value="">全部版本</option>
              <option v-for="[id, row] in versions" :key="id" :value="id">
                {{ tableId ? '' : row.inspection_table_name + ' · ' }}{{ externalVersion(row) }}
              </option>
            </select>
          </label>
          <label>
            <span>内部规范关联</span>
            <select v-model="binding" :class="{ applied: binding }">
              <option value="">全部</option><option value="linked">已关联</option><option value="unlinked">未关联</option>
            </select>
          </label>
        </template>
        <label v-for="group in filterableTagGroups" :key="getTagGroupFilterKey(group)">
          <span>{{ group.group_name }}</span>
          <select v-model="tagFilters[getTagGroupFilterKey(group)]"
            :class="{ applied: tagFilters[getTagGroupFilterKey(group)] !== FILTER_ALL_VALUE }">
            <option :value="FILTER_ALL_VALUE">全部</option>
            <option v-for="tag in filterOptions[getTagGroupFilterKey(group)]" :key="tag.tag_key || tag.tag_name" :value="tag.tag_name">
              {{ tag.tag_name }}
            </option>
          </select>
        </label>
      </div>
    </section>

    <div v-if="loadError" role="alert" class="notice panel">{{ loadError }} <button type="button" @click="fetchStandards">重试</button></div>
    <div v-if="loading && !standards.length" class="notice panel" role="status">正在加载规范…</div>
    <div v-else-if="!filteredStandards.length && !loadError" class="notice panel" role="status">
      {{ standards.length ? '未找到符合条件的规范' : '暂无' + primaryLabel }}
      <button v-if="standards.length" type="button" @click="resetFilters()">清空筛选</button>
    </div>
    <div v-else-if="activeStandard" class="workspace-grid" :class="{ compact: !filtersOpen }">
      <section ref="catalog" class="catalog panel" aria-label="规范清单">
        <div class="pane-head">
          <h3>{{ primaryLabel }}清单 <span class="count" aria-live="polite">{{ filteredStandards.length }}</span></h3>
          <select v-model.number="pageSize" aria-label="每页条数">
            <option v-for="size in [8, 16, 32]" :key="size" :value="size">{{ size }} 条 / 页</option>
          </select>
        </div>
        <div ref="results" class="results">
          <button v-for="item in paginatedStandards" :key="viewMode + item.id" type="button" class="entry"
            :aria-current="activeStandard.id === item.id && !isMobile" @click="selectStandard(item)">
            <span class="entry-head"><b>{{ displayId(item) }}<span v-if="!item.is_active" class="archived">{{ isExternal ? externalState(item) : '已封存' }}</span></b>
              <small>{{ linksFor(item).length ? '关联' + (isExternal ? '内部' : '外部') + ' ' + linksFor(item).length + ' 条' : '未关联' }}
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg>
              </small>
            </span>
            <span v-if="isExternal" class="source">{{ item.inspection_table_name || '未知检查表' }}<b v-if="item.version_number">V{{ item.version_number }}</b></span>
            <span class="preview">{{ getStandardContent(item) || '暂无规范内容' }}</span>
            <span v-if="isExternal && item.linked_internals.length" class="mini-tags">
              <span v-for="peer in item.linked_internals.slice(0, 3)" :key="peer.id">{{ peer.internal_standard_id }}</span>
              <small v-if="item.linked_internals.length > 3">+{{ item.linked_internals.length - 3 }}</small>
            </span>
            <span v-else-if="item.custom_tags?.length" class="mini-tags">
              <span v-for="tag in item.custom_tags.slice(0, 2)" :key="tag.id">{{ tag.tag_name }}</span>
              <small v-if="item.custom_tags.length > 2">+{{ item.custom_tags.length - 2 }}</small>
            </span>
          </button>
        </div>
        <nav v-if="totalPages > 1" class="pages" aria-label="规范翻页">
          <button type="button" aria-label="上一页" :disabled="page === 1" @click="goToPage(page - 1)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5-7 7 7 7"/></svg>
          </button>
          <template v-for="item in visiblePageItems" :key="item.key">
            <span v-if="item.type === 'ellipsis'">…</span>
            <button v-else type="button" :aria-current="page === item.value ? 'page' : undefined"
              @click="goToPage(item.value)">{{ item.value }}</button>
          </template>
          <button type="button" aria-label="下一页" :disabled="page === totalPages" @click="goToPage(page + 1)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg>
          </button>
        </nav>
      </section>

      <component :is="isMobile ? 'dialog' : 'section'" ref="reader" class="reader panel" aria-labelledby="standard-title">
        <div class="pane-head">
          <h3 id="standard-title">{{ primaryLabel }} <span class="id">{{ displayId(activeStandard) }}</span>
            <span v-if="isExternal" :class="activeStandard.is_active ? 'enabled' : 'archived'">{{ externalState(activeStandard) }}</span>
            <span v-else-if="!activeStandard.is_active" class="archived">已封存</span>
          </h3>
          <button v-if="isMobile" type="button" aria-label="关闭详情" @click="reader.close()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M5 19 19 5"/></svg>
          </button>
        </div>
        <div :key="viewMode + activeStandard.id" class="reading">
          <details v-if="isExternal" class="reference original"
            :open="!activeStandard.linked_internals.length || (activeStandard.standard_detail_text.length <= 120 && detailFields(activeStandard.standard_detail_text).length <= 3)">
            <summary>
              <span class="source">{{ activeStandard.inspection_table_name || '未知检查表' }}<b>{{ externalVersion(activeStandard) }}</b></span>
              <span class="disclosure"><span>展开原文</span><span>收起原文</span>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
              </span>
              <span class="preview">{{ activeStandard.standard_detail_text || '暂无外部规范详情' }}</span>
            </summary>
            <dl v-if="activeStandard.standard_detail_text">
              <div v-for="(field, index) in detailFields(activeStandard.standard_detail_text)" :key="index">
                <dt v-if="field.label">{{ field.label }}</dt><dd>{{ field.value }}</dd>
              </div>
            </dl>
            <p v-else>暂无外部规范详情</p>
          </details>
          <p v-else class="body-text">{{ getStandardContent(activeStandard) || '暂无规范内容' }}</p>
          <div v-if="activeStandard.custom_tags?.length" class="tags">
            <span v-for="tag in activeStandard.custom_tags" :key="tag.id">
              <i :style="{ backgroundColor: tag.color || '#108579' }"></i>{{ tag.group_name }}<b>{{ tag.tag_name }}</b>
            </span>
          </div>
          <h4>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2"/></svg>
            关联{{ linkedLabel }} <span class="count">{{ linksFor(activeStandard).length }}</span>
          </h4>
          <article v-for="link in activeStandard.linked_internals" :key="link.id" class="reference internal">
            <h5><span>{{ link.internal_standard_id }}</span><span v-if="!link.is_active" class="archived">已封存</span></h5>
            <p>{{ getStandardContent(link) || '暂无规范内容' }}</p>
            <div v-if="link.custom_tags?.length" class="tags">
              <span v-for="tag in link.custom_tags" :key="tag.id">
                <i :style="{ backgroundColor: tag.color || '#108579' }"></i>{{ tag.group_name }}<b>{{ tag.tag_name }}</b>
              </span>
            </div>
          </article>
          <article v-for="link in activeStandard.linked_externals" :key="link.external_standard_id" class="reference">
            <h5><span>外部 ID {{ standardNumber(link.external_standard_id) }}</span>{{ link.inspection_table_name || '未知检查表' }}<template v-if="link.version_number"> · V{{ link.version_number }}</template></h5>
            <dl v-if="link.standard_detail_text">
              <div v-for="(field, index) in detailFields(link.standard_detail_text)" :key="index">
                <dt v-if="field.label">{{ field.label }}</dt><dd>{{ field.value }}</dd>
              </div>
            </dl>
            <p v-else>暂无外部规范详情</p>
          </article>
          <p v-if="!linksFor(activeStandard).length">暂无关联的{{ linkedLabel }}</p>
        </div>
      </component>
    </div>
  </div>
  <div v-else role="alert">当前账号无权访问巡检规范库。</div>
</template>

<script setup>
import { standardNumber } from '../../utils/standardNumber.js'
import axios from 'axios'
import UnboundExternalStandards from '../../components/UnboundExternalStandards.vue'
import { downloadStandardFile } from '../../utils/standardDownload.js'
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import {
  distinctInternals, externalLibrary, externalSearchIndex, externalState, externalVersion,
  groupKey as getTagGroupFilterKey, libraryFilterOptions, librarySearchIndex, libraryWire, unpackLibrary
} from '../../utils/standardLibrary.js'

const currentRole = localStorage.getItem('user_role') || ''
let localPermissions
try {
  localPermissions = JSON.parse(localStorage.getItem('permissions') || '{}') || {}
} catch {
  localPermissions = {}
}

const hasPermission = currentRole === 'root' || Boolean(localPermissions.view_inspection_standards)
const FILTER_ALL_VALUE = '__ALL__'
const loading = ref(false)
const exporting = ref(false)
const exportFormat = ref('pdf')
const modes = [{ value: 'internal', label: '按内部规范' }, { value: 'external', label: '按外部规范' }]
const viewMode = ref('internal')
const savingMode = ref(false)
const saveError = ref(false)
const isExternal = computed(() => viewMode.value === 'external')
const primaryLabel = computed(() => isExternal.value ? '外部规范' : '内部规范')
const linkedLabel = computed(() => isExternal.value ? '内部规范' : '外部规范')
const internals = shallowRef([])
const externals = shallowRef([])
const unbound = shallowRef(null)
const externalRows = computed(() => externalLibrary(externals.value, internals.value, unbound.value))
const standards = computed(() => isExternal.value ? externalRows.value : internals.value)
const tableId = ref('')
const versionId = ref('')
const binding = ref('')
const tables = computed(() => new Map(externalRows.value.filter(r => r.inspection_table_id)
  .map(r => [r.inspection_table_id, r.inspection_table_name])))
const versions = computed(() => new Map(externalRows.value
  .filter(r => r.checklist_version_id && (!tableId.value || r.inspection_table_id === tableId.value))
  .map(r => [r.checklist_version_id, r])))
const tagGroups = shallowRef([])
const selectedId = ref(null)
const reader = ref(null)
const catalog = ref(null)
const results = ref(null)
const loadError = ref('')
const formats = [{ label: 'PDF', value: 'pdf' }, { label: 'Excel', value: 'xlsx' }]
const keyword = ref('')
const status = ref('')
const page = ref(1)
const pageSize = ref(8)
const isMobile = ref(window.matchMedia('(max-width: 768px)').matches)
const filtersOpen = ref(!isMobile.value)
const tagFilters = reactive({})

const linksFor = item => (isExternal.value ? item.linked_internals : item.linked_externals) || []
const displayId = item => isExternal.value ? standardNumber(item.external_standard_id) : item.internal_standard_id
const linkedCount = computed(() => standards.value.filter(item => linksFor(item).length).length)
const filterableTagGroups = computed(() => isExternal.value ? [] : tagGroups.value.filter(group => group.is_filterable))
const activeFilterCount = computed(() => Number(Boolean(status.value)) + (isExternal.value
  ? [tableId.value, versionId.value, binding.value].filter(Boolean).length
  : Object.values(tagFilters).filter(value => value !== FILTER_ALL_VALUE).length))

const detailFields = (text) => text.split('\n').map(line => {
  const split = line.indexOf('：')
  return split > 0
    ? { label: line.slice(0, split), value: line.slice(split + 1) }
    : { label: '', value: line }
})

const getStandardContent = (item) => String(item?.content || item?.standard_detail_text || '').trim()

const searchIndex = computed(() => isExternal.value
  ? externalSearchIndex(externalRows.value) : librarySearchIndex(internals.value, true))

const filteredStandards = computed(() => {
  const text = keyword.value.toLowerCase()
  if (!text && !activeFilterCount.value) return standards.value
  const groups = filterableTagGroups.value.filter(group => tagFilters[getTagGroupFilterKey(group)] !== FILTER_ALL_VALUE)
  return standards.value.filter((item, index) => {
    if (status.value && item.is_active !== (status.value === 'on')) return false
    if (text && !searchIndex.value[index].includes(text)) return false
    if (isExternal.value) {
      return (!tableId.value || item.inspection_table_id === tableId.value)
        && (!versionId.value || item.checklist_version_id === versionId.value)
        && (!binding.value || Boolean(item.linked_internals.length) === (binding.value === 'linked'))
    }
    return groups.every(group => item.tags.some(tag =>
      tag.group_name === group.group_name && tag.tag_name === tagFilters[getTagGroupFilterKey(group)]))
  })
})

const ensureTagFilters = () => {
  const keys = new Set(filterableTagGroups.value.map((group) => getTagGroupFilterKey(group)))
  Object.keys(tagFilters).forEach((key) => {
    if (!keys.has(key)) delete tagFilters[key]
  })
  keys.forEach((key) => {
    if (!Object.prototype.hasOwnProperty.call(tagFilters, key)) {
      tagFilters[key] = FILTER_ALL_VALUE
    }
  })
}

const filterOptions = computed(() => libraryFilterOptions(internals.value, filterableTagGroups.value, true))
const exportItems = computed(() => isExternal.value ? distinctInternals(filteredStandards.value) : filteredStandards.value)

const resetFilters = (keepSearch = false) => {
  status.value = ''
  if (!keepSearch) keyword.value = ''
  tableId.value = ''
  versionId.value = ''
  binding.value = ''
  page.value = 1
  selectedId.value = null
  Object.keys(tagFilters).forEach((key) => {
    tagFilters[key] = FILTER_ALL_VALUE
  })
}

const saveMode = async () => {
  if (savingMode.value || loading.value) return
  savingMode.value = true
  try {
    await axios.put('/api/inspection-internal-standards/view-mode', { view_mode: viewMode.value })
    saveError.value = false
  } catch {
    saveError.value = true
  } finally {
    savingMode.value = false
  }
}

const applyMode = mode => {
  if (viewMode.value === mode) return
  viewMode.value = mode
  resetFilters(true)
}

const changeMode = mode => {
  if (loading.value || savingMode.value || viewMode.value === mode) return
  applyMode(mode)
  ensureTagFilters()
  saveMode()
}

const escapeHtml = (value) => {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

const htmlWithLineBreaks = (value, fallback = '-') => {
  const text = String(value ?? '').trim() || fallback
  return escapeHtml(text).replace(/\n/g, '<br>')
}

const formatExportDateTime = (date = new Date()) => {
  const pad = (value) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

const buildExportFilterSummary = () => {
  const parts = []
  const text = keyword.value.trim()
  if (isExternal.value) {
    parts.push('按外部规范筛选，关联内部规范去重')
    if (tableId.value) parts.push(tables.value.get(tableId.value))
    if (versionId.value) parts.push(externalVersion(versions.value.get(versionId.value)))
    if (binding.value) parts.push('已关联')
  }
  if (status.value) parts.push(status.value === 'on' ? '启用' : isExternal.value ? '停用或未启用' : '已封存')
  if (text) parts.push(`关键词：${text}`)
  filterableTagGroups.value.forEach((group) => {
    const value = String(tagFilters[getTagGroupFilterKey(group)] || FILTER_ALL_VALUE).trim()
    if (value && value !== FILTER_ALL_VALUE) parts.push(`${group.group_name}：${value}`)
  })
  return parts.length ? parts.join('；') : '全部'
}

const buildExportFieldItems = (item) => {
  const tags = (item.tags || []).map((tag) => `${tag.group_name}：${tag.tag_name}`).join('；') || '-'
  return `
    <div class="field-item long"><span>内部规范内容</span><strong>${htmlWithLineBreaks(getStandardContent(item))}</strong></div>
    <div class="field-item long"><span>规范标签</span><strong>${htmlWithLineBreaks(tags)}</strong></div>
  `
}

const buildExportExternalLinks = (item) => {
  const links = item.linked_externals || []
  if (!links.length) {
    return '<span class="external-empty">未关联外部规范</span>'
  }
  return links.map((link) => `
    <span class="external-tag">
      ${escapeHtml(standardNumber(link.external_standard_id) || '-')} · ${escapeHtml(link.inspection_table_name || '未知检查表')}
    </span>
  `).join('')
}

const buildStandardsExportDocument = () => {
  const rows = exportItems.value.map((item, index) => `
    <article class="standard-row">
      <div class="row-head">
        <div>
          <span class="row-index">${index + 1}</span>
          <strong>${escapeHtml(item.internal_standard_id || '-')}</strong>
        </div>
        <span>${item.is_active ? '' : '已封存 · '}关联外部规范 ${item.linked_externals?.length || 0} 条</span>
      </div>
      <div class="field-grid">
        ${buildExportFieldItems(item)}
      </div>
      <div class="external-line">
        <em>外部规范</em>
        <div>${buildExportExternalLinks(item)}</div>
      </div>
    </article>
  `).join('')

  return `
    <main class="document">
      <header class="doc-head">
        <div>
          <h1>巡检规范库导出</h1>
          <div class="subtitle">仅导出内部规范内容；外部规范仅保留外部规范ID和检查表名称。</div>
        </div>
        <div class="meta">
          <div>导出时间：${escapeHtml(formatExportDateTime())}</div>
          <div>规范数量：${exportItems.value.length} 条</div>
        </div>
      </header>
      <div class="filter-line">筛选条件：${escapeHtml(buildExportFilterSummary())}</div>
      ${rows || '<div class="filter-line">当前筛选条件下暂无内部规范。</div>'}
    </main>
  `
}

const buildExportStyles = () => `
  * { box-sizing: border-box; }
  .document {
    width: 794px;
    padding: 30px;
    color: #111827;
    background: #ffffff;
    font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
    font-size: 9.5px;
    line-height: 1.45;
  }
  .doc-head {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 14px;
    padding-bottom: 6px;
    margin-bottom: 7px;
    border-bottom: 1.5px solid #0f766e;
  }
  h1 {
    margin: 0 0 3px;
    font-size: 18px;
    letter-spacing: 0.04em;
  }
  .subtitle,
  .meta {
    color: #64748b;
  }
  .meta {
    text-align: right;
    white-space: nowrap;
  }
  .filter-line {
    margin: 0 0 7px;
    padding: 5px 7px;
    border: 1px solid #dbe4ee;
    border-radius: 6px;
    background: #f8fafc;
    color: #334155;
  }
  .standard-row {
    break-inside: avoid;
    margin-bottom: 5px;
    padding: 6px 7px;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
  }
  .row-head {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding-bottom: 4px;
    margin-bottom: 5px;
    border-bottom: 1px solid #e2e8f0;
  }
  .row-head strong {
    color: #0f766e;
    font-size: 11px;
  }
  .row-head span:last-child {
    color: #64748b;
  }
  .row-index {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 18px;
    height: 18px;
    margin-right: 5px;
    border-radius: 999px;
    background: #ecfeff;
    color: #0f766e;
    font-weight: 800;
  }
  .field-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 3px 8px;
  }
  .field-item {
    min-width: 0;
    display: flex;
    gap: 4px;
    align-items: flex-start;
    padding: 2px 0;
  }
  .field-item.long {
    grid-column: 1 / -1;
  }
  .field-item span {
    flex: 0 0 auto;
    max-width: 72px;
    color: #64748b;
    font-weight: 700;
  }
  .field-item strong {
    min-width: 0;
    color: #111827;
    font-weight: 500;
    word-break: break-word;
  }
  .external-line {
    display: grid;
    grid-template-columns: 52px minmax(0, 1fr);
    gap: 6px;
    margin-top: 5px;
    padding-top: 5px;
    border-top: 1px dashed #cbd5e1;
  }
  .external-line em {
    color: #64748b;
    font-style: normal;
    font-weight: 800;
  }
  .external-tag,
  .external-empty {
    display: inline-block;
    margin: 0 4px 3px 0;
    padding: 2px 5px;
    border-radius: 999px;
    background: #f1f5f9;
    color: #334155;
    white-space: nowrap;
  }
  .external-empty {
    color: #94a3b8;
  }
`

const buildPdfBlobFromExportDocument = async () => {
  const [{ default: html2canvas }, { jsPDF }] = await Promise.all([
    import('html2canvas'),
    import('jspdf')
  ])
  const host = document.createElement('div')
  host.style.position = 'fixed'
  host.style.left = '-10000px'
  host.style.top = '0'
  host.style.width = '794px'
  host.style.background = '#fff'
  host.style.zIndex = '-1'
  host.innerHTML = `<style>${buildExportStyles()}</style>${buildStandardsExportDocument()}`
  document.body.appendChild(host)

  try {
    if (document.fonts?.ready) {
      await document.fonts.ready
    }
    const documentNode = host.querySelector('.document')
    if (!documentNode) {
      throw new Error('PDF 渲染容器初始化失败。')
    }
    const canvas = await html2canvas(documentNode, {
      backgroundColor: '#ffffff',
      scale: 2,
      useCORS: true,
      windowWidth: 794
    })
    const pdf = new jsPDF({ orientation: 'p', unit: 'pt', format: 'a4', compress: true })
    const pageWidth = pdf.internal.pageSize.getWidth()
    const pageHeight = pdf.internal.pageSize.getHeight()
    const pageCanvasHeight = Math.floor(canvas.width * (pageHeight / pageWidth))
    const pageCanvas = document.createElement('canvas')
    const pageContext = pageCanvas.getContext('2d')
    if (!pageContext) {
      throw new Error('PDF 渲染容器初始化失败。')
    }
    pageCanvas.width = canvas.width

    let sourceY = 0
    let pageIndex = 0
    while (sourceY < canvas.height) {
      const sliceHeight = Math.min(pageCanvasHeight, canvas.height - sourceY)
      pageCanvas.height = sliceHeight
      pageContext.clearRect(0, 0, pageCanvas.width, pageCanvas.height)
      pageContext.fillStyle = '#ffffff'
      pageContext.fillRect(0, 0, pageCanvas.width, pageCanvas.height)
      pageContext.drawImage(canvas, 0, sourceY, canvas.width, sliceHeight, 0, 0, canvas.width, sliceHeight)
      const imageData = pageCanvas.toDataURL('image/jpeg', 0.92)
      const imageHeight = (sliceHeight / canvas.width) * pageWidth
      if (pageIndex > 0) pdf.addPage()
      pdf.addImage(imageData, 'JPEG', 0, 0, pageWidth, imageHeight)
      sourceY += sliceHeight
      pageIndex += 1
    }

    return pdf.output('blob')
  } finally {
    host.remove()
  }
}

const exportFilteredStandards = async () => {
  if (exporting.value || loading.value || !exportItems.value.length) return
  if (exportFormat.value === 'xlsx') {
    exporting.value = true
    try {
      await downloadStandardFile({
        method: 'post', url: '/api/inspection-internal-standards/export',
        data: { ids: exportItems.value.map(item => item.id) }
      })
    } catch (error) {
      window.alert(error.message)
    } finally {
      exporting.value = false
    }
    return
  }
  const previewWindow = window.open('', '_blank')
  if (!previewWindow) {
    window.alert('浏览器阻止了导出窗口，请允许弹窗后再打开 PDF。')
    return
  }

  try {
    exporting.value = true
    previewWindow.document.open()
    previewWindow.document.write('<!doctype html><meta charset="utf-8"><title>正在生成PDF</title><body style="font-family: sans-serif; padding: 32px; color: #0f172a;">正在生成巡检规范库 PDF，请稍候...</body>')
    previewWindow.document.close()

    const pdfBlob = await buildPdfBlobFromExportDocument()
    const pdfUrl = URL.createObjectURL(pdfBlob)
    previewWindow.location.href = pdfUrl
    setTimeout(() => URL.revokeObjectURL(pdfUrl), 120000)
  } catch {
    if (previewWindow && !previewWindow.closed) {
      previewWindow.document.open()
      previewWindow.document.write('<!doctype html><meta charset="utf-8"><title>导出失败</title><body style="font-family: sans-serif; padding: 32px;">导出失败，请稍后重试。</body>')
      previewWindow.document.close()
    }
    window.alert('导出失败，请稍后重试。')
  } finally {
    exporting.value = false
  }
}

const totalPages = computed(() => Math.max(1, Math.ceil(filteredStandards.value.length / pageSize.value)))

const visiblePageItems = computed(() => {
  const total = totalPages.value
  const current = page.value
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => ({ type: 'page', value: index + 1, key: `p-${index + 1}` }))
  }
  const pages = new Set([1, total, current, current - 1, current + 1])
  const sorted = [...pages].filter((item) => item >= 1 && item <= total).sort((a, b) => a - b)
  const result = []
  sorted.forEach((value, index) => {
    const previous = sorted[index - 1]
    if (index > 0 && value - previous > 1) result.push({ type: 'ellipsis', key: `e-${previous}-${value}` })
    result.push({ type: 'page', value, key: `p-${value}` })
  })
  return result
})

const paginatedStandards = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filteredStandards.value.slice(start, start + pageSize.value)
})

const activeStandard = computed(() =>
  paginatedStandards.value.find(item => item.id === selectedId.value) || paginatedStandards.value[0]
)

const goToPage = (target) => {
  const next = Number.parseInt(target, 10)
  if (!Number.isFinite(next)) return
  page.value = Math.min(Math.max(next, 1), totalPages.value)
  if (isMobile.value) catalog.value?.scrollIntoView({ block: 'start' })
}

const selectStandard = (item) => {
  selectedId.value = item.id
  if (isMobile.value) reader.value.showModal()
}

const syncViewport = () => {
  isMobile.value = window.matchMedia('(max-width: 768px)').matches
}

const fetchStandards = async () => {
  if (!hasPermission || loading.value || savingMode.value) return
  loadError.value = ''
  try {
    loading.value = true
    const response = await axios.get('/api/inspection-internal-standards', {
      params: { wire: libraryWire, include_archived: '1', include_unbound: '1' }
    })
    const data = unpackLibrary(response.data)
    tagGroups.value = data.tag_groups
    internals.value = data.items
    externals.value = data.externals
    unbound.value = data.unbound_externals
    if (!saveError.value) applyMode(data.view_mode === 'external' ? 'external' : 'internal')
    ensureTagFilters()
    if (tableId.value && !tables.value.has(tableId.value)) tableId.value = ''
    if (versionId.value && !versions.value.has(versionId.value)) versionId.value = ''
  } catch {
    loadError.value = standards.value.length ? '刷新失败，仍显示上次加载的规范。' : '规范加载失败，请检查网络后重试。'
  } finally {
    loading.value = false
  }
}

watch([keyword, status, tagFilters, pageSize, tableId, versionId, binding], () => {
  page.value = 1
})

watch(filteredStandards, () => {
  if (page.value > totalPages.value) page.value = totalPages.value
})

watch(paginatedStandards, () => {
  selectedId.value = activeStandard.value?.id
  if (results.value) results.value.scrollTop = 0
}, { flush: 'post' })

onMounted(() => {
  syncViewport()
  window.addEventListener('resize', syncViewport)
  fetchStandards()
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', syncViewport)
})
</script>

<style scoped>
.library {
  --ink: #142e46;
  --muted: #576e84;
  --edge: #dae5ec;
  --teal: #08756e;
  --wash: #e9f8f5;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
  color: var(--ink);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.library * { box-sizing: border-box; }
.panel {
  min-width: 0;
  border: 1px solid var(--edge);
  border-radius: 18px;
  background: #fff;
  box-shadow: 0 4px 16px #16395206;
}
h2, h3, h4, h5, dl, dd, p { margin: 0; }
svg {
  width: 18px;
  height: 18px;
  flex: none;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
button, input, select {
  font: inherit;
  min-width: 0;
  color: inherit;
  background: white;
  border: 1px solid #d0dfe7;
  border-radius: 10px;
  height: 40px;
  padding: 0 13px;
}
button, select { cursor: pointer; }
button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-weight: 600;
  transition: background .16s, border-color .16s;
}
button:hover:not(:disabled), select:hover { background: #f2faf9; border-color: #81b9b4; }
button:disabled { opacity: .5; cursor: default; }
:is(button, input, select):focus-visible { outline: 2px solid #168e88; outline-offset: 1px; }

.library-tools { overflow: hidden; }
.masthead, .identity, h2, .stats, .actions, .formats, .query, .pane-head, h3, .entry-head,
.entry small, .mini-tags, .tags, .tags span, h4, h5, .pages, .notice {
  display: flex;
  align-items: center;
  gap: 10px;
}
.masthead, .pane-head, .entry-head { justify-content: space-between; }
.masthead {
  padding: 20px 22px;
  flex-wrap: wrap;
  gap: 16px;
  background: radial-gradient(ellipse at top left, #d7f5ed, transparent 56%), linear-gradient(115deg, #f6fcfa, #eef6ff);
  border-bottom: 1px solid var(--edge);
}
.identity { gap: 14px; }
.perspectives {
  display: inline-flex;
  padding: 4px;
  gap: 3px;
  margin-right: auto;
  border: 1px solid #c8e0df;
  border-radius: 13px;
  background: #ffffffb8;
}
.perspectives button {
  height: 34px;
  border: 0;
  border-radius: 9px;
  background: transparent;
  color: var(--muted);
  font-size: 14px;
  white-space: nowrap;
  transition: none;
}
.perspectives button[aria-pressed=true],
.perspectives button[aria-pressed=true]:hover {
  background: var(--teal);
  color: #fff;
  opacity: 1;
  box-shadow: 0 2px 5px #08565b24;
}
.save-warning {
  padding: 8px 20px;
  background: #fff6e3;
  color: #865414;
  font-size: 13px;
}
.save-warning button { padding: 0 10px; height: 30px; margin-left: 6px; }
.book-mark {
  display: grid;
  place-items: center;
  width: 50px;
  height: 50px;
  background: linear-gradient(135deg, #159c8c, #08565b);
  color: white;
  border-radius: 15px;
  box-shadow: 0 4px 10px #106e6826;
}
.book-mark svg { width: 29px; height: 29px; stroke-width: 1.55; }
h2 { font-size: 22px; line-height: 1.35; }
.count, .id, h5 span {
  font-size: 13px;
  padding: 3px 9px;
  border-radius: 7px;
  color: var(--teal);
  background: var(--wash);
  font-weight: 650;
}
.stats { color: var(--muted); margin-top: 5px; gap: 4px; font-size: 13px; }
.stats b { color: var(--ink); }
.stats span { background: #b5ccce; height: 12px; width: 1px; margin: 0 6px; }
.refresh, .reader button { width: 40px; padding: 0; flex-shrink: 0; }
.formats { gap: 2px; background: #e0ebf4; padding: 4px; border-radius: 11px; }
.formats button {
  height: 32px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  font-size: 13px;
}
.formats button[aria-pressed=true] { background: white; color: var(--teal); box-shadow: 0 1px 4px #20495620; }
.download, .pages button[aria-current] { background: var(--teal); border-color: var(--teal); color: white; }
.download:hover:not(:disabled), .pages button[aria-current]:hover { background: #075c58; }
.query { padding: 16px 22px; }
.search-box { position: relative; min-width: 0; flex: 1; }
.search-box svg { position: absolute; left: 13px; top: 11px; color: var(--muted); }
.search-box input { width: 100%; padding-left: 40px; background: #f8fafc; }
.search-box input:focus { background: white; }
.toggle[aria-expanded=true], .toggle b, .filters select.applied {
  color: var(--teal);
  background: var(--wash);
  border-color: #9ad4cc;
}
.filters {
  padding: 0 22px 18px;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(160px, 100%), 1fr));
  gap: 12px;
}
.filters label { display: grid; gap: 6px; min-width: 0; }
.filters span { font-size: 13px; color: var(--muted); font-weight: 600; }
.filters select { width: 100%; text-overflow: ellipsis; padding: 0 8px; }
.notice { padding: 44px 16px; justify-content: center; color: var(--muted); flex-wrap: wrap; }

.workspace-grid {
  --pane-height: max(470px, calc(100dvh - 405px));
  display: grid;
  grid-template-columns: minmax(min(330px, 43%), 35%) minmax(0, 1fr);
  align-items: start;
  gap: 16px;
}
.workspace-grid.compact { --pane-height: max(470px, calc(100dvh - 320px)); }
.catalog, section.reader, dialog[open] {
  display: flex;
  flex-direction: column;
  max-height: var(--pane-height);
  overflow: hidden;
}
.pane-head {
  min-height: 60px;
  flex: none;
  border-bottom: 1px solid var(--edge);
  padding: 12px 18px;
}
h3, h4 { font-size: 16px; }
.pane-head select { height: 32px; padding: 0 6px; font-size: 13px; color: var(--muted); }
.results, .reading { overflow-y: auto; scrollbar-width: thin; scrollbar-color: #b9cdd8 transparent; }
.results { padding: 8px; }
.entry {
  display: grid;
  width: 100%;
  height: auto;
  grid-template-columns: minmax(0, 1fr);
  text-align: left;
  padding: 13px 14px;
  border-color: transparent;
  font-weight: 400;
  gap: 8px;
}
.entry + .entry { margin-top: 3px; }
.entry[aria-current=true] {
  background: #effaf7;
  border-color: #9cdad1;
  box-shadow: inset 3px 0 var(--teal);
}
.archived { display: inline-block; padding: 3px 7px; color: #576e84; background: #edf1f5; font-size: 12px; border-radius: 6px; margin-left: 6px; }
.enabled { color: var(--teal); font-size: 12px; }
#standard-title { flex-wrap: wrap; gap: 7px; }
.source { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 13px; }
.source b { color: #295986; background: #e0ecfa; font-size: 12px; padding: 2px 5px; border-radius: 5px; }
.entry-head b { color: var(--teal); font-size: 15px; }
.entry small { flex-shrink: 0; color: var(--muted); font-size: 12px; gap: 3px; }
.entry svg, .pages svg { height: 15px; width: 15px; }
.preview { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; line-height: 1.65; }
.mini-tags { gap: 6px; }
.mini-tags span {
  text-overflow: ellipsis;
  overflow: hidden;
  white-space: nowrap;
  background: #eff3f8;
  color: #425b76;
  padding: 3px 7px;
  border-radius: 5px;
  font-size: 12px;
}
.entry[aria-current=true] .mini-tags span { background: #d9f1eb; color: #14675e; }
.pages { padding: 12px 6px; gap: 4px; flex-wrap: wrap; justify-content: center; border-top: 1px solid var(--edge); }
.pages button { height: 31px; min-width: 29px; padding: 0 6px; border-radius: 7px; font-size: 13px; }
.reader { color: var(--ink); }
.reader .pane-head { padding-inline: 22px; }
.id { font-size: 15px; font-variant-numeric: tabular-nums; }
.reading { padding: 20px 22px 24px; }
.body-text { white-space: pre-wrap; font-size: 17px; line-height: 1.9; }
.tags { margin-top: 16px; flex-wrap: wrap; gap: 8px; }
.tags span { background: #f6f9fc; border: 1px solid #e3edf4; padding: 5px 9px; color: var(--muted); font-size: 12px; gap: 7px; border-radius: 7px; }
.tags b { color: var(--ink); }
.tags i { width: 7px; height: 7px; border-radius: 50%; flex: none; }
h4 { margin: 20px 0 14px; border-top: 1px solid var(--edge); padding-top: 20px; }
h4 svg { color: var(--teal); }
.reference { border: 1px solid var(--edge); border-radius: 12px; overflow: hidden; }
.reference + .reference { margin-top: 14px; }
h5 { flex-wrap: wrap; padding: 12px 16px; font-size: 14px; background: #f3f7fb; }
h5 span { color: #295986; background: #e0ecfa; }
dl { padding: 2px 16px; }
dl div { display: flex; gap: 15px; line-height: 1.8; padding: 10px 0; }
dl div + div { border-top: 1px solid #edf2f6; }
dt { flex: 0 0 7em; color: var(--muted); }
dd { white-space: pre-wrap; min-width: 0; }
.reference p { padding: 16px; color: var(--muted); }
.internal h5 { background: #f2faf8; }
.internal h5 span:not(.archived) { color: var(--teal); background: #d7f1eb; }
.internal h5 .archived { margin: 0; color: var(--muted); background: #e5ebf2; }
.internal p { color: var(--ink); line-height: 1.75; white-space: pre-wrap; font-size: 15px; }
.internal .tags { margin: 0; padding: 0 16px 14px; }
.original summary {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  list-style: none;
  background: #f3f7fb;
  padding: 13px 16px;
  cursor: pointer;
}
.original summary::-webkit-details-marker { display: none; }
.original summary:focus-visible { outline: 2px solid var(--teal); outline-offset: -2px; }
.original .source { font-size: 14px; flex-wrap: wrap; }
.disclosure { display: inline-flex; align-items: center; gap: 3px; font-size: 13px; font-weight: 600; color: var(--teal); }
.original .preview { grid-column: 1 / -1; color: var(--muted); }
.original[open] .preview, .original[open] .disclosure span:first-child,
.original:not([open]) .disclosure span:nth-child(2) { display: none; }
.original[open] .disclosure svg { transform: rotate(180deg); }
@media (min-width: 769px) and (max-width: 1240px) {
  .masthead { gap: 12px; }
  .perspectives { margin: 0; }
  .actions { margin-left: auto; }
}
@media (max-width: 1000px) {
  dl div { flex-direction: column; gap: 2px; }
  dt { flex-basis: auto; font-size: 13px; }
}
@media (max-width: 768px) {
  .library, .workspace-grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .masthead, .query, .pane-head, .reading, .reader .pane-head { padding: 14px; }
  .actions { width: 100%; gap: 8px; }
  .perspectives { width: 100%; }
  .perspectives button { flex: 1; padding: 0 5px; }
  .masthead { gap: 12px; }
  .identity { gap: 10px; }
  .stats { font-size: 12px; }
  .book-mark { width: 42px; height: 42px; }
  .actions { flex-wrap: wrap; }
  .actions .download { flex-basis: 120px; }
  .wide-label { display: none; }
  .entry-head { align-items: start; }
  .entry-head .archived { margin-left: 4px; }
  .formats button { padding: 0 9px; }
  .download { flex: 1; padding: 0 6px; font-size: 13px; }
  .query { flex-wrap: wrap; gap: 8px; }
  .search-box { flex-basis: 100%; }
  .search-box input, .filters select { font-size: 16px; }
  .search-box input::placeholder { font-size: 13px; }
  .reset, .toggle { flex: 1; height: 36px; }
  .filters { grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 0 14px 14px; }
  .catalog { max-height: none; scroll-margin-top: 74px; }
  .results { overflow: visible; }
  dialog[open] {
    position: fixed;
    inset: auto 0 0;
    margin: auto;
    width: 100%;
    max-width: 100%;
    max-height: 90dvh;
    border: none;
    border-radius: 20px 20px 0 0;
    padding: 0 0 env(safe-area-inset-bottom);
    overscroll-behavior: contain;
  }
  dialog::backdrop { background: #0c203466; }
  .reading { overscroll-behavior: contain; }
  .body-text { font-size: 16px; }
  .pages button { height: 36px; }
}
</style>
