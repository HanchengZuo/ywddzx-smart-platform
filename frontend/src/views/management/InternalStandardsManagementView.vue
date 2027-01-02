<template>
  <div v-if="hasPermission" class="manager">
    <div class="panel">
      <header>
        <div class="identity">
          <span class="mark">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 7V3H6a3 3 0 0 0-3 3v12a3 3 0 0 0 3 3h3M3 18a3 3 0 0 1 3-3h4M8 8h5m-1 13 1-4 7-7 3 3-7 7Z"/></svg>
          </span>
          <div>
            <h2>巡检规范库数据管理</h2>
            <p>内部规范 <b>{{ internalStandards.length }}</b> 条　已封存 <b>{{ archivedCount }}</b> 条　共用外部规范 <b>{{ sharedCount }}</b> 条</p>
          </div>
        </div>
        <div class="tools">
          <button type="button" :disabled="busy" @click="fetchAll" title="刷新数据" aria-label="刷新数据">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-1.6 5M20 5v6h-6"/></svg>
          </button>
          <button type="button" :disabled="busy" @click="openTagDialog">标签群组</button>
          <button type="button" :disabled="busy" @click="exportBackup('xlsx')" title="导出全部内部规范，不受当前筛选影响">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/></svg>导出 Excel
          </button>
          <button type="button" :disabled="busy" @click="exchange.open()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3M7 8l5-5 5 5M4 15v5h16v-5"/></svg>批量导入
          </button>
          <button class="primary" type="button" :disabled="busy" @click="openStandardDialog()">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M4 12h16"/></svg>新增内部规范
          </button>
        </div>
      </header>
      <UnboundExternalStandards :items="unbound" :busy="busy" manage @create="createForExternal" />
      <InternalStandardExchange ref="exchange" :user-id="currentUserId" :has-archives="archivedCount > 0" @imported="afterImport"
        @download="exportBackup" @restore="triggerImportBackup" />
      <input ref="importFileInput" hidden type="file" accept="application/json,.json"
        :disabled="busy" @change="handleImportBackup" />
      <div class="source">
        <div>
          <strong>巡检登记来源</strong> <span class="badge">{{ usageModeLabel }}</span>
          <small v-if="usageMode.updated_at">{{ usageMode.updated_at }} · {{ usageMode.updated_by_name || usageMode.updated_by_username || '系统' }} 调整</small>
          <p>{{ usageModeDescription }}</p>
        </div>
        <div v-if="canSwitchSource" class="segments" role="group" aria-label="巡检登记规范来源">
          <button v-for="(label, mode) in sources" :key="mode" type="button" :aria-pressed="usageMode.mode === mode"
            :disabled="busy" @click="updateUsageMode(mode)">{{ label }}</button>
        </div>
        <small v-else>仅查看来源 · 切换需单独授权</small>
      </div>
    </div>

    <div v-if="message.text" class="notice" :class="message.type" role="status">{{ message.text }}</div>
    <section ref="catalog" class="panel catalog">
      <div class="toolbar">
        <h3>内部规范清单 <span class="badge" aria-live="polite">{{ filteredInternalStandards.length }}</span></h3>
        <label class="search">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
          <input v-model.trim="keyword" type="search" aria-label="搜索内部规范" placeholder="搜索内外部 ID、内容、标签或检查表" />
        </label>
        <button type="button" :aria-expanded="filtersOpen" @click="filtersOpen = !filtersOpen">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="17" r="2"/></svg>
          {{ filtersOpen ? '收起筛选' : '筛选' }}{{ filterCount ? ' · ' + filterCount : '' }}
        </button>
        <button type="button" :disabled="!keyword && !filterCount" @click="clearFilters">重置</button>
      </div>
      <div v-if="filtersOpen" class="filters">
        <div class="id-filters">
          <div class="criterion">
            <label for="library-internal-id">内部规范 ID</label>
            <StandardIdFilter id="library-internal-id" v-model="internalIds" internal />
          </div>
          <div class="criterion">
            <label for="library-external-id">外部规范 ID</label>
            <StandardIdFilter id="library-external-id" v-model="externalIds" />
          </div>
          <label class="criterion">关联情况
            <select v-model="linkScope">
              <option value="">全部</option>
              <option value="shared">共用外部规范</option>
              <option value="multiple">关联多条外部规范</option>
              <option value="empty">未关联</option>
            </select>
          </label>
          <label class="criterion">规范状态
            <select v-model="status"><option value="">全部</option><option value="on">启用</option><option value="off">停用 · 已封存</option></select>
          </label>
        </div>
        <div v-if="filterableTagGroups.length" class="tag-filters">
          <div v-for="group in filterableTagGroups" :key="getTagGroupFilterKey(group)" class="criterion">
            <label :for="'library-' + getTagGroupFilterKey(group)">{{ group.group_name }}</label>
            <InspectionFilterSelect :id="'library-' + getTagGroupFilterKey(group)" multiple :label="group.group_name"
              v-model="tagFilters[getTagGroupFilterKey(group)]" :options="filterOptions[getTagGroupFilterKey(group)]"
              placeholder="搜索或多选" />
          </div>
        </div>
        <p class="match-help">ID 精确匹配，支持粘贴 Excel 列。同一项可匹配任一值，不同项须同时满足。</p>
      </div>
      <div v-else-if="filterCount" class="active-filters">
        <button v-if="internalIds" type="button" @click="internalIds = ''">内部 ID · {{ standardIdSummary([...internalSet]) }} ×</button>
        <button v-if="externalIds" type="button" @click="externalIds = ''">外部 ID · {{ standardIdSummary([...externalSet]) }} ×</button>
        <span v-if="filterCount > Number(!!internalSet.size) + Number(!!externalSet.size)">其他条件已生效</span>
      </div>
      <div v-if="!rows.length" class="empty">
        {{ loading ? '正在加载规范…' : internalStandards.length ? '没有符合条件的内部规范' : '暂无内部规范' }}
        <button v-if="internalStandards.length" type="button" @click="clearFilters">清空筛选</button>
      </div>
      <article v-for="item in rows" :key="item.id">
        <div class="row-head">
          <h4>{{ item.internal_standard_id }} <small class="badge" :class="{ off: !item.is_active }">{{ item.is_active ? '启用' : '停用 · 已封存' }}</small></h4>
          <small v-if="!item.is_active">仅供查阅，使用新版外部规范请新增内部规范。</small>
          <div v-else class="row-actions">
            <button type="button" :disabled="busy" class="accent" @click="openStandardDialog(item, 2)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2"/></svg>管理关联
            </button>
            <button type="button" :disabled="busy" @click="openStandardDialog(item)">编辑</button>
            <button type="button" class="danger" :disabled="busy" @click="deleteStandard(item)">删除</button>
          </div>
        </div>
        <p class="content-text">{{ item.content || '-' }}</p>
        <div v-if="item.custom_tags?.length" class="chips">
          <span v-for="tag in item.custom_tags" :key="tag.id"><i :style="{backgroundColor:tag.color}" />{{ tag.group_name }} · {{ tag.tag_name }}</span>
        </div>
        <div class="links">
          <strong>外部规范 · {{ item.linked_externals.length }}</strong>
          <button v-for="link in expanded.has(item.id) ? item.linked_externals : item.linked_externals.slice(0, 4)"
            :key="link.external_standard_id" type="button"
            :title="'查看关联此 ID 的全部内部规范：' + owners.get(link.external_standard_id).join('、')"
            @click="trace(link.external_standard_id)">
            <b>{{ standardNumber(link.external_standard_id) }}</b>{{ link.inspection_table_name || '未知检查表' }}
            <span v-if="owners.get(link.external_standard_id).length > 1">共用 {{ owners.get(link.external_standard_id).length }}</span>
          </button>
          <button v-if="item.linked_externals.length > 4" type="button" :aria-expanded="expanded.has(item.id)"
            @click="expanded.has(item.id) ? expanded.delete(item.id) : expanded.add(item.id)">
            {{ expanded.has(item.id) ? '收起' : '展开其余 ' + (item.linked_externals.length - 4) + ' 条' }}
          </button>
        </div>
      </article>
      <footer v-if="filteredInternalStandards.length > 8">
        <select v-model.number="size" aria-label="每页条数">
          <option v-for="n in [8,16,32]" :key="n" :value="n">{{ n }} 条 / 页</option>
        </select>
        <StandardPager v-model="page" :count="filteredInternalStandards.length" :size="size" @update:model-value="scrollToList" />
      </footer>
    </section>

    <dialog ref="tagModal" class="tag-modal" aria-label="标签群组" @cancel.prevent="closeTagDialog">
      <div v-if="tagDialog.visible" class="dialog-inner">
        <div class="modal-head">
          <div>
            <div class="section-kicker">标签群组</div>
            <h3>内部规范标签体系</h3>
            <p>外部规范ID和检查表是系统标签；这里维护区域、环节、专业等自定义标签群组。</p>
          </div>
          <button class="modal-close" aria-label="关闭标签群组" :disabled="saving" type="button" @click="closeTagDialog">×</button>
        </div>

        <div class="field-config-help">
          <span>每个标签群组可以配置多个标签，内部规范可在同一群组内选择一个或多个标签。</span>
          <span>颜色配置在标签群组上，同一群组内的所有标签会使用同一种颜色。</span>
        </div>

        <div class="field-config-list">
          <div v-for="(group, groupIndex) in tagDialog.groups" :key="group.local_id" class="tag-group-config-card"
            :style="{ '--group-color': group.color || '#2563EB' }">
            <div class="tag-group-card-head">
              <div class="tag-group-title-block">
                <span class="field-order">群组 {{ groupIndex + 1 }}</span>
                <span class="tag-group-color-dot"></span>
                <input v-model.trim="group.group_name" type="text" placeholder="标签群组名称，例如：区域、环节、专业" />
              </div>
              <div class="tag-group-tools">
                <label class="tag-group-color-field">
                  <span>群组颜色</span>
                  <input v-model="group.color" type="color" />
                </label>
                <label class="filter-switch">
                  <input v-model="group.is_filterable" type="checkbox" />
                  <span>可筛选</span>
                </label>
                <div class="field-row-actions">
                  <button class="compact" type="button" :disabled="groupIndex === 0" @click="moveTagGroup(groupIndex, -1)">上移</button>
                  <button class="compact" type="button" :disabled="groupIndex === tagDialog.groups.length - 1"
                    @click="moveTagGroup(groupIndex, 1)">下移</button>
                  <button class="danger compact" type="button" @click="removeTagGroup(groupIndex)">删除群组</button>
                </div>
              </div>
            </div>

            <div class="tag-group-meta-line">
              <span>已配置 {{ group.tags.length }} 个标签</span>
              <span v-if="group.keyword">当前筛选 {{ getVisibleTagRows(group).length }} 个</span>
            </div>

            <div class="tag-config-toolbar">
              <input v-model.trim="group.newTagName" type="text" placeholder="输入标签名称，回车添加"
                @keydown.enter.prevent="addTag(groupIndex)" />
              <button class="compact" type="button" @click="addTag(groupIndex)">添加标签</button>
              <input v-model.trim="group.keyword" type="search" placeholder="搜索本群组标签" />
            </div>

            <div class="tag-config-list">
              <div v-for="row in getVisibleTagRows(group)" :key="row.tag.local_id" class="tag-config-row">
                <span class="tag-edit-color-mark"></span>
                <input v-model.trim="row.tag.tag_name" type="text" placeholder="标签名称，例如：加油区、卸油区" />
                <button class="tag-remove-icon-btn" type="button" title="删除标签" @click="removeTag(groupIndex, row.tagIndex)">×</button>
              </div>
              <div v-if="!getVisibleTagRows(group).length" class="empty-tag-inline">
                {{ group.tags.length ? '没有匹配的标签。' : '当前群组还没有标签。' }}
              </div>
            </div>
          </div>
          <div v-if="!tagDialog.groups.length" class="empty-schema-card">
            当前没有自定义标签群组。可以直接新增一个“区域”标签群组开始维护。
          </div>
        </div>
        <div v-if="tagDialog.error" class="dialog-message error">{{ tagDialog.error }}</div>

        <div class="modal-actions">
          <button type="button" @click="addTagGroup">添加标签群组</button>
          <div>
            <button type="button" @click="closeTagDialog">取消</button>
            <button class="primary" type="button" :disabled="saving" @click="saveTagGroups">
              {{ saving ? '保存中...' : '保存标签群组' }}
            </button>
          </div>
        </div>
      </div>
    </dialog>

    <dialog ref="editor" aria-labelledby="editor-title" @cancel.prevent="closeStandardDialog">
      <div v-if="standardDialog.visible" class="dialog-inner">
        <div class="modal-head">
          <div>
            <h3 id="editor-title">{{ current ? '编辑内部规范' : '新增内部规范' }}
              <span class="badge">{{ current?.internal_standard_id || '保存后自动编号' }}</span>
            </h3>
            <p v-if="standardDialog.step === 2" class="excerpt" :title="standardDialog.form.content">
              {{ standardDialog.form.content || '可先选择外部规范，再补充内部规范内容。' }}
            </p>
          </div>
          <button type="button" :disabled="saving" aria-label="关闭编辑" @click="closeStandardDialog">×</button>
        </div>
        <div class="steps">
          <button type="button" :aria-pressed="standardDialog.step === 1" @click="standardDialog.step = 1">内容与标签</button>
          <button type="button" :aria-pressed="standardDialog.step === 2" @click="standardDialog.step = 2">
            关联外部规范 · {{ standardDialog.form.external_links.length }}
          </button>
        </div>
        <div v-show="standardDialog.step === 1" class="edit-fields">
          <label for="standard-content"><b>内部规范内容</b>　{{ standardDialog.form.content.length }} / 3000</label>
          <textarea id="standard-content" v-model.trim="standardDialog.form.content" maxlength="3000" rows="6" placeholder="填写内部规范内容" />
          <label><input v-model="standardDialog.form.is_active" type="checkbox" /> 启用这条内部规范</label>
          <p v-if="!standardDialog.form.is_active" class="dialog-message">停用后永久封存，不能再编辑、删除或重新启用。</p>
          <section v-for="group in customTagGroups" :key="group.id">
            <strong><i :style="{ backgroundColor:group.color }" />{{ group.group_name }}</strong>
            <div class="chips">
              <button v-for="tag in group.tags" :key="tag.id" type="button" :aria-pressed="isTagSelected(tag.id)" @click="toggleTag(tag.id)">
                {{ tag.tag_name }}
              </button>
            </div>
          </section>
        </div>
        <ExternalStandardPicker v-show="standardDialog.step === 2" v-model="standardDialog.form.external_links" :inert="saving"
          :items="externalStandards" :current="current" @update:model-value="standardDialog.error = ''" />
        <div v-if="standardDialog.error" class="dialog-message" role="alert">{{ standardDialog.error }}</div>
        <div class="modal-actions">
          <button v-if="standardDialog.step === 2" type="button" @click="standardDialog.step = 1">返回内容</button>
          <small v-else>已选 {{ standardDialog.form.tag_ids.length }} 个标签</small>
          <div>
            <button type="button" :disabled="saving" @click="closeStandardDialog">取消</button>
            <button v-if="standardDialog.step === 1" class="primary" type="button" @click="standardDialog.step = 2">下一步：关联规范</button>
            <button v-else class="primary" type="button" :disabled="saving" @click="saveStandard">
              {{ saving ? '保存中…' : current ? '保存修改' : '创建内部规范' }}
            </button>
          </div>
        </div>
      </div>
    </dialog>
  </div>
  <div v-else role="alert">当前账号无权访问巡检规范库数据管理页面。</div>
</template>

<script setup>
import { standardNumber } from '../../utils/standardNumber.js'
import StandardIdFilter from '@/components/StandardIdFilter.vue'
import InspectionFilterSelect from '@/components/InspectionFilterSelect.vue'
import { splitStandardIds, standardIdSummary } from '@/utils/standardIdFilters'
import axios from 'axios'
import UnboundExternalStandards from '../../components/UnboundExternalStandards.vue'
import { computed, nextTick, onMounted, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { groupKey as getTagGroupFilterKey, libraryFilterOptions, librarySearchIndex, libraryWire, pickerCandidates, unpackLibrary } from '../../utils/standardLibrary.js'
import ExternalStandardPicker from './ExternalStandardPicker.vue'
import StandardPager from './StandardPager.vue'
import InternalStandardExchange from './InternalStandardExchange.vue'
import { downloadStandardFile } from '../../utils/standardDownload.js'

const currentUserId = localStorage.getItem('user_id') || ''
const currentRole = localStorage.getItem('user_role') || ''
let localPermissions
try {
  localPermissions = JSON.parse(localStorage.getItem('permissions') || '{}') || {}
} catch {
  localPermissions = {}
}

const hasPermission = currentRole === 'root' || Boolean(localPermissions.manage_internal_standards)
const canSwitchSource = currentRole === 'root' || Boolean(localPermissions.switch_inspection_standard_source)
const TAG_COLOR_PALETTE = [
  '#2563EB',
  '#0F766E',
  '#D97706',
  '#DC2626',
  '#7C3AED',
  '#0891B2',
  '#65A30D',
  '#DB2777',
  '#4F46E5',
  '#EA580C'
]
const loading = ref(false)
const saving = ref(false)
const savingUsageMode = ref(false)
const keyword = ref('')
const tagGroups = shallowRef([])
const internalStandards = shallowRef([])
const unbound = shallowRef(null)
const externalCatalog = shallowRef([])
const externalStandards = computed(() => pickerCandidates(externalCatalog.value, internalStandards.value))
const importFileInput = ref(null)
const exchange = ref(null)
const tagFilters = reactive({})
const message = reactive({ text: '', type: 'info' })
const usageMode = reactive({
  mode: 'internal',
  mode_label: '内部规范库',
  updated_at: '',
  updated_by_username: '',
  updated_by_name: ''
})
let messageTimer = null

const createEmptyStandardForm = () => ({
  id: null,
  internal_standard_id: '',
  content: '',
  is_active: true,
  external_links: [],
  tag_ids: []
})

const tagDialog = reactive({
  visible: false,
  groups: [],
  error: ''
})

const standardDialog = reactive({
  visible: false,
  step: 1,
  form: createEmptyStandardForm(),
  error: ''
})

const busy = computed(() => loading.value || saving.value || savingUsageMode.value)
const sources = { internal: '内部规范库', external: '外部规范库' }
const tagModal = ref(null)
const editor = ref(null)
const catalog = ref(null)
const filtersOpen = ref(window.innerWidth > 768)
const linkScope = ref('')
const status = ref('')
const internalIds = ref('')
const externalIds = ref('')
const internalSet = computed(() => new Set(splitStandardIds(internalIds.value)))
const externalSet = computed(() => new Set(splitStandardIds(externalIds.value)))
const expanded = reactive(new Set())
const page = ref(1)
const size = ref(8)
const current = computed(() => internalStandards.value.find(row => row.id === standardDialog.form.id))
const owners = computed(() => {
  const map = new Map()
  for (const item of internalStandards.value) {
    for (const { external_standard_id: id } of item.linked_externals) {
      if (!map.has(id)) map.set(id, [])
      map.get(id).push(item.internal_standard_id)
    }
  }
  return map
})
const archivedCount = computed(() => internalStandards.value.filter(item => !item.is_active).length)
const sharedCount = computed(() => [...owners.value.values()].filter(codes => codes.length > 1).length)
const filterCount = computed(() => [status.value, linkScope.value, internalSet.value.size,
  externalSet.value.size, ...Object.values(tagFilters).map(values => values.length)].filter(Boolean).length)

const setMessage = (text, type = 'info') => {
  if (messageTimer) window.clearTimeout(messageTimer)
  message.text = text
  message.type = type
  if (text) {
    messageTimer = window.setTimeout(() => {
      message.text = ''
      messageTimer = null
    }, 2600)
  }
}

const customTagGroups = computed(() => tagGroups.value.filter((group) => group.group_type === 'custom' && !group.is_system))
const filterableTagGroups = computed(() => tagGroups.value.filter(group =>
  group.is_filterable && group.group_type !== 'external_standard'))

const usageModeLabel = computed(() => sources[usageMode.mode])
const usageModeDescription = computed(() => usageMode.mode === 'external'
  ? '巡检登记会直接搜索和引用检查表原件库中的外部规范ID，问题仍会挂到对应检查表规范下。'
  : '巡检登记会搜索和引用内部规范ID，并按挂载关系自动写入对应外部规范问题。')

const searchIndex = computed(() => librarySearchIndex(internalStandards.value))
const filteredInternalStandards = computed(() => {
  const text = keyword.value.toLowerCase()
  if (!text && !filterCount.value) return internalStandards.value
  const groups = filterableTagGroups.value.filter(group => tagFilters[getTagGroupFilterKey(group)]?.length)
  const tables = groups.find(group => group.group_type === 'inspection_table')
  const selectedTables = tables ? tagFilters[getTagGroupFilterKey(tables)] : []
  const custom = groups.filter(group => group !== tables)
  return internalStandards.value.filter((item, index) => {
    const links = item.linked_externals
    if (status.value && item.is_active !== (status.value === 'on')) return false
    if (internalSet.value.size && !internalSet.value.has(item.internal_standard_id.toUpperCase())) return false
    if ((externalSet.value.size || selectedTables.length) && !links.some(link =>
      (!externalSet.value.size || externalSet.value.has(standardNumber(link.external_standard_id))) &&
      (!selectedTables.length || selectedTables.includes(link.inspection_table_name)))) return false
    if (linkScope.value === 'empty' && links.length) return false
    if (linkScope.value === 'multiple' && links.length < 2) return false
    if (linkScope.value === 'shared' && !links.some(link => owners.value.get(link.external_standard_id).length > 1)) return false
    if (text && !searchIndex.value[index].includes(text)) return false
    return custom.every(group => item.tags.some(tag =>
      tag.group_name === group.group_name && tagFilters[getTagGroupFilterKey(group)].includes(tag.tag_name)))
  })
})

const rows = computed(() => filteredInternalStandards.value.slice((page.value - 1) * size.value, page.value * size.value))
watch([keyword, status, linkScope, internalIds, externalIds, tagFilters, size], () => { page.value = 1 })
watch(filteredInternalStandards, items => {
  page.value = Math.min(page.value, Math.ceil(items.length / size.value) || 1)
})
const scrollToList = () => catalog.value.scrollIntoView({ block: 'start' })
const trace = id => {
  clearFilters()
  externalIds.value = standardNumber(id)
  scrollToList()
}

const filterOptions = computed(() => {
  const options = libraryFilterOptions(internalStandards.value, filterableTagGroups.value, true)
  return Object.fromEntries(Object.entries(options).map(([key, tags]) => [key, tags.map(tag => tag.tag_name)]))
})

const clearFilters = () => {
  keyword.value = status.value = linkScope.value = internalIds.value = externalIds.value = ''
  for (const key of Object.keys(tagFilters)) tagFilters[key] = []
}

const createLocalId = (prefix) => `${prefix}_${Date.now()}_${Math.random().toString(16).slice(2)}`

const randomTagGroupColor = (seed = '') => {
  if (seed) {
    let hash = 0
    String(seed).split('').forEach((char) => {
      hash = ((hash << 5) - hash) + char.charCodeAt(0)
      hash |= 0
    })
    return TAG_COLOR_PALETTE[Math.abs(hash) % TAG_COLOR_PALETTE.length]
  }
  return TAG_COLOR_PALETTE[Math.floor(Math.random() * TAG_COLOR_PALETTE.length)]
}

const getVisibleTagRows = (group) => {
  const keywordText = String(group?.keyword || '').trim().toLowerCase()
  return (group?.tags || [])
    .map((tag, tagIndex) => ({ tag, tagIndex }))
    .filter(({ tag }) => !keywordText || String(tag.tag_name || '').toLowerCase().includes(keywordText))
}

const fetchInternalStandards = async () => {
  const response = await axios.get('/api/management/internal-standards', {
    params: { user_id: currentUserId, wire: libraryWire, include_unbound: '1' }
  })
  const data = unpackLibrary(response.data)
  // During a rolling deployment only pre-16.8 servers need the second request.
  externalCatalog.value = data.externals ?? (await axios.get('/api/external-standards')).data.items
  unbound.value = data.unbound_externals
  tagGroups.value = data.tag_groups
  internalStandards.value = data.items
  Object.assign(usageMode, data.usage_mode)
  const prev = { ...tagFilters }
  for (const key of Object.keys(tagFilters)) delete tagFilters[key]
  for (const group of filterableTagGroups.value) {
    const key = getTagGroupFilterKey(group)
    tagFilters[key] = (prev[key] || []).filter(value => filterOptions.value[key].includes(value))
  }
}

const fetchAll = async () => {
  if (!hasPermission || loading.value) return
  try {
    loading.value = true
    await fetchInternalStandards()
  } catch (error) {
    setMessage(error?.response?.data?.error || '规范数据加载失败。', 'error')
  } finally {
    loading.value = false
  }
}

const updateUsageMode = async (mode) => {
  if (!canSwitchSource || savingUsageMode.value || usageMode.mode === mode) return
  if (!window.confirm(`确认将全平台巡检登记切换为${mode === 'external' ? '外部' : '内部'}规范库？`)) return
  try {
    savingUsageMode.value = true
    const response = await axios.put('/api/management/internal-standards/usage-mode', {
      user_id: currentUserId,
      mode
    })
    Object.assign(usageMode, response.data?.usage_mode || {})
    setMessage(response.data?.message || '巡检登记规范来源已更新。', 'success')
  } catch (error) {
    setMessage(error?.response?.data?.error || '巡检登记规范来源更新失败。', 'error')
  } finally {
    savingUsageMode.value = false
  }
}

const openTagDialog = () => {
  tagDialog.groups = customTagGroups.value.map((group) => ({
    ...group,
    color: group.color || randomTagGroupColor(group.group_name),
    is_filterable: group.is_filterable ?? true,
    keyword: '',
    newTagName: '',
    local_id: group.id || createLocalId('group'),
    tags: (group.tags || []).map((tag) => ({
      ...tag,
      color: group.color || tag.color || randomTagGroupColor(group.group_name),
      local_id: tag.id || createLocalId('tag')
    }))
  }))
  tagDialog.error = ''
  tagDialog.visible = true
  nextTick(() => tagModal.value.showModal())
}

const closeTagDialog = () => {
  if (saving.value) return
  tagModal.value.close()
  tagDialog.visible = false
}

const addTagGroup = () => {
  tagDialog.error = ''
  tagDialog.groups.push({
    local_id: createLocalId('group'),
    group_name: '',
    color: randomTagGroupColor(),
    is_filterable: true,
    keyword: '',
    newTagName: '',
    tags: []
  })
}

const removeTagGroup = (index) => {
  const group = tagDialog.groups[index]
  if (group?.tags?.some((tag) => internalStandards.value.some((item) => (item.custom_tag_ids || []).includes(tag.id)))) {
    const confirmed = window.confirm(`标签群组【${group.group_name}】已有内部规范使用。删除后这些标签绑定会同步移除，确定继续吗？`)
    if (!confirmed) return
  }
  tagDialog.groups.splice(index, 1)
}

const moveTagGroup = (index, offset) => {
  const targetIndex = index + offset
  if (targetIndex < 0 || targetIndex >= tagDialog.groups.length) return
  const [item] = tagDialog.groups.splice(index, 1)
  tagDialog.groups.splice(targetIndex, 0, item)
}

const addTag = (groupIndex) => {
  const group = tagDialog.groups[groupIndex]
  group.tags.push({
    local_id: createLocalId('tag'),
    tag_name: String(group.newTagName || '').trim(),
    color: group.color || randomTagGroupColor(group.group_name)
  })
  group.newTagName = ''
  group.keyword = ''
}

const removeTag = (groupIndex, tagIndex) => {
  tagDialog.groups[groupIndex].tags.splice(tagIndex, 1)
}

const saveTagGroups = async () => {
  try {
    saving.value = true
    tagDialog.error = ''
    const response = await axios.put('/api/management/internal-standards/tag-groups', {
      user_id: currentUserId,
      tag_groups: tagDialog.groups.map((group) => ({
        id: group.id,
        group_name: group.group_name,
        color: group.color,
        is_filterable: group.is_filterable,
        tags: (group.tags || []).map((tag) => ({
          id: tag.id,
          tag_name: tag.tag_name
        }))
      }))
    })
    tagGroups.value = response.data?.tag_groups || []
    setMessage(response.data?.message || '标签群组已保存。', 'success')
    tagModal.value.close()
    tagDialog.visible = false
    await fetchAll()
  } catch (error) {
    tagDialog.error = error?.response?.data?.error || '标签群组保存失败。'
  } finally {
    saving.value = false
  }
}

const openStandardDialog = (item = null, step = 1) => {
  if (item && !item.is_active) return
  standardDialog.visible = true
  standardDialog.step = step
  standardDialog.error = ''
  nextTick(() => editor.value.showModal())
  standardDialog.form = item
    ? {
        id: item.id,
        internal_standard_id: item.internal_standard_id,
        content: item.content || '',
        is_active: Boolean(item.is_active),
        tag_ids: [...(item.custom_tag_ids || [])],
        external_links: (item.linked_externals || []).map((link) => ({
          external_standard_id: link.external_standard_id,
          external_inspection_table_id: link.external_inspection_table_id
        }))
      }
    : createEmptyStandardForm()
}

const createForExternal = (row) => {
  const target = externalStandards.value.find(item => item.external_standard_id === row.external_standard_id)
  if (!target || !row.is_active) {
    setMessage('无法选择该外部规范，请刷新后重试。', 'error')
    return
  }
  openStandardDialog()
  standardDialog.form.external_links.push({
    external_standard_id: row.external_standard_id,
    external_inspection_table_id: row.inspection_table_id
  })
}

const closeStandardDialog = () => {
  if (saving.value) return
  editor.value.close()
  standardDialog.visible = false
}

const isTagSelected = (tagId) => {
  return standardDialog.form.tag_ids.some((item) => String(item) === String(tagId))
}

const toggleTag = (tagId) => {
  const normalizedId = Number.parseInt(tagId, 10)
  if (!Number.isFinite(normalizedId)) return
  if (isTagSelected(normalizedId)) {
    standardDialog.form.tag_ids = standardDialog.form.tag_ids.filter((item) => String(item) !== String(normalizedId))
    return
  }
  standardDialog.form.tag_ids.push(normalizedId)
}

const saveStandard = async () => {
  if (saving.value) return
  if (!String(standardDialog.form.content || '').trim()) {
    standardDialog.error = '请填写内部规范内容。'
    standardDialog.step = 1
    return
  }
  if (!standardDialog.form.external_links.length) {
    standardDialog.error = '请至少绑定一个外部规范ID。'
    standardDialog.step = 2
    return
  }

  if (!standardDialog.form.is_active && !window.confirm('确认永久封存这条规范？封存后仅可查阅，不可编辑、删除或重新启用。')) return
  const payload = {
    user_id: currentUserId,
    content: standardDialog.form.content,
    is_active: standardDialog.form.is_active,
    external_links: standardDialog.form.external_links,
    tag_ids: standardDialog.form.tag_ids
  }

  try {
    saving.value = true
    standardDialog.error = ''
    const response = standardDialog.form.id
      ? await axios.put(`/api/management/internal-standards/${standardDialog.form.id}`, payload)
      : await axios.post('/api/management/internal-standards', payload)
    setMessage(response.data?.message || '内部规范已保存。', 'success')
    editor.value.close()
    standardDialog.visible = false
    await fetchAll()
  } catch (error) {
    standardDialog.error = error?.response?.data?.error || '保存内部规范失败。'
  } finally {
    saving.value = false
  }
}

const deleteStandard = async (item) => {
  if (!item?.id) return
  const confirmed = window.confirm(`确定删除内部规范【${item.internal_standard_id}】吗？相关外部规范挂载关系也会解除。`)
  if (!confirmed) return
  try {
    saving.value = true
    const response = await axios.delete(`/api/management/internal-standards/${item.id}`, {
      params: { user_id: currentUserId }
    })
    setMessage(response.data?.message || '内部规范已删除。', 'success')
    await fetchAll()
  } catch (error) {
    setMessage(error?.response?.data?.error || '删除内部规范失败。', 'error')
  } finally {
    saving.value = false
  }
}

const afterImport = async (message) => {
  clearFilters()
  await fetchAll()
  setMessage(message, 'success')
}

const exportBackup = async (format) => {
  try {
    loading.value = true
    await downloadStandardFile({
      url: '/api/management/internal-standards/export',
      params: { user_id: currentUserId, format, _ts: Date.now() }
    })
    setMessage(format === 'xlsx' ? 'Excel 已导出。按「填写说明」修改后，可通过「批量导入」预览变更。' : 'JSON 备份已导出。', 'success')
  } catch (error) {
    setMessage(error.message, 'error')
  } finally {
    loading.value = false
  }
}

const handleImportBackup = async (event) => {
  const file = event.target.files?.[0]
  if (!file) return
  const confirmed = window.confirm('导入备份会覆盖当前全部内部巡检规范、标签群组和挂载关系，确定继续吗？')
  if (!confirmed) {
    event.target.value = ''
    return
  }

  try {
    saving.value = true
    const formData = new FormData()
    formData.append('user_id', currentUserId)
    formData.append('file', file)
    const response = await axios.post('/api/management/internal-standards/import', formData)
    await fetchAll()
    setMessage(response.data?.message || '巡检规范库备份已导入。', 'success')
  } catch (error) {
    setMessage(error?.response?.data?.error || '导入备份失败。', 'error')
  } finally {
    saving.value = false
    if (importFileInput.value) importFileInput.value.value = ''
  }
}

const triggerImportBackup = () => {
  if (loading.value || saving.value) return
  importFileInput.value?.click()
}

onMounted(fetchAll)
onBeforeUnmount(() => window.clearTimeout(messageTimer))
</script>

<style scoped>
.manager {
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
.manager * { box-sizing: border-box; }
.panel, dialog {
  min-width: 0;
  border: 1px solid var(--edge);
  border-radius: 18px;
  background: #fff;
  overflow: hidden;
  box-shadow: 0 4px 16px #16395206;
}
h2, h3, h4, p { margin: 0; }
h2 { font-size: 22px; }
h3 { font-size: 17px; }
h4 { font-size: 16px; color: var(--teal); }
small, .source p, .identity p, .modal-head p, .field-config-help, .tag-group-meta-line {
  font-size: 13px;
  color: var(--muted);
  line-height: 1.65;
}
p { margin-top: 5px; }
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
button, input:not([type=checkbox]), select, textarea {
  font: inherit;
  min-width: 0;
  color: inherit;
  background: white;
  border: 1px solid #d0dfe7;
  border-radius: 10px;
  height: 40px;
  padding: 0 12px;
}
input[type=checkbox] { accent-color: var(--teal); }
button, select { cursor: pointer; }
button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-weight: 600;
  white-space: nowrap;
  transition: background .16s, border-color .16s;
}
button:hover:not(:disabled), select:hover { background: #f2faf9; border-color: #81b9b4; }
button:disabled { opacity: .5; cursor: default; }
:is(button, input, select, textarea):focus-visible { outline: 2px solid #168e88; outline-offset: 1px; }
.primary { background: var(--teal); border-color: var(--teal); color: white; }
.primary:hover:not(:disabled) { background: #075c58; }
.danger { color: #b63939; }
.danger:hover:not(:disabled) { background: #fff4ef; border-color: #fac4bf; }
header, .source, .tools, .toolbar, .row-head, .row-actions, .links, .chips, footer, .modal-head, .modal-actions,
.modal-actions > div, .tag-group-tools, .tag-group-title-block, .tag-group-card-head, .tag-config-toolbar, .field-row-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
header, .source, .row-head, footer, .modal-head, .modal-actions, .tag-group-card-head { justify-content: space-between; }
header, .modal-head {
  padding: 20px 22px;
  gap: 16px;
  background: radial-gradient(ellipse at top left, #d7f5ed, transparent 56%), linear-gradient(115deg, #f6fcfa, #eef6ff);
  border-bottom: 1px solid var(--edge);
}
.identity { display: flex; align-items: center; gap: 14px; }
.mark {
  display: grid;
  place-items: center;
  width: 50px;
  height: 50px;
  background: linear-gradient(135deg, #159c8c, #08565b);
  color: white;
  border-radius: 15px;
  box-shadow: 0 4px 10px #106e6826;
}
.mark svg { width: 28px; height: 28px; }
.badge, .links span {
  font-size: 12px;
  padding: 4px 9px;
  border-radius: 7px;
  color: var(--teal);
  background: var(--wash);
  font-weight: 600;
  margin-left: 5px;
  vertical-align: middle;
}
.badge.off { background: #edf1f5; color: var(--muted); }
.source { padding: 15px 22px; }
.source small { margin-left: 10px; }
.segments, .steps { display: flex; padding: 4px; gap: 4px; background: #edf4f8; border-radius: 12px; }
.segments button, .steps button { color: var(--muted); height: 34px; border: none; background: transparent; }
.segments [aria-pressed=true], .steps [aria-pressed=true] { background: white; color: var(--teal); box-shadow: 0 1px 5px #1b42521f; }
.notice, .dialog-message { background: var(--wash); color: var(--teal); padding: 12px 20px; }
.notice { position: fixed; top: 86px; left: 50%; transform: translateX(-50%); z-index: 1500; border-radius: 12px; box-shadow: 0 4px 24px #15324924; }
.error, .dialog-message { color: #a83333; background: #fff1ed; }
.catalog { scroll-margin-top: 12px; }
.toolbar { padding: 18px 22px; }
.toolbar h3 { margin-right: auto; }
.search { position: relative; min-width: 0; flex: 1 1 290px; max-width: 560px; }
.search svg { position: absolute; left: 13px; top: 11px; color: var(--muted); }
.search input[type=search] { width: 100%; padding-left: 40px; background: #f8fafc; }
.toolbar [aria-expanded=true], .accent, .focus, .chips [aria-pressed=true] { color: var(--teal); background: var(--wash); border-color: #9ad4cc; }
.filters { padding: 0 22px 18px; display: grid; gap: 14px; }
.id-filters, .tag-filters { display: grid; gap: 12px; align-items: start; grid-template-columns: repeat(auto-fit, minmax(min(205px,100%),1fr)); }
.id-filters { grid-template-columns: 1.45fr 1.45fr 1fr 1fr; }
.criterion { display: grid; gap: 6px; min-width: 0; color: #375571; font-size: 13px; font-weight: 600; }
.filters select { min-width: 0; height: 42px; width: 100%; padding: 0 9px; color: var(--ink); font-size: 14px; }
.tag-filters { border-top: 1px solid var(--edge); padding-top: 14px; }
.match-help, .active-filters { color: var(--muted); font-size: 12px; line-height: 1.6; margin: 0; }
.active-filters { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 0 16px 14px; }
.active-filters button { overflow-wrap: anywhere; height: auto; padding: 7px; color: var(--teal); background: var(--wash); }
@media (max-width: 1280px) { .id-filters { grid-template-columns: repeat(2,minmax(0,1fr)); } }
article, footer { padding: 18px 22px; border-top: 1px solid var(--edge); }
article:hover { background: #fbfdfd; }
.row-actions, .links, .chips { gap: 7px; }
.row-actions button, .chips button, .compact, footer select { height: 34px; font-size: 13px; padding: 0 11px; }
.content-text { margin: 9px 0; white-space: pre-wrap; font-size: 16px; line-height: 1.8; }
.chips span { background: #f3f7fa; border-radius: 6px; padding: 5px 8px; font-size: 12px; color: #415d75; }
i, .tag-group-color-dot, .tag-edit-color-mark { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--group-color); margin-right: 6px; }
.links { margin-top: 14px; font-size: 13px; color: var(--muted); }
.links strong { margin-right: 6px; }
.links button { height: auto; padding: 6px 10px; font-weight: 400; white-space: normal; flex-wrap: wrap; }
.links b { color: #275b8d; }
.links span { padding: 2px 5px; }
.empty, .empty-schema-card { padding: 32px 12px; text-align: center; color: var(--muted); }

dialog {
  color: var(--ink);
  width: min(1220px, 96vw);
  height: min(890px, 93dvh);
  max-width: 100%;
  max-height: 100%;
  padding: 0;
  box-shadow: 0 32px 110px #12274336;
}
dialog::backdrop { background: #0c203466; backdrop-filter: blur(3px); }
.dialog-inner { display: flex; flex-direction: column; height: 100%; }
.modal-head { flex-wrap: nowrap; padding-block: 16px; }
.modal-head > div { min-width: 0; }
.modal-head button { flex: none; width: 36px; height: 36px; font-size: 21px; }
.excerpt { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.steps { align-self: flex-start; margin: 10px 20px; flex: none; }
.modal-actions { padding: 14px 20px; flex: none; border-top: 1px solid var(--edge); }
.edit-fields, .field-config-list { flex: 1; overflow: auto; padding: 18px 22px; overscroll-behavior: contain; }
.edit-fields textarea { display: block; resize: vertical; line-height: 1.8; width: 100%; height: 180px; padding: 12px; margin: 10px 0; }
.edit-fields section { margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--edge); }
.edit-fields .chips { margin-top: 10px; }
.chips button { height: auto; padding-block: 7px; white-space: normal; }
.tag-modal { width: min(1080px, 96vw); }
.section-kicker { color: var(--teal); font-size: 12px; margin-bottom: 5px; }
.field-config-help { padding: 12px 20px 0; }
.tag-group-config-card { padding: 16px; border: 1px solid var(--edge); border-left: 4px solid var(--group-color); border-radius: 12px; margin-bottom: 14px; }
.tag-group-title-block { flex: 1 1 320px; }
.tag-group-title-block input, .tag-config-toolbar input { flex: 1; }
.tag-group-meta-line { margin: 12px 0; }
.tag-group-color-field { display: flex; align-items: center; gap: 6px; }
.tag-group-color-field input[type=color] { padding: 3px; width: 34px; height: 34px; }
.tag-config-list { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(200px,100%),1fr)); gap: 8px; padding-top: 12px; }
.tag-config-row { display: flex; align-items: center; background: #f5f8fb; padding: 4px 8px; border-radius: 9px; }
.tag-config-row input[type=text] { width: 100%; height: 32px; }
.tag-remove-icon-btn { flex: none; border: none; height: 28px; width: 28px; background: transparent; color: #ac3e35; font-size: 18px; }
@media (max-width: 768px) {
  header, .source, .toolbar, .filters, article, footer, .modal-head, .edit-fields, .field-config-list { padding: 14px; }
  h2 { font-size: 19px; }
  .mark { width: 42px; height: 42px; }
  .tools { display: grid; grid-template-columns: auto 1fr 1.3fr; width: 100%; gap: 7px; }
  .tools button { padding-inline: 7px; font-size: 13px; }
  .tools button:nth-last-child(2) { grid-column: span 2; }
  .segments, .steps { width: 100%; }
  .segments button, .steps button { flex: 1; }
  .source small { display: block; margin: 6px 0 0; }
  .catalog { scroll-margin-top: 72px; }
  .toolbar h3 { font-size: 15px; }
  .toolbar button { padding-inline: 8px; }
  .search { order: 1; flex-basis: 100%; max-width: none; }
  .filters { padding-top: 0; }
  .tag-filters { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .id-filters .criterion:has(.id-entry) { grid-column: 1/-1; }
  .row-actions { width: 100%; }
  .row-actions button { flex: 1; height: 38px; }
  .links button { justify-content: flex-start; text-align: left; }
  dialog, .tag-modal { width: 100%; height: 100dvh; border: none; border-radius: 0; }
  .steps { margin: 0; border-radius: 0; }
  .modal-actions { padding: 10px 10px max(10px, env(safe-area-inset-bottom)); gap: 6px; }
  .modal-actions button { font-size: 13px; padding-inline: 8px; }
  .tag-config-toolbar input[type=search] { flex-basis: 100%; }
  .field-config-help { display: none; }
  .notice { width: 90%; }
}
</style>
