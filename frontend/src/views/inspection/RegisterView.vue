<template>
  <div class="register-page" :data-mode="form.mode">
    <header class="panel masthead">
      <div class="line">
        <div>
          <div class="kicker">巡检系统</div>
          <h2>巡检登记</h2>
        </div>
        <div class="created">创建时间 <time>{{ createdTime }}</time></div>
      </div>
      <nav v-if="hasPermission" class="modes" aria-label="登记模式选择">
        <button v-for="mode in registrationModes" :key="mode.value" type="button"
          :data-mode="mode.value" :aria-pressed="form.mode === mode.value"
          :disabled="!registerDraftReady || submitting || photoProcessing" @click="switchRegistrationMode(mode.value)">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="mode.icon"/></svg>
          <span>{{ mode.label }}<small>{{ mode.hint }}</small></span>
          <svg v-if="form.mode === mode.value" class="check" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 5 5L20 7"/></svg>
        </button>
      </nav>
      <p v-else>当前账号无权进行巡检登记，请联系管理员。</p>
    </header>

    <form v-if="hasPermission" @submit.prevent="handleSubmit">
      <fieldset :disabled="!registerDraftReady || submitting">
        <section class="panel basics">
          <div ref="stationSelectRef" class="picker" @keydown.esc="stationDropdownVisible = false">
            <div class="line">
              <label for="register-station">站点名称</label>
              <span v-if="currentStation?.region" class="region">{{ currentStation.region }}</span>
              <button v-if="!isVideo" type="button" class="locate" :disabled="locating || !stations.length"
                @click="locateStation(true)">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/>
                  <path d="M12 1v3m0 16v3M1 12h3m16 0h3"/>
                </svg>
                {{ locating ? '定位中…' : '重新定位' }}
              </button>
            </div>
            <input id="register-station" v-model="stationSearch" placeholder="搜索站点名称、所属地或负责人"
              autocomplete="off" @focus="openStationDropdown" @input="handleStationInput" @keydown.enter.prevent />
            <div v-if="stationDropdownVisible" class="options">
              <button v-for="station in filteredStations" :key="station.id" type="button"
                :aria-pressed="form.stationId === station.id" @click="selectStation(station)">
                {{ station.station_name }} <small>{{ station.region }}</small>
              </button>
              <p v-if="!filteredStations.length">无匹配站点</p>
            </div>
            <p v-if="locationHint" role="status">{{ locationHint }}</p>
          </div>
          <div v-if="isInspection">
            <strong>检查结果</strong>
            <div role="group" aria-label="是否发现问题" class="choices">
              <button type="button" class="problem" :aria-pressed="normalizedHasIssue === 'yes'"
                :disabled="photoProcessing" @click="form.hasIssue = 'yes'">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2 21h20zM12 10v4m0 3v.1"/></svg>发现问题
              </button>
              <button type="button" class="normal" :aria-pressed="normalizedHasIssue === 'no'"
                :disabled="photoProcessing" @click="form.hasIssue = 'no'">
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>未发现问题
              </button>
            </div>
          </div>
          <div v-if="normalizedHasIssue === 'no' || normalizedHasIssue === 'highlight'" ref="tableSelectRef"
            class="picker" @keydown.esc="tableDropdownVisible = false">
            <label for="register-table">{{ isInspection ? activeMode.hint : '检查表' }}</label>
            <input id="register-table" v-model="tableSearch" placeholder="搜索并选择检查表" autocomplete="off"
              @focus="openTableDropdown" @input="handleTableInput" @keydown.enter.prevent />
            <div v-if="tableDropdownVisible" class="options">
              <button v-for="table in filteredInspectionTables" :key="table.id" type="button"
                :aria-pressed="form.inspectionTableId === String(table.id)" @click="selectInspectionTable(table)">
                {{ table.table_name }} <small>{{ table.description }}</small>
              </button>
              <p v-if="!filteredInspectionTables.length">无匹配检查表</p>
            </div>
          </div>
          <p v-if="form.mode === 'panorama'">选择站点后上传便利店全景照片，无需选择检查表。</p>
        </section>

        <div v-if="showIssueFields" class="workspace">
          <section class="panel details">
            <div class="line">
              <label for="register-description">{{ photoLabel || '实际问题' }}描述</label>
              <small>{{ form.description.length }} / 10000</small>
            </div>
            <textarea id="register-description" v-model="form.description" rows="4" maxlength="10000"
              :placeholder="photoLabel ? '请填写' + photoLabel + '描述' : '请描述具体位置、设备或人员，以及发现的异常情况。'"></textarea>
            <p v-if="form.mode === 'highlight'">亮点独立审核，不进入巡检记录和整改复核。</p>
            <template v-if="isInspection">
              <div class="line reference-title">
                <strong>规范引用方式</strong>
                <small>{{ activeMode.hint }} · {{ standardSourceModeLabel }}</small>
              </div>
              <div role="group" aria-label="规范引用方式" class="choices">
                <button type="button" class="manual" :aria-pressed="referenceMode === 'manual'" @click="setReferenceMode('manual')">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>人工引用规范
                </button>
                <button type="button" class="ai" :aria-pressed="referenceMode === 'ai'" @click="setReferenceMode('ai')">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m10 4 2.5 7 6.5 2-6.5 2-2.5 7-2.5-7L1 13l6.5-2zM19 2v6m-3-3h6"/></svg>AI引用规范
                </button>
              </div>
              <div v-if="standardLoadError" class="line error" role="alert">
                {{ standardLoadError }}
                <button type="button" class="retry" @click="reloadStandardCatalog">重新加载</button>
              </div>
              <template v-if="referenceMode === 'manual'">
                <div ref="standardSelectRef" class="picker manual-search" @keydown.esc="standardDropdownVisible = false">
                  <input v-model="standardSearch" aria-label="搜索并选择规范ID（可多选）" autocomplete="off"
                    placeholder="输入规范ID或内容，支持多选" @focus="openStandardDropdown" @input="handleStandardInput" @keydown.enter.prevent />
                  <div v-if="standardDropdownVisible" class="options standards">
                    <p v-if="standardsLoading">正在加载规范数据…</p>
                    <template v-else>
                      <button v-for="standard in filteredStandards" :key="getStandardIdentity(standard)" type="button"
                        :aria-pressed="isSelected(standard)" @click="selectStandard(standard)">
                        <span class="tick">{{ isSelected(standard) ? '✓' : '+' }}</span>
                        <RegisterStandardSummary :standard="standard" />
                      </button>
                      <p v-if="!filteredStandards.length">当前{{ activeMode.hint }}中无匹配规范</p>
                    </template>
                  </div>
                </div>
                <div class="line recommendation">
                  <small>检索可见的{{ isVideo ? '视频' : '现场' }}问题，排除已销毁记录，不调用 AI。</small>
                  <button type="button" class="history" :disabled="historyMatching || !form.description.trim()" @click="runHistoryStandardMatch">
                    {{ historyMatching ? '检索中…' : '查找相似规范' }}
                  </button>
                </div>
                <p v-if="historyMessage" role="status">{{ historyMessage }}</p>
                <aside v-if="unavailableMatches.length" class="past-references">
                  <strong>历史引用 · 仅供参考</strong>
                  <p>以下规范已停用或未关联当前可用规范，不能直接引用。</p>
                  <div v-for="match in unavailableMatches" :key="match.issue_id">
                    <b>{{ matchLabel(match) }} · 问题 #{{ match.issue_id }}</b>
                    <span>外部规范 ID：{{ standardNumber(match.external_id) || '未记录' }}</span>
                    <p>{{ match.description }}</p>
                  </div>
                </aside>
              </template>
              <template v-else>
                <div class="line recommendation">
                  <small>根据问题描述推荐规范，请核对后选择。</small>
                  <button type="button" class="match" :disabled="aiMatching || !form.description.trim()" @click="runAiStandardMatch">
                    {{ aiMatching ? 'AI匹配中…' : 'AI匹配规范' }}
                  </button>
                </div>
                <progress v-if="aiMatching" aria-label="正在匹配规范"></progress>
                <p v-else-if="aiReferenceMessage" role="status" :class="aiReferenceMessageType">{{ aiReferenceMessage }}</p>
                <p v-if="aiNoRelated">请补充描述后重新匹配，或切换到人工引用规范。</p>
              </template>
              <button v-for="candidate in referenceMode === 'ai' ? aiRecommendations : historyRecommendations"
                :key="getStandardIdentity(candidate)" type="button" class="candidate" :class="{ 'ai-candidate': candidate.relevance }"
                :aria-pressed="isSelected(candidate)"
                @click="referenceMode === 'ai' ? selectRecommendedStandard(candidate) : selectStandard(candidate)">
                <span class="line">
                  <template v-if="candidate.relevance">
                    <span class="relevance" :data-level="candidate.relevance.level">
                      <span v-if="candidate.relevance.level" class="relevance-meter" aria-hidden="true">
                        <span v-for="n in 3" :key="n" :class="{ filled: n <= candidate.relevance.level }"></span>
                      </span>
                      {{ candidate.relevance.label }}
                    </span>
                    <AiContentBadge
                      :generated="aiRecommendationsGenerated"
                      :ai-label="recommendationSource === 'ai_cache' ? 'AI历史推荐' : 'AI推荐'"
                      :fallback-label="recommendationSource === 'approved_history' ? '历史审核推荐' : '规则匹配'" compact />
                  </template>
                  <template v-else-if="candidate.match">
                    <span class="match-score">{{ matchLabel(candidate.match) }}</span>
                    <small>问题 #{{ candidate.match.issue_id }}</small>
                  </template>
                  <b v-if="candidate.relevance" class="candidate-action">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path :d="isSelected(candidate) ? 'm4 12 5 5L20 6' : 'M5 12h14M12 5v14'" />
                    </svg>
                    <span v-if="isSelected(candidate)">已选 · 移除</span>
                    <span v-else>添加<span class="action-object">此规范</span></span>
                  </b>
                  <b v-else>{{ isSelected(candidate) ? '已选 · 点击移除' : '+ 添加此规范' }}</b>
                </span>
                <span v-if="candidate.match" class="match-description">{{ candidate.match.description }}</span>
                <RegisterStandardSummary :standard="candidate" />
                <span v-if="candidate.reason" class="candidate-reason"><strong>匹配依据</strong>{{ candidate.reason }}</span>
              </button>
              <div class="selected">
                <div class="line">
                  <strong>已选规范 {{ selectedStandards.length }} 条</strong>
                  <button v-if="selectedStandards.length" type="button" class="remove" @click="clearSelectedStandard">清空选择</button>
                </div>
                <p v-if="!selectedStandards.length">可从搜索结果、历史候选或 AI 推荐中添加规范。</p>
                <p v-else>同一描述和照片将登记为 {{ expectedIssueCount }} 条独立问题。</p>
                <article v-for="standard in selectedStandards" :key="getStandardIdentity(standard)">
                  <div class="line">
                    <RegisterStandardSummary :standard="standard" />
                    <button type="button" class="remove" :aria-label="'移除规范 ' + standardCode(standard)" @click="selectStandard(standard)">移除</button>
                  </div>
                  <details>
                    <summary>查看规范详情{{ standard.internal_standard_id ? '（关联' + standard.linked_externals.length + '条外部规范）' : '' }}</summary>
                    <pre>{{ normalizeStandardDetailForRegister(standard.standard_detail_text || '') }}</pre>
                  </details>
                </article>
              </div>
            </template>
          </section>
          <section class="panel photos" :class="{ empty: !imageFile }">
            <div class="line">
              <strong>{{ photoLabel || '问题' }}照片</strong>
              <small v-if="imageFile" class="ready">已添加</small>
            </div>
            <InspectionPhotoUpload ref="issuePhotoUploadRef" v-model="imageFile" id-prefix="issue-photo"
              :label="(photoLabel || '问题') + '照片'" :active="hasPermission && showIssueFields"
              :disabled="submitting" @update:model-value="rememberIssuePhoto" @notify="showSubmitToast"
              @busy-change="photoProcessing = $event" />
          </section>
        </div>
        <footer class="panel">
          <div><strong>{{ activeMode.label }}</strong><span>{{ currentStation?.station_name || '尚未选择站点' }}</span></div>
          <button type="button" class="reset" :disabled="photoProcessing" @click="resetForm()">重置</button>
          <button type="submit" class="send" :disabled="submitting || photoProcessing">
            {{ submitting ? '提交中…' : photoProcessing ? '照片处理中…' : normalizedHasIssue === 'yes' && expectedIssueCount ? '提交登记（' + expectedIssueCount + '条问题）' : '提交登记' }}
          </button>
        </footer>
      </fieldset>
      <StationLocationReminder ref="stationLocationRef" :locator="stationLocator" />
    </form>
    <Teleport to="body">
      <div v-if="submitMessage" class="registration-toast" role="status" :class="submitMessageType">{{ submitMessage }}</div>
    </Teleport>
    <RegistrationDuplicateDialog v-if="duplicateWarning" :warning="duplicateWarning" @resolve="resolveDuplicateWarning" />
  </div>
</template>

<script setup>
import { standardNumber } from '../../utils/standardNumber.js'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import RegisterStandardSummary from '@/components/RegisterStandardSummary.vue'
import { getCandidateRelevance } from '@/utils/registerStandardPresentation'
import InspectionPhotoUpload from '@/components/InspectionPhotoUpload.vue'
import RegistrationDuplicateDialog from '@/components/RegistrationDuplicateDialog.vue'
import StationLocationReminder from '@/components/StationLocationReminder.vue'
import { createMobileStationLocator } from '@/utils/mobileStationLocation'
import { standardCode, isStandardSelected, toggleStandardId, buildRegistrationSelections, registrationIssueCount,
  registrationDefaults, isRegisterDraftEmpty,
  restoreStandardIds, isInspectionMode, registrationTables, registrationCatalog, registrationDraftMode } from '@/utils/registerStandardSelection'
import { createLatestRequest } from '@/utils/latestRequest'
import axios from 'axios'
import { useRoute } from 'vue-router'
import { pinyin } from 'pinyin-pro'
import AiContentBadge from '@/components/AiContentBadge.vue'
import {
  createLocalDraftManager,
  draftAssetToFile,
  fileToDraftAsset
} from '@/utils/localDraft'

const currentRole = localStorage.getItem('user_role') || ''
const route = useRoute()
const localPermissions = (() => {
  try {
    return JSON.parse(localStorage.getItem('permissions') || '{}')
  } catch {
    return {}
  }
})()
const hasPermission = currentRole === 'root' || Boolean(localPermissions.submit_inspections)
const stationSelectRef = ref(null)
const standardSelectRef = ref(null)
const tableSelectRef = ref(null)
const stationDropdownVisible = ref(false)
const standardDropdownVisible = ref(false)
const tableDropdownVisible = ref(false)
const stationSearch = ref('')
const standardSearch = ref('')
const tableSearch = ref('')
const standardSourceMode = ref('external')
const referenceMode = ref('manual')
const aiMatching = ref(false)
const aiRecommendations = ref([])
const aiRecommendationsGenerated = ref(false)
const recommendationSource = ref('')
const historyMatching = ref(false)
const historyRecommendations = ref([])
const unavailableMatches = ref([])
const matchLabel = match => match.exact ? '描述一致' : '相似度 ' + match.similarity + '%'
const historyMessage = ref('')
const historyRequests = createLatestRequest()
const aiRequests = createLatestRequest()
const aiReferenceMessage = ref('')
const aiReferenceMessageType = ref('info')
const aiNoRelated = ref(false)
const imageFile = ref(null)
const imageDraftAsset = ref(null)
const issuePhotoUploadRef = ref(null)
const photoProcessing = ref(false)
let imageDraftSequence = 0
const submitMessage = ref('')
const submitMessageType = ref('info')
let submitMessageTimer = null
const showSubmitToast = (message, type = 'info') => {
  if (submitMessageTimer) {
    clearTimeout(submitMessageTimer)
    submitMessageTimer = null
  }

  submitMessageType.value = type
  submitMessage.value = message

  submitMessageTimer = setTimeout(() => {
    submitMessage.value = ''
    submitMessageTimer = null
  }, 2200)
}
const createdTime = ref('')
const submitting = ref(false)
const stationLocationRef = ref(null)
const stationLocator = createMobileStationLocator()
const locating = ref(false)
const locationHint = ref('')
let stationRequest
let stationEdited = false
const mobileRegistration = () => window.matchMedia('(max-width: 768px)').matches
const stations = ref([])
const catalog = ref([])
const standardFields = ref([])
const standardsLoading = ref(false)
const standardLoadError = ref('')
const inspectionTables = ref([])
const STANDARD_SEARCH_RESULT_LIMIT = 80
const LAST_REGISTER_STATION_KEY = 'inspection_register_last_station'
const mobileStationKey = `${LAST_REGISTER_STATION_KEY}:${localStorage.getItem('user_id') || 'anonymous'}`
const REGISTER_DRAFT_SCOPE = 'inspection-register'
let registerDraftManager = null
const registerDraftReady = ref(false)
let preferences = {}
let pendingSave = Promise.resolve()
let restoringRegisterDraft = false

const form = ref({
  mode: 'offline',
  stationId: '',
  hasIssue: 'yes',
  inspectionTableId: '',
  standardIds: [],
  description: ''
})

const buildRegisterDraftData = () => ({
  form: { ...form.value },
  stationSearch: stationSearch.value,
  standardSearch: standardSearch.value,
  tableSearch: tableSearch.value,
  referenceMode: referenceMode.value,
  standardSourceMode: standardSourceMode.value,
  image: imageDraftAsset.value
})

const buildRegisterDraftFallbackData = (data) => ({
  ...data,
  image: null
})

registerDraftManager = createLocalDraftManager(REGISTER_DRAFT_SCOPE, {
  collect: buildRegisterDraftData,
  collectFallback: buildRegisterDraftFallbackData,
  isEmpty: isRegisterDraftEmpty,
  onFallback: () => showSubmitToast('草稿文字已自动保存，图片较大需重新选择。', 'info')
})

const handleRegisterBeforeUnload = () => {
  if (registerDraftReady.value) registerDraftManager?.flush()
}

const normalizeSearchToken = (value) => {
  return String(value || '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{Letter}\p{Number}]+/gu, '')
}

const toPinyinText = (value, options = {}) => {
  const text = String(value || '').trim()
  if (!text) return ''
  try {
    return pinyin(text, {
      toneType: 'none',
      nonZh: 'consecutive',
      ...options
    })
  } catch {
    return ''
  }
}

const buildSearchVariants = (value) => {
  const source = String(value || '').trim()
  if (!source) return []

  const fullPinyin = toPinyinText(source)
  const firstLetters = toPinyinText(source, { pattern: 'first' })

  return [
    source,
    fullPinyin,
    firstLetters
  ].map(normalizeSearchToken).filter(Boolean)
}

const matchesSmartSearch = (values, keyword) => {
  const needle = normalizeSearchToken(keyword)
  if (!needle) return true

  return values.some((value) => {
    const variants = buildSearchVariants(value)
    return variants.some((variant) => variant.includes(needle))
  })
}

const STANDARD_SEARCH_EXCLUDED_KEYS = new Set([
  'id',
  'inspection_table_id',
  'created_at',
  'updated_at',
  'standard_detail_text'
])

const getStandardSearchValues = (item = {}) => {
  if (item?.internal_standard_id) {
    const fieldValues = Object.values(item.field_values || {})
    const tagValues = (item.tags || []).flatMap((tag) => [tag.group_name, tag.tag_name])
    const linkedValues = (item.linked_externals || []).flatMap((link) => [
      standardNumber(link.external_standard_id),
      link.inspection_table_name,
      link.standard_detail_text
    ])
    return [
      item.internal_standard_id,
      item.standard_id,
      item.content,
      item.standard_detail_text,
      item.inspection_table_name,
      ...fieldValues,
      ...tagValues,
      ...linkedValues
    ].filter((value) => value !== null && value !== undefined)
  }

  return Object.entries({ ...item, standard_id: standardNumber(item.standard_id) })
    .filter(([key, value]) => !STANDARD_SEARCH_EXCLUDED_KEYS.has(key) && value !== null && value !== undefined)
    .map(([, value]) => value)
}

const normalizeExactNumericText = (value) => {
  return String(value ?? '').normalize('NFKC').trim()
}

const isNumericStandardKeyword = (value) => {
  return /^\d+$/.test(normalizeExactNumericText(value))
}

const standardSequenceFieldKeys = computed(() => {
  return standardFields.value
    .filter((field) => String(field?.field_label || '').trim().includes('序号'))
    .map((field) => field.field_key)
    .filter(Boolean)
})

const matchesNumericStandardSearch = (item, keyword) => {
  const needle = normalizeExactNumericText(keyword)
  if (!needle) return true
  if (normalizeExactNumericText(item?.standard_id) === needle) return true
  if (normalizeExactNumericText(item?.internal_standard_id) === needle) return true
  if (normalizeExactNumericText(item?.external_standard_id) === needle) return true
  if ((item?.linked_externals || []).some((link) => normalizeExactNumericText(link.external_standard_id) === needle)) return true
  const sequenceDetailMatched = normalizeStandardDetailForRegister(item?.standard_detail_text || '')
    .split('\n')
    .some((line) => {
      const separatorIndex = line.indexOf('：')
      if (separatorIndex < 0) return false
      const label = line.slice(0, separatorIndex).trim()
      const value = line.slice(separatorIndex + 1).trim()
      return label.includes('序号') && normalizeExactNumericText(value) === needle
    })
  if (sequenceDetailMatched) return true
  return standardSequenceFieldKeys.value.some((fieldKey) => {
    return normalizeExactNumericText(item?.[fieldKey] ?? item?.field_values?.[fieldKey]) === needle
  })
}

const isInspection = computed(() => isInspectionMode(form.value.mode))
const currentTables = computed(() => registrationTables(inspectionTables.value, form.value.mode))
const standards = computed(() => registrationCatalog(catalog.value, inspectionTables.value, form.value.mode))
const standardIndex = computed(() => new Map(standards.value.map(item => [standardCode(item), item])))
const selectedStandards = computed(() => form.value.standardIds.map(id => standardIndex.value.get(id)).filter(Boolean))
const scopedCandidates = items => (items || []).flatMap(item => {
  const current = standardIndex.value.get(standardCode(item))
  return current ? [{ ...current, reason: item.reason, confidence: item.confidence, match: item.match }] : []
})
const isSelected = standard => isStandardSelected(form.value.standardIds, standard)
const expectedIssueCount = computed(() => registrationIssueCount(selectedStandards.value))

const registrationModes = [
  { value: 'offline', label: '现场巡检登记', hint: '线下检查表', icon: 'M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0' },
  { value: 'online', label: '视频巡检登记', hint: '线上检查表', icon: 'M3 4h18v13H3zM9 21h6m-3-4v4M10 8l5 2.5-5 2.5z' },
  { value: 'highlight', label: '亮点登记', hint: '记录优秀做法', icon: 'm12 2 3 6.4 7 .9-5.1 5 .9 7-5.8-3.4-5.8 3.4.9-7-5.1-5 7-.9z' },
  { value: 'panorama', label: '便利店全景登记', hint: '上传门店全景', icon: 'M3 5q9 3 18 0v14q-9-3-18 0zM3 16l5-5 4 4 3-2 6 5M15 10h.1' }
]
const activeMode = computed(() => registrationModes.find(m => m.value === form.value.mode))
const isVideo = computed(() => form.value.mode === 'online')
const currentStation = computed(() => stations.value.find(s => String(s.id) === String(form.value.stationId)))
const photoLabel = computed(() => form.value.mode === 'panorama' ? '便利店全景' : form.value.mode === 'highlight' ? '亮点' : '')
const normalizedHasIssue = computed(() => {
  if (!isInspection.value) return form.value.mode
  return String(form.value.hasIssue || 'yes').trim().toLowerCase()
})

const standardSourceModeLabel = computed(() => standardSourceMode.value === 'external' ? '外部规范库' : '内部规范库')

const showIssueFields = computed(() => normalizedHasIssue.value !== 'no')

const normalizeStandardDetailForRegister = (value) => {
  const lines = String(value || '')
    .replace(/\\n/g, '\n')
    .split('\n')
    .map((line) => String(line || '').trim())
    .filter(Boolean)

  const result = []

  lines.forEach((line) => {
    const separatorIndex = line.indexOf('：')
    const possibleLabel = separatorIndex > -1 ? line.slice(0, separatorIndex).trim() : ''

    if (separatorIndex > -1 && possibleLabel) {
      result.push(line)
      return
    }

    if (result.length === 0) {
      result.push(line)
      return
    }

    result[result.length - 1] = `${result[result.length - 1]} ${line}`.replace(/\s+/g, ' ').trim()
  })

  return result.join('\n')
}

const filteredStations = computed(() => {
  if (form.value.stationId) return stations.value
  return stations.value.filter((item) => {
    return matchesSmartSearch([item.station_name, item.region, item.station_usernames], stationSearch.value)
  })
})

const filteredInspectionTables = computed(() => {
  if (form.value.inspectionTableId) return currentTables.value
  return currentTables.value.filter((item) => {
    return matchesSmartSearch([item.table_name, item.description], tableSearch.value)
  })
})

const filteredStandards = computed(() => {
  if (isNumericStandardKeyword(standardSearch.value)) {
    return standards.value.filter((item) => {
      return matchesNumericStandardSearch(item, standardSearch.value)
    }).slice(0, STANDARD_SEARCH_RESULT_LIMIT)
  }

  return standards.value.filter((item) => {
    return matchesSmartSearch(getStandardSearchValues(item), standardSearch.value)
  }).slice(0, STANDARD_SEARCH_RESULT_LIMIT)
})

const getStandardIdentity = (item) => {
  if (item?.internal_standard_id) return `internal:${item.internal_standard_id}`
  return `${item?.inspection_table_id || 'unknown'}:${item?.standard_id || ''}`
}

const buildInternalStandardDetailText = (item, fields = standardFields.value) => {
  if (!fields.length) return item?.content || ''
  const lines = fields.map((field) => {
    const value = String(item?.field_values?.[field.field_key] || '').trim() || '-'
    return `${field.field_label}：${value}`
  })
  return lines.filter(Boolean).join('\n') || item?.content || ''
}

const formatCurrentTime = () => {
  const now = new Date()
  const year = now.getFullYear()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  const hours = String(now.getHours()).padStart(2, '0')
  const minutes = String(now.getMinutes()).padStart(2, '0')
  const seconds = String(now.getSeconds()).padStart(2, '0')
  return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`
}


const fetchStations = async () => {
  const response = await axios.get('/api/stations')
  stations.value = response.data || []
}

const fetchInspectionTables = async () => {
  const response = await axios.get('/api/inspection-tables')
  inspectionTables.value = response.data || []
}

const fetchStandardSourceMode = async () => {
  const response = await axios.get('/api/inspection-standard-usage-mode', {
    params: { _ts: Date.now() }
  })
  standardSourceMode.value = response.data?.usage_mode?.mode === 'external' ? 'external' : 'internal'
  if (!registerDraftReady.value) preferences = response.data?.preferences || {}
  return response.data?.usage_mode || null
}

const fetchStandards = async () => {
  if (standardSourceMode.value === 'external') {
    const response = await axios.get('/api/external-standards', {
      params: { _ts: Date.now(), active_only: '1' }
    })
    standardFields.value = []
    catalog.value = (response.data?.items || []).map((item) => ({
      ...item,
      standard_id: String(item.standard_id || item.external_standard_id || ''),
      external_standard_id: item.external_standard_id || item.standard_id,
      inspection_table_id: String(item.inspection_table_id || ''),
      inspection_table_name: item.inspection_table_name || '未命名检查表',
      standard_detail_text: item.standard_detail_text || '',
      register_display_text: item.register_display_text || ''
    }))
    return
  }

  const response = await axios.get('/api/inspection-internal-standards', {
    params: { _ts: Date.now(), active_only: '1' }
  })
  const fields = response.data?.fields || []
  standardFields.value = fields
  catalog.value = (response.data?.items || []).map((item) => {
    const detailText = buildInternalStandardDetailText(item, fields)
    return {
      ...item,
      standard_id: item.internal_standard_id,
      internal_standard_id: item.internal_standard_id,
      standard_detail_text: detailText,
      register_display_text: item.register_display_text || '',
      inspection_table_id: ''
    }
  })
}

const getRequestErrorMessage = (error, fallback) => {
  return error?.response?.data?.error || error?.response?.data?.message || error?.message || fallback
}

const loadStandardCatalog = async () => {
  standardsLoading.value = true
  standardLoadError.value = ''

  try {
    try {
      await fetchStandardSourceMode()
    } catch {
      // The external catalog remains usable when the mode setting is temporarily unavailable.
      standardSourceMode.value = 'external'
    }

    await fetchStandards()
    if (!catalog.value.length) {
      standardLoadError.value = `当前${standardSourceModeLabel.value}暂无可用规范，请联系管理员检查规范数据。`
    }
  } catch (error) {
    catalog.value = []
    standardFields.value = []
    standardLoadError.value = getRequestErrorMessage(error, '规范数据加载失败，请稍后重试。')
  } finally {
    standardsLoading.value = false
  }
}

const reloadStandardCatalog = async () => {
  await loadStandardCatalog()
  if (standards.value.length) {
    standardDropdownVisible.value = true
  }
}

const openStationDropdown = (event) => {
  stationEdited = true
  cancelStationMatch()
  if (form.value.stationId) event.target.select()
  stationDropdownVisible.value = true
}

const openStandardDropdown = async () => {
  standardDropdownVisible.value = true
  if (!standardsLoading.value && (!catalog.value.length || standardLoadError.value)) {
    await reloadStandardCatalog()
  }
}

const openTableDropdown = (event) => {
  if (form.value.inspectionTableId) event.target.select()
  tableDropdownVisible.value = true
}

const handleStationInput = () => {
  stationEdited = true
  cancelStationMatch()
  form.value.stationId = ''
  stationDropdownVisible.value = true
}

const handleStandardInput = () => {
  standardDropdownVisible.value = true
}

const handleTableInput = () => {
  form.value.inspectionTableId = ''
  tableDropdownVisible.value = true
}

const clearAiReferenceState = () => {
  recommendationSource.value = ''
  aiRecommendations.value = []
  aiRecommendationsGenerated.value = false
  aiReferenceMessage.value = ''
  aiReferenceMessageType.value = 'info'
  aiNoRelated.value = false
}

const clearSelectedStandard = () => {
  form.value.standardIds = []
  standardSearch.value = ''
  standardDropdownVisible.value = false
}

// Only button clicks change account preferences. Serialize writes so rapid taps stay in order.
function rememberChoice(key, value) {
  if (preferences[key] === value) return
  preferences[key] = value
  pendingSave = pendingSave.then(() => axios.patch('/api/inspection-register/preferences', { [key]: value }))
    .catch(() => {
      if (preferences[key] !== value) return
      delete preferences[key]
      showSubmitToast('本次选择已生效，但未能保存到账号。请重试。', 'error')
    })
}

function switchRegistrationMode(mode) {
  if (submitting.value) return
  rememberChoice('registration_mode', mode)
  if (mode === form.value.mode) return
  clearSelectedStandard()
  form.value.inspectionTableId = ''
  tableSearch.value = ''
  tableDropdownVisible.value = false
  if (mode === 'online') cancelStationMatch()
  form.value.mode = mode
}

const setReferenceMode = (mode) => {
  const nextMode = mode === 'ai' ? 'ai' : 'manual'
  rememberChoice('reference_mode', nextMode)
  if (referenceMode.value === nextMode) return
  referenceMode.value = nextMode
  clearAiReferenceState()
}

watch(
  normalizedHasIssue,
  (hasIssueValue, previousValue) => {
    if (restoringRegisterDraft) return
    if (previousValue === 'highlight' || previousValue === 'panorama') {
      form.value.description = ''
      clearImage()
    }
    clearSelectedStandard()
    // The schedule shortcut preselects a checklist before the inspector chooses a result.
    if (hasIssueValue !== 'no' || previousValue !== 'yes') {
      form.value.inspectionTableId = ''
      tableSearch.value = ''
    }
    tableDropdownVisible.value = false
    clearAiReferenceState()
    if (hasIssueValue !== 'yes') {
      form.value.description = hasIssueValue === 'panorama' ? '便利店全景' : ''
      clearImage()
    }
  },
  { flush: 'sync' }
)

function setStation(station) {
  stationSearch.value = station.station_name
  form.value.stationId = station.id
  stationDropdownVisible.value = false
  try {
    const key = mobileRegistration() ? mobileStationKey : LAST_REGISTER_STATION_KEY
    localStorage.setItem(key, JSON.stringify({ id: station.id, station_name: station.station_name }))
  } catch { /* Selection still works when storage is disabled. */ }
}

const selectStation = (station) => {
  stationEdited = true
  cancelStationMatch()
  setStation(station)
}

const selectStandard = async (standard) => {
  if (submitting.value || !standardIndex.value.has(standardCode(standard))) return
  try {
    form.value.standardIds = toggleStandardId(form.value.standardIds, standard)
  } catch (error) {
    showSubmitToast(error.message, 'error')
  }
}

const selectRecommendedStandard = async (candidate) => {
  const standard = standards.value.find((item) => {
    return String(item.standard_id) === String(candidate.standard_id)
  }) || candidate
  await selectStandard({
    ...standard,
    confidence: candidate.confidence,
    reason: candidate.reason
  })
  aiReferenceMessage.value = `当前已选 ${selectedStandards.value.length} 条规范，可继续添加其他候选，提交时分别登记问题。`
  aiReferenceMessageType.value = 'success'
}

const selectInspectionTable = (table) => {
  tableSearch.value = table.table_name
  form.value.inspectionTableId = String(table.id)
  tableDropdownVisible.value = false
}

const runHistoryStandardMatch = async () => {
  const description = String(form.value.description || '').trim()
  if (!description || normalizedHasIssue.value !== 'yes' || referenceMode.value !== 'manual') return
  const ticket = historyRequests.start()
  historyMatching.value = true
  historyRecommendations.value = []
  unavailableMatches.value = []
  historyMessage.value = '正在检索相似问题…'
  try {
    const response = await axios.post('/api/inspection-standards/history-recommend', {
      description, checklist_mode: form.value.mode
    }, { signal: ticket.signal })
    if (!ticket.isCurrent()) return
    historyRecommendations.value = scopedCandidates(response.data?.items)
    unavailableMatches.value = response.data?.unavailable || []
    historyMessage.value = response.data?.message || '暂无相似规范，可继续手动搜索。'
  } catch (error) {
    if (!ticket.isCurrent()) return
    historyMessage.value = getRequestErrorMessage(error, '历史检索暂不可用，请继续手动搜索规范。')
  } finally {
    if (ticket.isCurrent()) historyMatching.value = false
  }
}

const runAiStandardMatch = async () => {
  const description = String(form.value.description || '').trim()
  if (description.length < 4) {
    aiReferenceMessage.value = '请先填写更具体的实际问题描述。'
    aiReferenceMessageType.value = 'error'
    return
  }

  clearAiReferenceState()
  const ticket = aiRequests.start()

  try {
    aiMatching.value = true
    const response = await axios.post('/api/inspection-standards/ai-recommend', {
      description,
      checklist_mode: form.value.mode,
      standard_source_mode: standardSourceMode.value
    }, { signal: ticket.signal })
    if (!ticket.isCurrent()) return
    aiRecommendations.value = scopedCandidates(response.data?.items).map(candidate => ({
      ...candidate, relevance: getCandidateRelevance(candidate.confidence),
    }))
    aiRecommendationsGenerated.value = Boolean(response.data?.ai_generated)
    recommendationSource.value = response.data?.recommendation_source || ''
    aiNoRelated.value = Boolean(response.data?.no_related) || !aiRecommendations.value.length

    if (aiNoRelated.value) {
      aiReferenceMessage.value = response.data?.summary || 'AI未找到明确相关规范。'
      aiReferenceMessageType.value = response.data?.ai_generated ? 'warning' : 'error'
      return
    }

    aiReferenceMessage.value = ['approved_history', 'ai_cache'].includes(recommendationSource.value)
      ? response.data.message
      : response.data?.ai_generated
      ? `AI已从${standardSourceModeLabel.value}推荐候选规范，请核对后选择。`
      : `${response.data?.message || 'AI暂不可用，已使用本地规则匹配。'}请人工确认候选规范。`
    aiReferenceMessageType.value = response.data?.ai_generated || recommendationSource.value === 'approved_history' ? 'success' : 'warning'
  } catch (error) {
    if (!ticket.isCurrent()) return
    aiRecommendations.value = []
    aiRecommendationsGenerated.value = false
    aiNoRelated.value = true
    aiReferenceMessage.value = error?.response?.data?.error || 'AI匹配失败，请稍后重试或改用人工引用。'
    aiReferenceMessageType.value = 'error'
  } finally {
    if (ticket.isCurrent()) aiMatching.value = false
  }
}

function cancelStationMatch() {
  stationRequest?.abort()
  stationRequest = null
  locating.value = false
  locationHint.value = ''
}

async function locateStation(retry = false) {
  if (!mobileRegistration() || !stations.value.length || !stationLocationRef.value) return
  cancelStationMatch()
  const request = new AbortController()
  stationRequest = request
  locating.value = true
  stationDropdownVisible.value = false
  const { match, reason = '定位未匹配本站点清单' } = await stationLocator.findNearest(request.signal, retry)
  if (request.signal.aborted) return
  stationRequest = null
  locating.value = false
  if (submitting.value || !mobileRegistration()) return
  const station = match && stations.value.find(item => String(item.id) === String(match.station.id))
  if (!station) {
    const fallback = form.value.stationId ? '已保留所选站点' : restoreLastStation() ? '已沿用上次站点，请核对' : '请手动选择站点'
    locationHint.value = `${reason}，${fallback}。`
    return
  }
  setStation(station)
  locationHint.value = `已按定位选择，距离约 ${Math.round(match.distance)} 米`
}

function restoreLastStation() {
  try {
    const raw = mobileRegistration() && localStorage.getItem(mobileStationKey)
    const remembered = JSON.parse(raw || localStorage.getItem(LAST_REGISTER_STATION_KEY))
    const station = stations.value.find(item => String(item.id) === String(remembered?.id || ''))
    if (!station) return false
    setStation(station)
    return true
  } catch { return false }
}

const applyDefaultStation = () => {
  if (mobileRegistration() && !isVideo.value) locateStation()
  else restoreLastStation()
}

const restoreRegisterDraft = async () => {
  const draft = registerDraftManager?.load()?.data
  if (!draft || isRegisterDraftEmpty(draft)) return false

  restoringRegisterDraft = true
  try { await registerDraftManager.pause(async () => {
    const draftForm = draft.form || {}
    const mode = registrationDraftMode(draftForm, inspectionTables.value, catalog.value)
    const table = registrationTables(inspectionTables.value, mode).find(t => String(t.id) === String(draftForm.inspectionTableId))
    const scoped = registrationCatalog(catalog.value, inspectionTables.value, mode)
    form.value = {
      mode,
      stationId: draftForm.stationId || '',
      hasIssue: draftForm.hasIssue === 'no' ? 'no' : 'yes',
      inspectionTableId: String(table?.id || ''),
      standardIds: restoreStandardIds(draftForm, scoped),
      description: draftForm.description || ''
    }
    stationSearch.value = draft.stationSearch || stations.value.find((item) => {
      return String(item.id) === String(form.value.stationId)
    })?.station_name || ''
    tableSearch.value = table?.table_name || ''
    referenceMode.value = draft.referenceMode === 'ai' ? 'ai' : 'manual'
    standardSearch.value = draft.standardSearch || ''

    if (isInspection.value && form.value.hasIssue === 'yes' && draft.standardSourceMode && draft.standardSourceMode !== standardSourceMode.value) {
      clearSelectedStandard()
    }

    if (draft.image?.data_url) {
      try {
        const restoredFile = await draftAssetToFile(draft.image)
        if (restoredFile) {
          imageFile.value = restoredFile
          imageDraftAsset.value = draft.image
        }
      } catch {
        imageDraftAsset.value = null
        showSubmitToast('已恢复文字草稿，图片需要重新选择。', 'info')
      }
    }
  })

  } finally { restoringRegisterDraft = false }
  const originalCount = draft.form?.standardIds?.length || (draft.form?.standardId ? 1 : 0)
  if (form.value.standardIds.length < originalCount) {
    showSubmitToast('草稿已恢复。已移除不适用的规范，请核对登记模式和已选规范。', 'info')
  } else {
    showSubmitToast('已恢复上次未提交的登记草稿。', 'success')
  }
  return true
}


const rememberIssuePhoto = async (file) => {
  const sequence = ++imageDraftSequence
  imageDraftAsset.value = null
  if (file) {
    try {
      const asset = await fileToDraftAsset(file)
      if (sequence !== imageDraftSequence || imageFile.value !== file) return
      imageDraftAsset.value = asset
    } catch {
      if (sequence !== imageDraftSequence) return
      showSubmitToast('图片已选择，草稿只会保存文字内容。', 'info')
    }
  }
  registerDraftManager?.scheduleSave()
}

const clearImage = () => {
  imageDraftSequence++
  issuePhotoUploadRef.value?.clear()
  imageFile.value = null
  imageDraftAsset.value = null
  photoProcessing.value = false
  registerDraftManager?.scheduleSave()
}

const resetForm = (preserveMessage = false, useDefaultStation = true) => {
  cancelStationMatch()
  stationEdited = false
  form.value = {
    mode: form.value.mode,
    stationId: '',
    hasIssue: 'yes',
    inspectionTableId: '',
    standardIds: [],
    description: form.value.mode === 'panorama' ? '便利店全景' : ''
  }
  stationSearch.value = ''
  standardSearch.value = ''
  tableSearch.value = ''
  stationDropdownVisible.value = false
  standardDropdownVisible.value = false
  tableDropdownVisible.value = false
  clearAiReferenceState()
  if (!preserveMessage) {
    submitMessage.value = ''
    submitMessageType.value = 'info'
  }
  clearImage()
  if (useDefaultStation) applyDefaultStation()
  createdTime.value = formatCurrentTime()
  registerDraftManager?.clear()
}

const duplicateWarning = ref(null)
let duplicateResolver = null
const resolveDuplicateWarning = (confirmed) => {
  duplicateResolver?.(confirmed)
  duplicateResolver = null
  duplicateWarning.value = null
}
const confirmDuplicateRegistration = (warning) => new Promise((resolve) => {
  duplicateResolver = resolve
  duplicateWarning.value = warning
})

const handleSubmit = async () => {
  if (submitting.value || photoProcessing.value) return
  const hasIssueValue = normalizedHasIssue.value

  if (!form.value.stationId) {
    showSubmitToast('请选择站点名称。', 'error')
    return
  }

  if (hasIssueValue === 'yes' && !selectedStandards.value.length) {
    showSubmitToast(referenceMode.value === 'ai'
      ? '请先通过AI匹配并确认至少一条规范，或改用人工引用规范。'
      : '请先搜索并选择规范ID，系统会自动带出检查表。', 'error')
    return
  }

  if (hasIssueValue === 'yes' && selectedStandards.value.some(standard => !standard.internal_standard_id && !standard.inspection_table_id)) {
    showSubmitToast('所选规范缺少检查表信息，请重新选择规范。', 'error')
    return
  }

  if (['no', 'highlight'].includes(hasIssueValue) && !form.value.inspectionTableId) {
    showSubmitToast('请选择检查表。', 'error')
    return
  }

  if (hasIssueValue !== 'no' && !form.value.description.trim()) {
    showSubmitToast(photoLabel.value ? '请填写' + photoLabel.value + '描述。' : '请填写实际问题描述。', 'error')
    return
  }

  if (hasIssueValue !== 'no' && !imageFile.value) {
    showSubmitToast(photoLabel.value ? '请上传' + photoLabel.value + '照片。' : '请上传问题照片。', 'error')
    return
  }

  const inspectorId = localStorage.getItem('user_id') || ''
  if (!inspectorId) {
    showSubmitToast('当前登录信息缺失，请重新登录。', 'error')
    return
  }

  try {
    const registrationSelections = buildRegistrationSelections(selectedStandards.value)
    submitting.value = true
    if (submitMessageTimer) {
      clearTimeout(submitMessageTimer)
      submitMessageTimer = null
    }
    submitMessage.value = ''

    if (form.value.mode !== 'online') {
      if (!await stationLocationRef.value.confirm(stations.value.find(item => String(item.id) === String(form.value.stationId)))) return
    }

    const formData = new FormData()
    formData.append('inspector_id', inspectorId)
    formData.append('station_id', String(form.value.stationId))
    formData.append('has_issue', hasIssueValue)
    if (hasIssueValue === 'yes' || hasIssueValue === 'no') formData.append('checklist_mode', form.value.mode)

    if (hasIssueValue === 'yes') {
      formData.append('standards', JSON.stringify(registrationSelections))
      formData.append('description', form.value.description)
      formData.append('photo', imageFile.value)
    } else if (hasIssueValue !== 'panorama') {
      formData.append('inspection_table_id', String(form.value.inspectionTableId))
    }

    if (hasIssueValue === 'highlight' || hasIssueValue === 'panorama') {
      formData.append('description', form.value.description)
      formData.append('photo', imageFile.value)
    }
    const endpoint = hasIssueValue === 'panorama' ? '/api/store-panoramas' : hasIssueValue === 'highlight' ? '/api/highlights' : '/api/inspection-register'
    let response
    while (!response) {
      try {
        response = await axios.post(endpoint, formData)
      } catch (error) {
        const warning = error?.response?.data
        if (error?.response?.status !== 409 || warning?.code !== 'duplicate_registration') throw error
        if (!await confirmDuplicateRegistration(warning)) return
        formData.set('duplicate_confirmation', warning.confirmation_token)
      }
    }
    resetForm(true)
    if (endpoint === '/api/inspection-register') window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
    showSubmitToast(response.data.message || '提交成功。', 'success')
  } catch (error) {
    showSubmitToast(error?.response?.data?.error || '提交失败，请稍后重试。', 'error')
  } finally {
    submitting.value = false
  }
}

const handleClickOutside = (event) => {
  if (stationSelectRef.value && !stationSelectRef.value.contains(event.target)) {
    stationDropdownVisible.value = false
  }
  if (standardSelectRef.value && !standardSelectRef.value.contains(event.target)) {
    standardDropdownVisible.value = false
  }
  if (tableSelectRef.value && !tableSelectRef.value.contains(event.target)) {
    tableDropdownVisible.value = false
  }
}


watch(
  [() => form.value.standardIds, () => form.value.inspectionTableId],
  () => {
    if (submitMessageType.value !== 'success') {
      submitMessage.value = ''
      submitMessageType.value = 'info'
    }
  }
)

watch(
  [() => form.value.description, referenceMode, normalizedHasIssue, standardSourceMode, () => form.value.mode],
  ([description], [previousDescription]) => {
    historyRequests.cancel()
    aiRequests.cancel()
    historyMatching.value = false
    aiMatching.value = false
    historyRecommendations.value = []
    unavailableMatches.value = []
    historyMessage.value = ''
    if (!restoringRegisterDraft && referenceMode.value === 'ai' && description !== previousDescription && selectedStandards.value.length) {
      showSubmitToast('描述已修改，请确认已选规范仍适用；可重新匹配并调整选择。', 'info')
    }
    clearAiReferenceState()
  },
  { flush: 'sync' }
)

watch(
  [form, stationSearch, standardSearch, tableSearch, referenceMode, imageDraftAsset],
  () => {
    if (!registerDraftReady.value) return
    registerDraftManager?.scheduleSave()
  },
  { deep: true }
)

async function applyScheduleTask() {
  if (!route.query.schedule_task || !registerDraftReady.value) return
  const station = stations.value.find(item => String(item.id) === String(route.query.station_id))
  const table = inspectionTables.value.find(item => String(item.id) === String(route.query.inspection_table_id))
  if (!station || !isInspectionMode(table?.checklist_mode)) { showSubmitToast('任务站点或检查表不在当前登记权限范围，请联系管理员。', 'error'); return }
  if (!isRegisterDraftEmpty(buildRegisterDraftData()) && !window.confirm('当前登记内容尚未提交，是否放弃并转到巡检任务站点？')) return
  resetForm(false, false)
  const defaults = registrationDefaults(preferences, mobileRegistration(), table)
  form.value.mode = defaults.mode
  referenceMode.value = defaults.referenceMode
  form.value.stationId = station.id; stationSearch.value = station.station_name
  form.value.inspectionTableId = String(table.id); tableSearch.value = table.table_name
  showSubmitToast(`已选择${station.station_name}，任务检查表为${table.table_name}。请按实际情况登记，有问题时引用对应规范。`, 'success')
}
watch(() => route.query.schedule_task, task => {
  if (!registerDraftReady.value) return
  if (task) applyScheduleTask()
  else if (isRegisterDraftEmpty(buildRegisterDraftData())) {
    resetForm(false, false)
    form.value.mode = registrationDefaults(preferences, mobileRegistration()).mode
    applyDefaultStation()
  }
})
onMounted(async () => {
  createdTime.value = formatCurrentTime()
  document.addEventListener('click', handleClickOutside)
  window.addEventListener('beforeunload', handleRegisterBeforeUnload)
  const [stationResult, tableResult] = await Promise.allSettled([
    fetchStations(),
    fetchInspectionTables(),
    loadStandardCatalog()
  ])
  const restored = await restoreRegisterDraft()
  if (!restored) {
    const defaults = registrationDefaults(preferences, mobileRegistration())
    form.value.mode = defaults.mode
    referenceMode.value = defaults.referenceMode
  }
  registerDraftReady.value = true
  await applyScheduleTask()
  if (!route.query.schedule_task && !restored && !stationEdited && !form.value.stationId) applyDefaultStation()

  if (stationResult.status === 'rejected') {
    showSubmitToast(getRequestErrorMessage(stationResult.reason, '站点数据加载失败，请稍后重试。'), 'error')
  } else if (tableResult.status === 'rejected') {
    showSubmitToast(getRequestErrorMessage(tableResult.reason, '检查表数据加载失败，请稍后重试。'), 'error')
  } else if (isInspection.value && standardLoadError.value) {
    showSubmitToast(standardLoadError.value, 'error')
  }
})

onBeforeUnmount(() => {
  resolveDuplicateWarning(false)
  cancelStationMatch()
  historyRequests.cancel()
  aiRequests.cancel()
  if (registerDraftReady.value) registerDraftManager?.flush()
  registerDraftManager?.destroy()
  document.removeEventListener('click', handleClickOutside)
  window.removeEventListener('beforeunload', handleRegisterBeforeUnload)
  if (submitMessageTimer) {
    clearTimeout(submitMessageTimer)
    submitMessageTimer = null
  }
  imageDraftSequence++
})
</script>

<style scoped>
.register-page {
  --ink: #13243c;
  --muted: #536984;
  --line: #dbe5ef;
  --gap: 16px;
  --pad: clamp(18px, 1.55vw, 28px);
  color: var(--ink);
  font-size: 14px;
}
[data-mode="offline"] { --accent: #08776f; --tint: #e6f7f2; }
[data-mode="online"] { --accent: #215bc2; --tint: #eaf2ff; }
[data-mode="highlight"] { --accent: #995506; --tint: #fff4d8; }
[data-mode="panorama"] { --accent: #7142ae; --tint: #f3ecff; }
.register-page, fieldset { display: grid; grid-template-columns: minmax(0, 1fr); gap: var(--gap); }
form, fieldset, .panel, .basics > *, .workspace > * { min-width: 0; }
fieldset { margin: 0; padding: 0; border: 0; }
.panel {
  padding: var(--pad);
  border-radius: 20px;
  border: 1px solid var(--line);
  background: #fff;
  box-shadow: 0 7px 24px #142a4709;
}
.line, footer { display: flex; gap: 10px; align-items: center; justify-content: space-between; }
.masthead { background: linear-gradient(110deg, #e4f8f0, #f8fbfe 54%, #eaf3ff); }
.kicker { color: #107665; font-size: 12px; letter-spacing: .12em; font-weight: 700; }
h2 { font-size: 24px; margin: 4px 0 0; }
.created { text-align: right; color: var(--muted); font-size: 13px; }
time { color: #244764; font-variant-numeric: tabular-nums; margin-left: 6px; }
button, input, textarea { font: inherit; color: inherit; box-sizing: border-box; }
button {
  background: transparent;
  border: 1px solid transparent;
  cursor: pointer;
  border-radius: 11px;
  padding: 0;
  font-weight: 700;
  transition: background .16s, border-color .16s, box-shadow .16s;
}
button:focus-visible, summary:focus-visible { outline: 3px solid #509bf1; outline-offset: 2px; }
button:disabled { cursor: not-allowed; opacity: .55; }
svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; stroke-linecap: round; flex: none; }
.modes { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 18px; }
.modes button {
  display: flex;
  align-items: center;
  text-align: left;
  gap: 12px;
  padding: 15px;
  color: var(--accent);
  border-color: var(--line);
  background: #ffffffed;
  font-size: 16px;
}
.modes svg:first-child { padding: 9px; width: 40px; height: 40px; box-sizing: border-box; background: var(--tint); border-radius: 12px; }
.modes small { display: block; margin-top: 4px; font-size: 12px; font-weight: 500; }
.modes button[aria-pressed="true"] { color: #fff; background: var(--accent); border-color: var(--accent); box-shadow: 0 5px 12px #0a315920; }
.modes button[aria-pressed="true"] svg:first-child { background: #ffffff2b; }
.modes button[aria-pressed="true"] small { color: #ffffffe6; }
.check { margin-left: auto; width: 18px; }
.basics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 285px), 1fr)); gap: 18px; align-items: start; }
.basics > p { align-self: center; }
.basics .line, .basics > div > strong, .picker > label { display: flex; min-height: 24px; align-items: center; margin-bottom: 9px; }
label, strong { font-weight: 750; font-size: 15px; }
small, p { font-size: 13px; color: var(--muted); line-height: 1.6; }
p { margin: 8px 0 0; }
.region { font-size: 12px; font-weight: 600; color: var(--accent); margin-right: auto; }
.locate { display: none; }
input, textarea {
  width: 100%;
  background: #f8fafc;
  border: 1px solid #ccd9e6;
  border-radius: 11px;
  padding: 10px 13px;
  outline: none;
  display: block;
}
input { height: 46px; }
textarea { resize: vertical; min-height: 100px; margin-top: 12px; line-height: 1.65; }
input:focus, textarea:focus { border-color: var(--accent); background: #fff; box-shadow: 0 0 0 3px var(--tint); }
.choices { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.choices button {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 46px;
  gap: 7px;
  color: var(--muted);
  border-color: var(--line);
}
.problem { --tone: #b24712; --bg: #fff2e6; }
.normal { --tone: #087354; --bg: #e4f8f0; }
.manual { --tone: #245aaf; --bg: #eaf3ff; }
.ai { --tone: #6942b2; --bg: #f2edff; }
.choices [aria-pressed="true"] { color: var(--tone); border-color: var(--tone); background: var(--bg); box-shadow: inset 0 0 0 .5px var(--tone); }
.picker { position: relative; }
.options {
  position: absolute;
  top: 82px;
  left: 0;
  right: 0;
  z-index: 10;
  background: white;
  padding: 5px;
  max-height: min(40vh, 340px);
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid #d3e0ec;
  border-radius: 12px;
  box-shadow: 0 12px 26px #1638591c;
}
.options p { padding: 10px; margin: 0; }
.options button, .candidate { width: 100%; text-align: left; padding: 10px; overflow-wrap: anywhere; }
.options button { display: flex; align-items: center; gap: 12px; min-height: 44px; }
.options small { font-weight: 400; }
.options [aria-pressed="true"], .candidate[aria-pressed="true"] { background: var(--tint); color: var(--accent); }
.workspace { display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(330px, 1fr); gap: var(--gap); align-items: start; }
.photos > .line { margin-bottom: 12px; }
@media (min-width: 1081px) {
  .photos.empty { display: flex; flex-direction: column; align-self: stretch; max-height: 480px; }
  .photos.empty :deep(.inspection-photo-upload) { display: flex; flex-direction: column; flex: 1; }
  .photos.empty :deep(.photo-dropzone) { flex: 1; justify-content: center; }
}
.ready, .success { color: #057157; }
.reference-title { padding: 18px 0 12px; }
.manual-search, .recommendation { margin-top: 12px; }
.standards { position: static; margin-top: 6px; box-shadow: none; }
.standards button { font-weight: 400; }
.tick { flex: none; font-size: 18px; font-weight: bold; color: var(--accent); }
.history, .match, .retry { flex: none; padding: 9px 14px; font-size: 13px; }
.history, .retry { background: #e8f6f6; color: #0b686c; border-color: #b9dfde; }
.match { color: white; background: #6742b2; }
progress { width: 100%; accent-color: #6742b2; }
.error { color: #b13725; margin-top: 10px; }
.candidate { margin-top: 12px; border-color: var(--line); font-weight: 400; padding: 14px; }
.candidate .line { margin-bottom: 6px; flex-wrap: wrap; font-size: 13px; color: var(--muted); }
.candidate b { color: var(--accent); margin-left: auto; }
.ai-candidate { container-type: inline-size; }
.ai-candidate[aria-pressed="true"] { border-color: var(--accent); }
.ai-candidate .line { justify-content: flex-start; gap: 8px; margin-bottom: 10px; }
.relevance {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 5px 10px;
  border: 1px solid #c3cedb;
  border-radius: 8px;
  background: #edf2f8;
  color: #354860;
  font-size: 14px;
  font-weight: 800;
  line-height: 1.3;
  white-space: nowrap;
}
.relevance[data-level="3"] { background: #056850; border-color: #056850; color: #fff; }
.relevance[data-level="2"] { background: #ffefc8; border-color: #e9bd64; color: #814300; }
.relevance-meter { display: inline-flex; gap: 2px; align-items: end; }
.relevance-meter span { width: 4px; height: 6px; border-radius: 1px; background: currentColor; opacity: .23; }
.relevance-meter span:nth-child(2) { height: 10px; }
.relevance-meter span:nth-child(3) { height: 14px; }
.relevance-meter .filled { opacity: 1; }
.candidate-action { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; }
.candidate-action svg { width: 16px; height: 16px; stroke-width: 2.5; }
.candidate-reason {
  display: block;
  margin-top: 10px;
  border-top: 1px dashed #bdcfdf;
  padding-top: 9px;
  color: #354860;
  font-size: 13px;
  line-height: 1.7;
}
.candidate-reason strong { margin-right: 8px; font-size: inherit; color: #61429b; }
@container (max-width: 320px) {
  .ai-candidate .line { column-gap: 6px; }
  .relevance { padding-inline: 7px; gap: 5px; }
  .candidate-action .action-object { display: none; }
}
@container (max-width: 265px) {
  .ai-candidate .line { display: grid; grid-template-columns: 1fr auto; }
  .relevance { justify-self: start; }
  .ai-candidate .line :deep(.ai-content-badge) { grid-row: 2; grid-column: 1 / -1; }
}
.match-score { color: var(--accent); background: var(--tint); border-radius: 6px; padding: 4px 8px; font-weight: 700; }
.match-description { display: block; margin: 8px 0; line-height: 1.6; }
.past-references { margin-top: 12px; border: 1px solid #eed8ab; background: #fffaf0; color: #844b12; padding: 14px; border-radius: 12px; font-size: 13px; overflow-wrap: anywhere; }
.past-references div { margin-top: 10px; border-top: 1px solid #f2e6cf; padding-top: 10px; }
.past-references span { display: inline-block; margin-left: 10px; }
.selected { margin-top: 18px; border-top: 1px solid var(--line); padding-top: 15px; }
article { padding: 12px; margin-top: 10px; border: 1px solid var(--line); border-radius: 12px; background: #f8fbff; }
article .line { align-items: start; }
.remove { color: #b23628; font-size: 13px; flex: none; padding: 7px; }
summary { color: #275ea8; padding-top: 8px; cursor: pointer; font-size: 13px; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; line-height: 1.7; }
footer.panel { position: sticky; bottom: 8px; padding-block: 14px; background: #fffffff7; box-shadow: 0 -4px 22px #1027490c; z-index: 2; }
footer div { color: var(--accent); margin-right: auto; }
footer span { color: var(--muted); margin-left: 14px; }
.send, .reset { min-height: 46px; padding: 0 22px; }
.reset { color: var(--muted); border-color: #cbd9e6; }
.send { background: var(--accent); color: white; min-width: 152px; }
.registration-toast {
  position: fixed; z-index: 10050; bottom: 105px; left: 50%; transform: translateX(-50%);
  border-radius: 12px; background: #183452; color: white; font-size: 14px;
  box-shadow: 0 6px 28px #0f172a24; padding: 14px 20px; width: max-content; max-width: 88vw;
}
.registration-toast.error { background: #b33e28; }
.registration-toast.success { background: #087364; }
@media (hover: hover) {
  .modes button:hover { border-color: var(--accent); }
  .choices button:hover { color: var(--tone); border-color: var(--tone); }
  .options button:hover, .candidate:hover { border-color: var(--accent); }
  .reset:hover, .history:hover { background: #edf4fa; }
  .remove:hover { background: #fff0ef; }
  .send:hover, .match:hover { filter: brightness(1.1); }
}
@media (max-width: 1240px) {
  .modes button { padding: 12px 9px; gap: 8px; font-size: 14px; }
  .modes svg:first-child { width: 32px; height: 32px; padding: 6px; }
}
@media (max-width: 1080px) {
  .modes { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .workspace { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 768px) {
  .register-page { --pad: 15px; --gap: 12px; }
  .panel { border-radius: 16px; }
  h2 { font-size: 21px; }
  .created { font-size: 12px; }
  time { display: block; margin: 4px 0 0; }
  .modes { margin-top: 14px; }
  .modes button { font-size: 13px; line-height: 1.4; padding: 12px 8px; }
  .modes small { display: none; }
  .modes svg:first-child { width: 22px; height: 22px; padding: 0; background: transparent !important; }
  .basics { grid-template-columns: minmax(0, 1fr); gap: 15px; }
  .locate { display: inline-flex; align-items: center; gap: 4px; font-size: 13px; color: #08776f; }
  .locate svg, .choices svg { width: 17px; height: 17px; }
  input, textarea { font-size: 16px; }
  input::placeholder, textarea::placeholder { font-size: 14px; }
  .choices button { font-size: 13px; gap: 5px; }
  .options { position: static; margin-top: 5px; max-height: min(290px, 35dvh); box-shadow: none; }
  .remove, .history, .match { min-height: 42px; }
  .recommendation small { font-size: 12px; }
  footer.panel { bottom: 0; padding: 10px 12px calc(10px + env(safe-area-inset-bottom)); }
  footer div { display: none; }
  .reset { padding-inline: 16px; }
  .send { flex: 1; padding-inline: 5px; min-width: 0; }
}
@media (max-width: 420px) {
  .register-page { --pad: 12px; }
  .modes button { gap: 5px; }
  .check { width: 14px; }
  .choices svg { display: none; }
  .line { gap: 5px; flex-wrap: wrap; }
  .recommendation { flex-wrap: nowrap; }
}
@media (max-width: 360px) {
  .modes button { flex-direction: column; }
  .modes .check { display: none; }
}
</style>
