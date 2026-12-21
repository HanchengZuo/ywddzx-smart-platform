<template>
  <div ref="pageRef" class="page-shell my-issues-page">
    <section v-if="isReviewQueue" class="review-overview" aria-labelledby="review-page-title">
      <div class="review-overview-main">
        <div>
          <div class="review-overview-kicker">巡检系统 / 复核工作台</div>
          <h2 id="review-page-title">我的待复核问题</h2>
        </div>
        <div class="review-overview-count" aria-live="polite">
          <span>{{ isNonOilDepartmentQueue ? nonOilQueueTitle : reviewDepartment ? '部门待复核' : '待复核' }}</span>
          <div><strong>{{ loading ? '…' : listError ? '—' : resultTotal }}</strong><small> 条</small></div>
        </div>
      </div>
      <div class="review-overview-scope">
        <div class="review-scope-heading">
          <span class="review-scope-label">当前视角</span>
          <strong>{{ queueScopeLabel }}</strong>
          <span v-if="!canSubmitQueue || nonOilQueueView || reviewDepartment" class="review-scope-label">只读</span>
        </div>
        <label v-if="isSupervisionPerspective" class="review-department-switch">
          <span>切换待办视角</span>
          <select :value="reviewDepartment" @change="switchReviewDepartment($event.target.value)">
            <option value="">督导中心 · 我的待办</option>
            <optgroup label="部门与片区 · 仅查看">
              <option v-for="(label, key) in reviewDepartments" :key="key" :value="key">{{ label }}</option>
            </optgroup>
          </select>
        </label>
        <template v-if="isSupervisionPerspective && !reviewDepartment">
          <div class="scope-checklists" aria-label="督导中心复核覆盖部门">
            <span>质安部</span><span>非油事业部 · 现场转交</span>
          </div>
          <p>质安问题可转交质安部；非油现场复核的所有意见均返回非油事业部终审。</p>
        </template>
        <template v-else>
          <p v-if="reviewDepartment">仅查看负责环节的待复核问题、整改材料及流转记录，不可提交复核或转交。</p>
          <p v-if="accountRole === 'quality_safety'">仅显示督导中心转交给质安部的待复核问题。</p>
          <p v-if="accountRole === 'non_oil'">默认仅显示可由非油事业部终审的问题；等待片区或盛大现场复核的事项可切换查看。</p>
          <p v-if="areaReviewRoles.includes(accountRole)">仅处理本片区非油问题。初审通过交非油事业部终审，初审驳回退站；部门驳回的事项由片区确认退回站点。</p>
          <details v-if="scopeTables.length" class="review-scope-details">
            <summary>查看适用检查表（{{ scopeTables.length }}）</summary>
            <div class="scope-checklists" aria-label="当前复核视角检查表">
              <span v-for="table in scopeTables" :key="table.id">{{ table.table_name }}<small v-if="!table.is_active">历史</small></span>
            </div>
          </details>
        </template>
      </div>
    </section>

    <div v-else class="page-header card-surface">
      <div>
        <div class="page-kicker">巡检系统</div>
        <h2>{{ currentRole === 'station_manager' ? '我的待整改问题' : '我的待复核问题' }}</h2>
      </div>
    </div>

    <div v-if="!isReviewQueue" class="summary-grid summary-grid-station">
      <div class="summary-card summary-card-primary card-surface">
        <div class="summary-label">当前待办</div>
        <div class="summary-value">{{ resultTotal }}</div>
        <div class="summary-desc">{{ currentRole === 'station_manager' ? '待整改问题' : '待复核问题' }}</div>
      </div>

      <div class="summary-card card-surface">
        <div class="summary-label">当前视角</div>
        <div class="summary-value summary-value-small">
          {{ queueScopeLabel }}
        </div>
        <div class="summary-desc">
          {{ canSubmitQueue ? '可填写整改结果、整改说明并上传整改照片' : '仅可查看，提交处理权限尚未开启' }}
        </div>
      </div>

      <div v-if="currentRole === 'station_manager'" class="summary-card summary-card-danger card-surface">
        <div class="summary-label">退回待整改</div>
        <div class="summary-value summary-value-returned">{{ returnedRectificationCount }}</div>
        <div class="summary-desc">复核或申诉被驳回，需要继续整改的问题</div>
      </div>
    </div>

    <template v-if="currentRole === 'station_manager'">
      <div v-for="notice in returnNotices" :key="notice.kind" class="return-overview-alert card-surface"
        :class="{ 'is-appeal-return': notice.kind === 'appeal' }" role="status">
        <div class="return-overview-icon" aria-hidden="true">!</div>
        <div class="return-overview-copy">
          <div class="return-overview-kicker">{{ notice.label }}</div>
          <h3>{{ notice.title }}</h3>
          <p>{{ notice.description }}</p>
        </div>
      </div>
    </template>

    <div class="filter-card card-surface" :class="{ 'mobile-expanded': showMobileFilters || isMobileReview, 'mobile-review-filters': isMobileReview }">
      <div class="filter-head">
        <div>
          <div class="filter-kicker">筛选面板</div>
          <h3>快速定位待办问题</h3>
        </div>
        <div class="filter-head-actions">
          <span v-if="activeFilterCount" class="active-filter-pill">已选 {{ activeFilterCount }} 项</span>
          <button v-if="isMobileView && !isReviewQueue" class="btn btn-secondary mobile-filter-toggle" type="button"
            @click="showMobileFilters = !showMobileFilters">
            {{ showMobileFilters ? '收起筛选' : '展开筛选' }}
          </button>
        </div>
      </div>

      <FilterSummary :fields="filterSummaryFields" :manual="isMobileReview" />
      <div v-if="isMobileReview && notificationIssueId" class="review-scope-heading">
        <span class="handoff-badge">已定位问题 #{{ notificationIssueId }}</span>
        <button class="btn btn-secondary btn-sm" type="button" @click="clearReviewFocus">清除定位</button>
      </div>

      <div v-if="currentRole === 'station_manager'" class="filter-grid">
        <div class="filter-item" :data-filter-state="filterFieldState('region')">
          <label>站点所属地</label>
          <div class="search-select" ref="regionSelectRef">
            <input v-model="filters.region" placeholder="搜索或选择站点所属地" @focus="openFilterDropdown('region')"
              @input="openFilterDropdown('region')" />
            <div v-if="dropdownVisible.region" class="search-select-dropdown">
              <div v-for="option in filteredRegionOptions" :key="option" class="search-select-option"
                @click="selectFilterOption('region', option)">
                <div class="option-main">{{ option }}</div>
              </div>
              <div v-if="filteredRegionOptions.length === 0" class="search-select-empty">无匹配站点所属地</div>
            </div>
          </div>
        </div>

        <div class="filter-item" :data-filter-state="filterFieldState('station')">
          <label>站点名称</label>
          <div class="search-select" ref="stationSelectRef">
            <input v-model="filters.station" placeholder="搜索或选择站点名称" @focus="openFilterDropdown('station')"
              @input="openFilterDropdown('station')" />
            <div v-if="dropdownVisible.station" class="search-select-dropdown">
              <div v-for="option in filteredStationOptions" :key="option" class="search-select-option"
                @click="selectFilterOption('station', option)">
                <div class="option-main">{{ option }}</div>
              </div>
              <div v-if="filteredStationOptions.length === 0" class="search-select-empty">无匹配站点名称</div>
            </div>
          </div>
        </div>

        <div class="filter-item" :data-filter-state="filterFieldState('inspectionTableName')">
          <label>检查表</label>
          <ChecklistVersionSelect :model-value="filters.inspectionTableName ? [filters.inspectionTableName] : []" :options="inspectionTableOptions" @update:model-value="values => filters.inspectionTableName = values.at(-1) || ''" />
        </div>
      </div>

      <div v-else class="filter-grid">
        <div v-for="[key, label] in visibleReviewFilterDefinitions" :key="key" class="filter-item" :data-filter-key="key" :data-filter-state="filterFieldState(key)">
          <label>{{ label }}</label>
          <div v-if="key === 'dateRange'" class="review-date-range">
            <input v-model="filters.dateFrom" type="date" aria-label="开始日期" /><span>至</span><input v-model="filters.dateTo" type="date" aria-label="结束日期" />
          </div>
          <ChecklistModeFilter v-else-if="key === 'checklistMode'" v-model="filters.checklistMode" @clear-tables="filters.inspectionTableName = []" />
          <ChecklistVersionSelect v-else-if="key === 'inspectionTableName'" v-model="filters[key]" :mode="filters.checklistMode" :options="inspectionTableOptions" />
          <select v-else-if="key === 'rectificationResult'" v-model="filters.rectificationResult" aria-label="站点整改结果">
            <option value="">全部整改结果</option>
            <option value="已整改">已整改</option>
            <option value="站级无法整改">站级无法整改</option>
          </select>
          <template v-else-if="isMobileReview && key === 'station'">
            <FilterMultiSelect v-model="filters.station" :options="stationOptions" placeholder="搜索并多选站点名称"
              @focusin="cancelReviewLocation" />
            <div v-if="!notificationIssueId" class="review-station-location">
              <span role="status">{{ reviewLocationHint }}</span>
              <button type="button" :disabled="reviewLocating" @click="locateReviewStation(true)">
                {{ reviewLocating ? '定位中…' : '重新定位' }}
              </button>
            </div>
          </template>
          <FilterMultiSelect v-else-if="reviewMultiOptions[key]" v-model="filters[key]" :options="reviewMultiOptions[key]" :placeholder="isMobileReview ? '搜索并多选' + label : undefined" />
          <template v-else-if="key === 'keyword'">
            <input id="review-keyword" v-model="filters.keyword" type="search" placeholder="搜索规范详情、问题描述、整改说明等" maxlength="1000" enterkeyhint="search" aria-label="关键词搜索" aria-describedby="review-keyword-hint" @keydown.enter.prevent="!$event.isComposing && !loading && applyFilters()" />
            <small id="review-keyword-hint" class="queue-hint">多个关键词用空格分隔，可跨字段匹配。</small>
          </template>
          <input v-else v-model="filters[key]" :type="key === 'month' ? 'month' : 'text'" :placeholder="'请输入' + label" />
        </div>
      </div>
      <div class="filter-actions">
        <button class="btn btn-secondary" type="button" @click="resetFilters">重置筛选</button>
        <button class="btn" :class="isMobileReview ? 'btn-primary' : 'btn-secondary'" type="button" @click="isReviewQueue ? applyFilters() : fetchMyIssues()" :disabled="loading">
          {{ isReviewQueue ? loading ? '筛选加载中...' : '开始筛选' : loading ? '刷新中...' : '刷新数据' }}
        </button>
      </div>
      <p v-if="optionsLoading" class="queue-hint" role="status">正在准备完整筛选选项，不影响清单加载…</p>
      <p v-if="optionsError" class="queue-error">{{ optionsError }} <button class="btn btn-secondary" @click="fetchReviewOptions">重试筛选选项</button></p>
    </div>
    <div v-if="loading && isReviewQueue" class="queue-progress card-surface" role="status" aria-live="polite"><span class="empty-state-orb loading"></span><div><strong>正在查询第 {{ page }} 页</strong><p>按已应用条件检索全部待复核数据，仅返回本页 {{ pageSize }} 条以内的问题。</p></div></div>
    <div v-if="listError" class="queue-error card-surface" role="alert">{{ listError }} <button class="btn btn-secondary" @click="fetchMyIssues">重试加载</button></div>
    <div class="mobile-issue-list">
      <div v-if="isNonOilDepartmentQueue && isMobileView" class="mobile-review-queue card-surface">
        <NonOilReviewQueueSwitch :view="nonOilQueueView" :counts="nonOilWaitingCounts" @select="switchNonOilQueue" />
      </div>
      <div v-if="loading" class="mobile-empty empty-state-card card-surface">
        <div class="empty-state-orb loading"></div>
        <div class="empty-state-kicker">同步中</div>
        <h3>正在加载待办数据</h3>
        <p>系统正在同步最新的问题处理状态，请稍候。</p>
      </div>

      <div v-else-if="paginatedData.length === 0" class="mobile-empty empty-state-card card-surface">
        <div class="empty-state-orb"></div>
        <div class="empty-state-kicker">{{ currentRole === 'station_manager' ? '暂无整改任务' : '暂无复核任务' }}</div>
        <h3>{{ myIssuesEmptyTitle }}</h3>
        <p>{{ myIssuesEmptyDescription }}</p>
        <button class="btn btn-secondary empty-state-action" type="button" @click="resetFilters">重置筛选</button>
      </div>

      <div v-else class="mobile-issue-cards">
        <div v-for="item in paginatedData" :key="item.id" :data-issue-id="item.id" class="mobile-issue-card card-surface"
          :class="{ 'is-review-returned': isReturnedForRectification(item), 'is-review-card': isReviewQueue }">
          <div class="mobile-card-head">
            <div class="mobile-card-title-row">
              <span class="mobile-card-category">{{ item.inspection_table_display_name || item.inspection_table_name || '暂无' }}</span>
              <span :class="issueStatusClass(item)">{{ issueStatusLabel(item) }}</span>
            </div>
            <div class="mobile-card-code">{{ isReviewQueue ? `问题ID：${item.id}` : `规范ID：${item.standard_id || '暂无'}` }}</div>
          </div>

          <div class="mobile-card-body">
            <div class="mobile-card-row"><span>站点</span><strong>{{ item.station }}</strong></div>

            <div v-if="!isReviewQueue" class="mobile-card-row"><span>检查表</span><strong>{{ item.inspection_table_display_name || item.inspection_table_name || '暂无' }}</strong></div>
            <div v-if="currentRole === 'station_manager'" class="mobile-card-row">
              <span>检查表签名状态</span>
              <strong>{{ isInspectionSigned(item) ? '已签名确认' : '未签名确认' }}</strong>
            </div>
            <div class="mobile-card-row"><span>规范ID</span><div class="mobile-card-value" :class="{ 'is-emphasized': !isReviewQueue }">{{ item.standard_id || '暂无' }}</div></div>
            <div class="mobile-card-row mobile-card-row-top">
              <span>规范详情</span>
              <div class="mobile-card-standard-box">
                <div class="mobile-card-standard-preview" :class="{ 'multiline-clamp': !isReviewQueue }">{{ getStandardDetailPreview(item.standard_detail_text, isReviewQueue ? 1 : 3)
                }}</div>
                <button class="text-link-btn" type="button" @click="openStandardDetail(item)">查看详情</button>
              </div>
            </div>
            <div class="mobile-card-row mobile-card-row-top">
              <span>问题描述</span>
              <div class="mobile-card-text">{{ item.description }}</div>
            </div>

            <div v-if="currentRole === 'station_manager' && isReturnedForRectification(item)"
              class="mobile-review-return-notice">
              <div class="mobile-review-return-head">
                <strong>{{ returnTitle(item) }}</strong>
                <span>待重新整改</span>
              </div>
              <p>{{ reviewReturnReason(item) }}</p>
              <div class="mobile-review-return-foot">
                <small>{{ returnTime(item) }}</small>
                <button class="status-flow-link" type="button" @click="openFlowDialog(item)">查看完整流转</button>
              </div>
            </div>

            <template v-if="isReviewQueue">
              <div class="mobile-card-row"><span>站点整改结果</span><strong>{{ rectificationResultLabel(item.rectification_result) }}</strong>
              </div>
              <div class="mobile-card-row mobile-card-row-top">
                <span>整改说明</span>
                <div class="mobile-card-text">{{ item.rectification_note || '暂无' }}</div>
              </div>
              <div class="mobile-card-row"><span>整改时间</span><div class="mobile-card-value">{{ item.rectification_at || '暂无' }}</div></div>
            </template>
            <template v-if="item.review_at">
              <div class="mobile-card-row"><span>问题复核人员</span><strong>{{ item.reviewer || '历史未记录' }}</strong></div>
              <div class="mobile-card-row"><span>问题复核时间</span><strong>{{ item.review_at }}</strong></div>
            </template>
          </div>

          <button v-if="!isReturnedForRectification(item)" class="status-flow-link" type="button" @click="openFlowDialog(item)">查看流转</button>
          <div class="mobile-card-images">
            <button class="mobile-image-btn" type="button" @click="preview(resolveImage(item.issue_photo), '问题照片')">
              <img :src="resolveImage(item.issue_photo)" class="mobile-thumb" alt="问题照片" />
              <span>问题照片</span>
            </button>

            <button v-if="isReviewQueue && item.rectification_photo" class="mobile-image-btn"
              type="button" @click="preview(resolveImage(item.rectification_photo), '站点反馈整改照片')">
              <img :src="resolveImage(item.rectification_photo)" class="mobile-thumb" alt="整改照片" />
              <span>整改照片</span>
            </button>

            <button v-if="isReviewQueue && item.review_photo" class="mobile-image-btn" type="button"
              @click="preview(resolveImage(item.review_photo), '问题复核照片')">
              <img :src="resolveImage(item.review_photo)" class="mobile-thumb" alt="问题复核照片" />
              <span>问题复核照片</span>
            </button>
          </div>

          <div class="mobile-card-actions action-stack">
            <span v-if="item.non_oil_review_stage" class="handoff-badge">{{ nonOilStageLabel(item) }}</span>
            <div v-if="item.quality_review_handoff_id" class="review-handoff-note">
              <strong>督导中心转交</strong>
              <span>{{ item.quality_review_handoff_reason }}</span>
            </div>
            <button class="btn" :class="reviewIsReadOnly(item) ? 'btn-secondary' : 'btn-primary'" type="button" @click="openActionDrawer(item)"
              :disabled="(!canSubmitQueue && !reviewIsReadOnly(item)) || (currentRole === 'station_manager' && !isInspectionSigned(item))">
              {{ currentRole === 'station_manager'
                ? (isReturnedForRectification(item) ? '重新提交整改' : '提交整改')
                : reviewActionText(item) }}
            </button>
            <button v-if="item.can_transfer_to_quality" class="btn btn-secondary" type="button" @click="openTransfer(item)">转交质安部</button>
            <template v-if="currentRole === 'station_manager' && item.can_appeal">
              <button class="btn appeal-action" type="button" :disabled="appealExpired(item)" @click="appealItem = item">{{ appealExpired(item) ? '申诉期限已结束' : '发起申诉' }}</button>
              <WorkflowDeadline v-if="item.appeal_deadline_enabled" :deadline="item.appeal_deadline_ms" :server-now="item.server_now_ms" title="申诉申请时限"
                hint="从验收后进入待整改开始计时，逾期不能发起申诉。" expired-hint="申诉入口已关闭，请继续提交整改。"
                @expired="expiredAppeals.add(appealDeadlineKey(item))" />
            </template>
            <div v-if="currentRole === 'station_manager' && !isInspectionSigned(item)" class="mobile-action-tip">
              当前问题所属检查表尚未完成站经理签名确认，暂不可提交整改。
            </div>
          </div>
        </div>
      </div>

      <div v-if="!loading && resultTotal" class="pagination-bar mobile-pagination-bar card-surface">
        <div class="pagination-summary">共 {{ resultTotal }} 条</div>
        <div class="pagination-controls">
          <label>每页显示</label>
          <select v-model.number="pageSize">
            <option v-for="size in pageSizeOptions" :key="`mobile-${size}`" :value="size">{{ size }}</option>
          </select>
          <button class="btn btn-secondary" :disabled="page <= 1" @click="prevPage">上一页</button>
          <div class="page-jump-strip mobile-page-track" :class="{ 'is-scrollable': mobilePageNumbers.length > 5 }"
            aria-label="页码跳转">
            <button v-for="pageNumber in mobilePageNumbers" :key="`mobile-page-${pageNumber}`" type="button"
              class="page-number-btn" :class="{ active: pageNumber === page }" @click="goToPage(pageNumber)">
              {{ pageNumber }}
            </button>
          </div>
          <span class="page-total-label">{{ page }} / {{ totalPage }}</span>
          <button class="btn btn-secondary" :disabled="page >= totalPage" @click="nextPage">下一页</button>
        </div>
      </div>
    </div>

    <div ref="tableCardRef" class="table-card card-surface" :class="{ 'fullscreen-table-card': tableFullscreen, 'review-table-card': isReviewQueue }"
      :style="{ '--issue-table-zoom': tableZoom, '--review-table-min-width': `${myIssueTableMinWidth}px` }">
      <div class="table-card-head">
        <div>
          <div class="filter-kicker">待办清单</div>
          <h3>{{ isNonOilDepartmentQueue ? nonOilQueueTitle : reviewDepartment ? reviewDepartments[reviewDepartment] + '待复核' : tableFullscreen ? '全屏查看待办' : '待办明细' }}</h3>
        </div>
        <div class="table-view-actions">
          <label v-if="tableFullscreen" class="table-zoom-control">
            <span>缩放 {{ Math.round(tableZoom * 100) }}%</span>
            <input v-model.number="tableZoom" type="range" min="0.2" max="1" step="0.02"
              aria-label="表格缩放" @input="rememberTableZoom" />
          </label>
          <NonOilReviewQueueSwitch v-if="isNonOilDepartmentQueue && !isMobileView" :view="nonOilQueueView"
            :counts="nonOilWaitingCounts" @select="switchNonOilQueue" />
        <div ref="columnSettingsRef" class="column-settings-wrap">
          <button class="btn btn-secondary column-settings-btn" type="button" :aria-expanded="columnSettingsOpen" @click.stop="toggleColumnSettings">
            字段显示 <span>{{ visibleMyIssueColumns.length }}/{{ myIssueColumnDefinitions.length }}</span>
          </button>
          <div v-if="columnSettingsOpen" class="column-settings-panel card-surface" @click.stop>
            <div class="column-settings-header">
              <div>
                <strong>字段显示设置</strong>
                <p>隐藏暂时不看的字段，待办数据不会受影响。</p>
              </div>
              <button class="close-btn" type="button" aria-label="关闭字段显示设置" @click="columnSettingsOpen = false">×</button>
            </div>
            <div class="column-settings-actions">
              <button class="btn btn-primary btn-sm" type="button" @click="showAllMyIssueColumns">全部显示</button>
              <button class="btn btn-secondary btn-sm" type="button" @click="applyCompactMyIssueColumns">常用精简</button>
              <button class="btn btn-secondary btn-sm" type="button" @click="resetMyIssueColumns">恢复默认</button>
            </div>
            <div class="column-settings-groups">
              <section v-for="group in groupedMyIssueColumns" :key="group.name" class="column-settings-group">
                <div class="column-settings-group-title">{{ group.name }}</div>
                <label v-for="column in group.columns" :key="column.key" class="column-toggle-item"
                  :class="{ active: isMyIssueColumnVisible(column.key) }">
                  <input type="checkbox" :checked="isMyIssueColumnVisible(column.key)"
                    @change="toggleMyIssueColumn(column.key)" />
                  <span>{{ column.label }}</span>
                </label>
              </section>
            </div>
          </div>
        </div>
          <button v-if="isReviewQueue && !isMobileView" class="btn btn-secondary" type="button" :aria-pressed="tableFullscreen" @click="toggleTableFullscreen">{{ tableFullscreen ? '退出全屏' : '全屏显示' }}</button>
      </div>
      </div>
      <div class="table-scroll-wrap">
        <div ref="tableScrollRef" class="table-scroll">
          <table class="issues-table">
            <colgroup v-if="isReviewQueue"><col v-for="column in visibleMyIssueColumns" :key="column.key" :style="{ width: `${column.width}px` }" /></colgroup>
            <thead>
              <tr>
                <th v-if="isMyIssueColumnVisible('id')">ID</th>
                <th v-if="isMyIssueColumnVisible('month')">检查月度</th>
                <th v-if="isMyIssueColumnVisible('time')">检查时间</th>
                <th v-if="isMyIssueColumnVisible('issue_category')">巡检问题类别</th>
                <th v-if="isMyIssueColumnVisible('region')">站点所属地</th>
                <th v-if="isMyIssueColumnVisible('station')">站点</th>
                <th v-if="isMyIssueColumnVisible('inspection_table_name')">检查表</th>
                <th v-if="isMyIssueColumnVisible('inspection_sign_status')">检查表签名状态</th>
                <th v-if="isMyIssueColumnVisible('standard_id')">规范ID</th>
                <th v-if="isMyIssueColumnVisible('standard_detail')">规范详情</th>
                <th v-if="isMyIssueColumnVisible('description')">问题描述</th>
                <th v-if="isMyIssueColumnVisible('issue_photo')">问题照片</th>
                <th v-if="isMyIssueColumnVisible('rectification_result')">站点整改结果</th>
                <th v-if="isMyIssueColumnVisible('rectification_note')">站点反馈整改说明</th>
                <th v-if="isMyIssueColumnVisible('rectification_at')">整改时间</th>
                <th v-if="isMyIssueColumnVisible('rectification_photo')">站点反馈整改照片</th>
                <th v-if="isMyIssueColumnVisible('review_result')">问题复核结果</th>
                <th v-if="isMyIssueColumnVisible('review_note')">问题复核说明</th>
                <th v-if="isMyIssueColumnVisible('reviewer')">问题复核人员</th>
                <th v-if="isMyIssueColumnVisible('review_at')">问题复核时间</th>
                <th v-if="isMyIssueColumnVisible('review_photo')">问题复核照片</th>
                <th v-if="isMyIssueColumnVisible('status')" class="nowrap-col">问题状态</th>
                <th v-if="isMyIssueColumnVisible('action')" class="nowrap-col action-col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in paginatedData" :key="item.id" class="data-row-guide" :data-issue-id="item.id">
                <td v-if="isMyIssueColumnVisible('id')">{{ item.id }}</td>
                <td v-if="isMyIssueColumnVisible('month')">{{ item.month || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('time')" class="nowrap-col">{{ item.time || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('issue_category')">{{ myIssueCategoryLabel(item) }}</td>
                <td v-if="isMyIssueColumnVisible('region')">{{ item.region || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('station')">{{ item.station }}</td>
                <td v-if="isMyIssueColumnVisible('inspection_table_name')">{{ item.inspection_table_display_name || item.inspection_table_name || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('inspection_sign_status')">
                  <span :class="isInspectionSigned(item) ? 'status-tag success' : 'status-tag warning'">
                    {{ isInspectionSigned(item) ? '已签名确认' : '未签名确认' }}
                  </span>
                </td>
                <td v-if="isMyIssueColumnVisible('standard_id')">{{ item.standard_id || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('standard_detail')" class="standard-detail-cell">
                  <div class="standard-detail-box">
                    <div class="standard-detail-preview multiline-clamp">{{ getStandardDetailPreview(item.standard_detail_text)
                    }}</div>
                    <button class="text-link-btn" type="button" @click="openStandardDetail(item)">查看详情</button>
                  </div>
                </td>
                <td v-if="isMyIssueColumnVisible('description')" class="long-text">{{ item.description }}</td>
                <td v-if="isMyIssueColumnVisible('issue_photo')">
                  <button class="image-btn" type="button" @click="preview(resolveImage(item.issue_photo), '问题照片')">
                    <img :src="resolveImage(item.issue_photo)" class="thumb" alt="问题照片" />
                  </button>
                </td>
                <td v-if="isMyIssueColumnVisible('rectification_result')">{{ rectificationResultLabel(item.rectification_result) }}</td>
                <td v-if="isMyIssueColumnVisible('rectification_note')" class="long-text">{{ item.rectification_note || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('rectification_at')" class="nowrap-col">{{ item.rectification_at || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('rectification_photo')">
                  <button v-if="item.rectification_photo" class="image-btn" type="button"
                    @click="preview(resolveImage(item.rectification_photo), '站点反馈整改照片')">
                    <img :src="resolveImage(item.rectification_photo)" class="thumb" alt="站点反馈整改照片" />
                  </button>
                  <span v-else>暂无</span>
                </td>
                <td v-if="isMyIssueColumnVisible('review_result')">{{ item.review_result || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('review_note')" class="long-text">{{ item.review_note || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('reviewer')" class="nowrap-col">{{ item.reviewer || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('review_at')" class="nowrap-col">{{ item.review_at || '暂无' }}</td>
                <td v-if="isMyIssueColumnVisible('review_photo')">
                  <button v-if="item.review_photo" class="image-btn" type="button"
                    @click="preview(resolveImage(item.review_photo), '问题复核照片')">
                    <img :src="resolveImage(item.review_photo)" class="thumb" alt="问题复核照片" />
                  </button>
                  <span v-else>暂无</span>
                </td>
                <td v-if="isMyIssueColumnVisible('status')" class="status-flow-col">
                  <div class="issue-status-flow" :class="{ 'is-returned': isReturnedForRectification(item) }">
                    <span :class="issueStatusClass(item)">{{ issueStatusLabel(item) }}</span>
                    <template v-if="currentRole === 'station_manager' && isReturnedForRectification(item)">
                      <strong>{{ returnTitle(item) }}</strong>
                      <p>{{ reviewReturnReason(item) }}</p>
                      <small>{{ returnTime(item) }}</small>
                    </template>
                    <button v-if="currentRole === 'station_manager' || item.quality_review_handoff_id" class="status-flow-link" type="button"
                      @click="openFlowDialog(item)">
                      {{ isReturnedForRectification(item) ? '查看完整流转' : '查看流转' }}
                    </button>
                  </div>
                </td>
                <td v-if="isMyIssueColumnVisible('action')" class="nowrap-col action-col">
                  <div class="action-stack">
                  <span v-if="item.non_oil_review_stage" class="handoff-badge">{{ nonOilStageLabel(item) }}</span>
                  <button class="btn btn-sm" :class="reviewIsReadOnly(item) ? 'btn-secondary' : 'btn-primary'" type="button" @click="openActionDrawer(item)"
                    :disabled="(!canSubmitQueue && !reviewIsReadOnly(item)) || (currentRole === 'station_manager' && !isInspectionSigned(item))">
                    {{ currentRole === 'station_manager'
                      ? (isReturnedForRectification(item) ? '重新提交整改' : '提交整改')
                      : reviewActionText(item) }}
                  </button>
                  <button v-if="item.can_transfer_to_quality" class="btn btn-secondary btn-sm" type="button" @click="openTransfer(item)">转交质安部</button>
                  <span v-if="item.quality_review_handoff_id" class="handoff-badge">督导中心转交</span>
                  <template v-if="currentRole === 'station_manager' && item.can_appeal">
                    <button class="btn btn-sm appeal-action" type="button" :disabled="appealExpired(item)" @click="appealItem = item">{{ appealExpired(item) ? '申诉期限已结束' : '发起申诉' }}</button>
                    <WorkflowDeadline v-if="item.appeal_deadline_enabled" :deadline="item.appeal_deadline_ms" :server-now="item.server_now_ms" title="申诉申请时限"
                      hint="到期关闭申诉入口，整改流程继续。" expired-hint="申诉期限已结束，请继续整改。" @expired="expiredAppeals.add(appealDeadlineKey(item))" />
                  </template>
                  </div>
                  <div v-if="currentRole === 'station_manager' && !isInspectionSigned(item)" class="action-lock-tip">
                    待检查表签名
                  </div>
                </td>
              </tr>
              <tr v-if="!loading && paginatedData.length === 0">
                <td :colspan="myIssueTableColspan" class="empty-row">
                  <div class="empty-state-inline">
                    <div class="empty-state-orb"></div>
                    <div class="empty-state-kicker">{{ currentRole === 'station_manager' ? '暂无整改任务' : '暂无复核任务' }}</div>
                    <h3>{{ myIssuesEmptyTitle }}</h3>
                    <p>{{ myIssuesEmptyDescription }}</p>
                    <button class="btn btn-secondary btn-sm empty-state-action" type="button" @click="resetFilters">重置筛选</button>
                  </div>
                </td>
              </tr>
              <tr v-if="loading">
                <td :colspan="myIssueTableColspan" class="empty-row">
                  <div class="empty-state-inline">
                    <div class="empty-state-orb loading"></div>
                    <div class="empty-state-kicker">同步中</div>
                    <h3>正在加载待办数据</h3>
                    <p>系统正在同步最新的问题处理状态，请稍候。</p>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <TableHorizontalNavigator v-if="isReviewQueue" :target="tableScrollRef" label="待办清单"
        :disabled="isMobileView || tableFullscreen || columnSettingsOpen || actionDrawer.visible || !!flowDialog || standardDetailState.visible || previewState.visible"
        :refresh-key="`${page}:${paginatedData.length}:${visibleMyIssueColumns.length}:${tableZoom}`" />
      <div class="pagination-bar">
        <div class="pagination-summary">共 {{ resultTotal }} 条</div>
        <div class="pagination-controls">
          <label>每页显示</label>
          <select v-model.number="pageSize">
            <option v-for="size in pageSizeOptions" :key="`desktop-${size}`" :value="size">{{ size }}</option>
          </select>
          <button class="btn btn-secondary" :disabled="page <= 1" @click="prevPage">上一页</button>
          <div class="page-jump-strip" aria-label="页码跳转">
            <button v-for="pageNumber in visiblePageNumbers" :key="`desktop-page-${pageNumber}`" type="button"
              class="page-number-btn" :class="{ active: pageNumber === page }" @click="goToPage(pageNumber)">
              {{ pageNumber }}
            </button>
          </div>
          <span class="page-total-label">{{ page }} / {{ totalPage }}</span>
          <button class="btn btn-secondary" :disabled="page >= totalPage" @click="nextPage">下一页</button>
        </div>
      </div>
      <div ref="overlayHostRef" class="fullscreen-overlay-host"></div>
    </div>

    <Teleport :to="tableFullscreen && overlayHostRef ? overlayHostRef : 'body'">
    <div v-if="transferItem" class="drawer-mask">
      <form class="drawer-panel transfer-panel" role="dialog" aria-modal="true" aria-labelledby="transfer-title" @submit.prevent="submitTransfer">
        <div class="drawer-header">
          <div><h3 id="transfer-title">{{ transferItem.can_transfer_to_field ? '转交盛大现场复核' : '转交质安部复核' }}</h3><p>{{ transferItem.station }}｜问题 #{{ transferItem.id }}</p></div>
          <button class="drawer-close" type="button" aria-label="关闭转交" :disabled="transferring" @click="transferItem = null">×</button>
        </div>
        <div class="drawer-content">
          <div v-if="transferItem.can_transfer_to_field" class="review-handoff-note"><strong>转交后由督导中心现场复核</strong><span>可在「等待盛大复核」继续查看；现场复核意见均返回非油事业部终审。</span></div>
          <div v-else class="review-handoff-note"><strong>转交后由质安部处理</strong><span>事项将移出督导中心待办。转交原因会写入流转记录，并通知有权限的质安部人员。</span></div>
          <div class="form-item">
            <label for="quality-review-reason">转交原因</label>
            <textarea id="quality-review-reason" ref="transferReasonInput" v-model="transferReason" rows="4" maxlength="1000" required :disabled="transferring" placeholder="请说明需要进一步核对的事项"></textarea>
          </div>
          <p v-if="transferError" class="queue-error" role="alert">{{ transferError }}</p>
          <div class="drawer-actions">
            <button class="btn btn-primary" type="submit" :disabled="transferring || !transferReason.trim()">{{ transferring ? '正在转交…' : '确认转交' }}</button>
            <button class="btn btn-secondary" type="button" :disabled="transferring" @click="transferItem = null">取消</button>
          </div>
        </div>
      </form>
    </div>
    <div v-if="flowDialog" class="drawer-mask" @click.self="closeFlowDialog">
      <div class="drawer-panel" role="dialog" aria-modal="true" aria-label="问题流转记录">
        <div class="drawer-header"><div><h3>问题流转记录</h3><p>{{ flowDialog.station }}｜问题 ID {{ flowDialog.id }}</p></div>
          <button class="drawer-close" type="button" @click="closeFlowDialog">×</button>
        </div>
        <div class="drawer-content"><IssueFlowTimeline v-bind="flowHistory" :resolve-photo="resolveImage" @photo="showFlowPhoto" /></div>
      </div>
    </div>

    <div v-if="actionDrawer.visible" class="drawer-mask">
      <div class="drawer-panel">
        <div class="drawer-header">
          <div>
            <h3>{{ currentRole === 'station_manager' ? '提交整改' : reviewActionText(actionDrawer.item) }}</h3>
            <p>{{ actionDrawer.item?.station }}｜规范ID {{ actionDrawer.item?.standard_id || '暂无' }}</p>
          </div>
          <button class="drawer-close" type="button" @click="closeActionDrawer">×</button>
        </div>

        <div class="drawer-content" v-if="actionDrawer.item">
          <div v-if="actionDrawer.item.non_oil_review_stage || reviewIsReadOnly(actionDrawer.item)" class="review-handoff-note">
            <strong>{{ nonOilStageLabel(actionDrawer.item) || '整改材料' }}</strong>
            <span v-if="actionDrawer.item.non_oil_review_stage === 'area_return'">终审结论：{{ actionDrawer.item.review_result }} · {{ actionDrawer.item.review_note || '未填写说明' }}。{{ reviewIsReadOnly(actionDrawer.item) ? '' : '请向站点传达并退回整改。' }}</span>
            <span v-if="reviewIsReadOnly(actionDrawer.item)">当前仅可查看整改材料和流转记录。</span>
            <span>整改结果：{{ rectificationResultLabel(actionDrawer.item.rectification_result) }} · {{ actionDrawer.item.rectification_at || '时间未记录' }}</span>
            <span>整改说明：{{ actionDrawer.item.rectification_note || '未填写' }}</span>
            <button v-if="actionDrawer.item.rectification_photo" class="drawer-photo-trigger" type="button"
              @click="preview(resolveImage(actionDrawer.item.rectification_photo), '整改照片')">
              <img :src="resolveImage(actionDrawer.item.rectification_photo)" class="drawer-preview-thumb" alt="整改照片，点击放大" />
            </button>
          </div>
          <div v-if="actionDrawer.item.quality_review_handoff_id" class="review-handoff-note">
            <strong>督导中心转交 · {{ actionDrawer.item.quality_review_handoff_by || '复核人员' }}</strong>
            <span>{{ actionDrawer.item.quality_review_handoff_reason }}</span>
            <small>{{ actionDrawer.item.quality_review_handoff_at }}</small>
          </div>
          <div class="drawer-info-card">
            <div><strong>问题描述：</strong>{{ actionDrawer.item.description }}</div>
            <div><strong>当前状态：</strong>{{ actionDrawer.item.status }}</div>
          </div>

          <div v-if="isReturnedForRectification(actionDrawer.item)" class="review-return-alert">
            <div class="review-return-alert-title">{{ returnTitle(actionDrawer.item) }}</div>
            <p>{{ reviewReturnReason(actionDrawer.item) }}</p>
            <span>{{ returnTime(actionDrawer.item) }}</span>
          </div>

          <IssueFlowTimeline v-if="currentRole !== 'station_manager'" v-bind="flowHistory" :resolve-photo="resolveImage" @photo="showFlowPhoto" />

          <template v-if="currentRole === 'station_manager'">
            <div class="form-item">
              <label for="rectification-result">整改结果 <span class="required-field-tag">必填</span></label>
              <select id="rectification-result" v-model="actionForm.rectificationResult" required>
                <option value="">请选择</option>
                <option value="已整改">已整改</option>
                <option value="站经无法整改">站级无法整改</option>
              </select>
            </div>

            <div class="form-item">
              <label for="rectification-note">整改说明 <span class="required-field-tag">必填</span></label>
              <textarea id="rectification-note" v-model="actionForm.rectificationNote" required rows="4" placeholder="请填写整改情况；无法整改时请说明原因"></textarea>
            </div>

            <div v-if="shouldShowRectificationPhotoUpload" class="form-item">
              <label for="rectification-photo-upload">整改照片 <span class="required-field-tag">必填</span></label>
              <div class="drawer-upload-card">
                <input id="rectification-photo-upload" class="drawer-upload-input" type="file" accept="image/*" aria-required="true"
                  @change="handleRectificationFileChange" />
                <input id="rectification-photo-camera" class="drawer-upload-input" type="file" accept="image/*"
                  capture="environment" @change="handleRectificationFileChange" />

                <label for="rectification-photo-upload" class="drawer-upload-dropzone">
                  <div class="drawer-upload-icon">↑</div>
                  <div class="drawer-upload-title">选择或更换整改照片</div>
                  <div class="drawer-upload-desc">
                    请上传能够清晰反映整改完成情况的现场照片，建议画面完整、重点明确。
                  </div>
                  <div class="drawer-upload-trigger-group">
                    <label for="rectification-photo-camera"
                      class="drawer-upload-trigger drawer-upload-trigger-secondary">拍照上传</label>
                    <label for="rectification-photo-upload" class="drawer-upload-trigger">相册选择</label>
                  </div>
                </label>

                <div v-if="actionForm.rectificationPhotoPreview" class="drawer-image-preview-panel">
                  <button type="button" class="drawer-photo-trigger" aria-label="放大整改照片"
                    @click="preview(actionForm.rectificationPhotoPreview, '整改照片预览')">
                    <img :src="actionForm.rectificationPhotoPreview" alt="整改照片预览" class="drawer-preview-thumb" />
                  </button>
                  <div class="drawer-preview-meta">
                    <div class="drawer-preview-title">已选择整改照片</div>
                    <div class="drawer-preview-name">{{ actionForm.rectificationPhotoFile?.name || '已上传图片' }}</div>
                    <div class="drawer-preview-actions">
                      <label for="rectification-photo-camera"
                        class="btn btn-light btn-sm drawer-preview-btn">重新拍照</label>
                      <label for="rectification-photo-upload"
                        class="btn btn-light btn-sm drawer-preview-btn">相册重选</label>
                      <button class="btn btn-secondary btn-sm drawer-preview-btn" type="button"
                        @click="clearRectificationFile">移除图片</button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <div v-else-if="isUnableRectification(actionForm.rectificationResult)" class="drawer-photo-skip-note">
              已选择站级无法整改，无需上传整改照片，提交后等待问题复核。
            </div>

          </template>

          <template v-else-if="!reviewIsReadOnly(actionDrawer.item)">
            <div class="form-item">
              <label>问题复核结果</label>
              <select v-model="actionForm.reviewResult" :disabled="submittingAction">
                <option value="">请选择</option>
                <option v-for="result in availableReviewOptions(actionDrawer.item)" :key="result" :value="result">{{ actionDrawer.item.non_oil_review_stage ? result : reviewOptionLabel(result, actionDrawer.item.rectification_result) }}</option>
              </select>
            </div>

            <div class="form-item">
              <label>问题复核说明 <span class="optional-field-tag">选填</span></label>
              <textarea v-model="actionForm.reviewNote" :disabled="submittingAction" rows="4"
                placeholder="可填写复核依据或退回原因，不填写也可以提交"></textarea>
              <div class="field-help-text">问题复核说明允许为空；选择整改不通过时，建议写明需要重新整改的原因。</div>
            </div>

            <div v-if="reviewOutcomeHint" class="review-outcome-hint" :class="reviewOutcomeHint.type">
              <strong>{{ reviewOutcomeHint.title }}</strong>
              <span>{{ reviewOutcomeHint.description }}</span>
            </div>

            <div v-if="shouldShowReviewPhotoUpload" class="form-item">
              <label>问题复核照片 <span class="optional-field-tag">选填</span></label>
              <InspectionPhotoUpload ref="reviewPhotoUploadRef" v-model="actionForm.reviewPhotoFile" id-prefix="review-photo"
                label="问题复核照片" :disabled="submittingAction"
                :active="actionDrawer.visible && !previewState.visible && !standardDetailState.visible"
                @notify="showActionToast" @busy-change="reviewPhotoProcessing = $event" />
            </div>
            <div v-else class="drawer-photo-skip-note">
              请先选择问题复核结果，问题复核照片为选填，不上传也可以提交。
            </div>
          </template>

          <StationLocationReminder ref="stationLocationRef" :locator="stationLocator" />
          <div class="drawer-actions">
            <button v-if="!reviewIsReadOnly(actionDrawer.item)" class="btn btn-primary" type="button" @click="submitAction" :disabled="submittingAction || reviewPhotoProcessing">
              <span v-if="submittingAction" class="submit-spinner" aria-hidden="true"></span>{{ submittingAction ? '正在提交，请稍候…' : (currentRole === 'station_manager' ? '确认提交整改' : '确认提交复核') }}
            </button>
            <button v-if="actionDrawer.item.can_transfer_to_quality" class="btn btn-secondary" type="button"
              :disabled="submittingAction || reviewPhotoProcessing" @click="openTransferFromReview">转交质安部</button>
            <button v-if="actionDrawer.item.can_transfer_to_field && !reviewIsReadOnly(actionDrawer.item)" class="btn btn-secondary" type="button"
              :disabled="submittingAction || reviewPhotoProcessing" @click="openTransferFromReview">转交盛大现场复核</button>
            <button class="btn btn-secondary" type="button" @click="closeActionDrawer"
              :disabled="submittingAction">{{ reviewIsReadOnly(actionDrawer.item) ? '关闭' : '取消' }}</button>
          </div>

        </div>
      </div>
    </div>

    <InspectionPhotoPreview v-if="previewState.visible" :url="previewState.url"
      :title="previewState.title || '图片预览'" @close="closePreview" />
    <div v-if="standardDetailState.visible" class="image-modal" @click.self="closeStandardDetail">
      <div class="image-modal-content standard-detail-modal">
        <div class="image-modal-header">
          <span>{{ standardDetailState.title }}</span>
          <button class="close-btn" type="button" @click="closeStandardDetail">×</button>
        </div>
        <div class="standard-detail-modal-body">
          <div class="standard-detail-grid">
            <div v-for="entry in standardDetailEntries" :key="`${standardDetailState.title}-${entry.key}`"
              class="standard-detail-card">
              <div class="standard-detail-card-label">{{ entry.label }}</div>
              <div class="standard-detail-card-value multiline-cell">{{ entry.value }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  <Transition name="toast-fade">
    <div v-if="actionMessage" class="queue-action-toast" :class="actionMessageType" :role="actionMessageType === 'error' ? 'alert' : 'status'" aria-live="polite">
      <span class="queue-toast-icon" aria-hidden="true">{{ actionMessageType === 'success' ? '✓' : '!' }}</span>
      <div><strong>{{ actionMessageType === 'success' ? '处理成功' : actionMessageType === 'error' ? '请检查后重试' : '操作提示' }}</strong><p>{{ actionMessage }}</p></div>
      <button type="button" aria-label="关闭提示" @click="actionMessage = ''">×</button>
    </div>
  </Transition>
  </Teleport>
  </div>
  <AppealSubmitDialog v-if="appealItem" :item="appealItem" @close="appealItem = null" @submitted="appealSubmitted" />
</template>

<script setup>
import ChecklistVersionSelect from '@/components/ChecklistVersionSelect.vue'
import ChecklistModeFilter from '@/components/ChecklistModeFilter.vue'
import TableHorizontalNavigator from '@/components/TableHorizontalNavigator.vue'
import NonOilReviewQueueSwitch from '@/components/NonOilReviewQueueSwitch.vue'
import { useRoute, useRouter } from 'vue-router'
import { isSupervisorRole } from '@/utils/roles.js'
import { areaReviewRoles, canSubmitIssueQueue, reviewQueuePerspective } from '@/utils/issueQueueAccess.js'
import AppealSubmitDialog from '../../components/AppealSubmitDialog.vue'
import StationLocationReminder from '@/components/StationLocationReminder.vue'
import { createMobileStationLocator } from '@/utils/mobileStationLocation'
import InspectionPhotoUpload from '../../components/InspectionPhotoUpload.vue'
import InspectionPhotoPreview from '../../components/InspectionPhotoPreview.vue'
import WorkflowDeadline from '../../components/WorkflowDeadline.vue'
import { isUnableRectification, rectificationResultLabel, isReviewReturned, reviewOptionsFor, reviewOptionLabel, reviewAllowsPhoto, rectificationDraftFor, rectificationReturnKind, rectificationReturnNotices } from '../../utils/issueWorkflow'
import FilterMultiSelect from '../../components/FilterMultiSelect.vue'
import { reviewFilterDefinitions, mobileReviewFilterDefinitions, mobileReviewFilters, emptyReviewFilters, matchesMyIssue, reviewRequestParams } from '../../utils/myIssueFilters'
import IssueFlowTimeline from '../../components/IssueFlowTimeline.vue'
import FilterSummary from '@/components/FilterSummary.vue'
import { buildFilterSummary } from '@/utils/filterSummary'
import { computed, ref, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { captureIssueListPosition, restoreIssueListPosition } from '@/utils/myIssueViewport'
import { createTableFullscreen } from '@/utils/tableFullscreen'
import axios from 'axios'
import {
  clearFileInputsById,
  prepareImagePreview,
  revokeObjectUrl
} from '@/utils/imageUpload'
import {
  getStandardDetailPreview,
  parseStandardDetailText
} from '@/utils/standardDetail'

const isInspectionSigned = (item) => {
  const status = String(
    item?.inspection_sign_status ??
    item?.sign_status ??
    item?.inspection_status ??
    item?.table_sign_status ??
    ''
  ).trim()
  return status === '已签名确认'
}

const router = useRouter()
const route = useRoute()
const appealItem = ref(null)
const expiredAppeals = ref(new Set())
const appealDeadlineKey = item => `${item.id}:${item.appeal_deadline_ms}`
const appealExpired = item => item.appeal_deadline_enabled !== false && Boolean(item.appeal_deadline_ms) && (Number(item.appeal_deadline_ms) <= Number(item.server_now_ms) || expiredAppeals.value.has(appealDeadlineKey(item)))
const appealSubmitted = () => {
  appealItem.value = null
  window.dispatchEvent(new Event('my-pending-rectification-refresh'))
  router.push({ path: '/inspection/appeals', query: { submitted: '1' } })
}


const props = defineProps({ queue: { type: String, required: true } })
const accountRole = localStorage.getItem('user_role') || ''
const isSupervisionPerspective = isSupervisorRole(accountRole)
const reviewDepartments = {
  quality_safety: '质安部', development_plan: '发展计划部', oil_gas: '油气事业部',
  non_oil: '非油事业部', area: '片区', finance: '财务部',
}
const reviewDepartment = ref('')
const isNonOilDepartmentQueue = computed(() => props.queue === 'review' && accountRole === 'non_oil')
const nonOilQueueView = ref('')
const nonOilWaitingCounts = ref({})
const nonOilQueueTitle = computed(() => ({
  area: '等待片区复核', field: '等待盛大复核',
})[nonOilQueueView.value] || '待我处理')
// Shared UI follows the independent route, not the user's role.
const currentRole = computed(() => props.queue === 'rectification' ? 'station_manager' : accountRole)
let queuePermissions = {}
try { queuePermissions = JSON.parse(localStorage.getItem('permissions') || '{}') } catch { /* Server remains authoritative. */ }
const canSubmitQueue = computed(() => !reviewDepartment.value && canSubmitIssueQueue(accountRole, queuePermissions, props.queue))
const reviewIsReadOnly = item => Boolean(reviewDepartment.value || item?.review_read_only ||
  (item?.non_oil_review_stage && (!item.review_can_act || !canSubmitQueue.value)))
const isNonOilPreliminary = item => ['area', 'field'].includes(item?.non_oil_review_stage)
const availableReviewOptions = item => reviewOptionsFor(item.rectification_result)
  .filter(result => item.non_oil_review_stage !== 'area_return' || isReviewReturned(result))
const nonOilStageLabel = item => ({
  area: '等待片区复核', department: '等待非油事业部终审', field: '等待盛大现场复核',
  area_return: '非油事业部已驳回 · 待片区退回站点',
})[item?.non_oil_review_stage] || ''
const reviewActionText = item => reviewIsReadOnly(item) ? '查看整改与流转' : ({
  area: '提交片区复核', department: '提交终审', field: '提交现场复核',
  area_return: '退回站点整改',
})[item?.non_oil_review_stage] || '提交复核'
const queueScopeLabel = computed(() => props.queue === 'rectification' ? '本站待整改' :
  reviewDepartments[reviewDepartment.value] || reviewQueuePerspective(accountRole))
const myIssuesEmptyTitle = computed(() => isNonOilDepartmentQueue.value ? `没有符合条件的「${nonOilQueueTitle.value}」事项`
  : currentRole.value === 'station_manager' ? '当前没有待整改问题' : '当前没有待复核问题')
const myIssuesEmptyDescription = computed(() => (
  currentRole.value === 'station_manager'
    ? '目前没有需要你提交整改反馈的问题，后续新任务会在这里集中出现。'
    : isNonOilDepartmentQueue.value ? '可调整筛选条件，或切换到其他复核清单。'
      : reviewDepartment.value ? '这个视角没有符合条件的待复核事项。可调整筛选条件，或切换待办视角。'
      : accountRole === 'quality_safety' ? '当前没有符合筛选条件的转交事项；督导中心转交后会在这里显示。'
      : '当前可见范围内没有待复核问题，站点提交整改后符合范围的事项会自动进入这里。'
))
const loading = ref(false)
const submittingAction = ref(false)
const stationLocationRef = ref(null)
const stationLocator = createMobileStationLocator()
const issues = ref([])
const pageRef = ref(null)
let actionListPosition = null
const isReturnedForRectification = (item) => Boolean(rectificationReturnKind(item))
const returnTitle = (item) => item?.appeal_rejected
  ? item.appeal_timed_out ? '申诉审核超时，系统已拒绝申诉，请继续整改（不可再次申诉）' : `${item.appeal_rejected_by_stage || '上级'}未通过申诉，请继续整改（不可再次申诉）`
  : '上一轮整改未通过复核'
const returnTime = (item) => `退回时间：${(item?.appeal_rejected ? item.appeal_rejected_at : item?.review_at) || '未记录'}`
const reviewReturnReason = (item) => String((item?.appeal_rejected ? item.appeal_rejection_reason : item?.review_note) || '').trim()
  || (item?.appeal_rejected ? '申诉驳回原因暂未读取到，请查看问题流转记录并继续整改。' : '复核人员未填写问题复核说明，请重新核对问题并提交整改。')
const issueStatusLabel = (item) => item?.appeal_rejected ? '申诉驳回 · 待整改' : isReturnedForRectification(item) ? '整改退回' : (item?.status || '暂无')
const issueStatusClass = (item) => isReturnedForRectification(item) ? 'status-tag returned' : statusClass(item?.status)
const returnNotices = computed(() => rectificationReturnNotices(issues.value))
const returnedRectificationCount = computed(() => returnNotices.value.reduce((total, notice) => total + notice.count, 0))
const regionSelectRef = ref(null)
const stationSelectRef = ref(null)
const inspectionTableSelectRef = ref(null)
const columnSettingsRef = ref(null)

const dropdownVisible = ref({
  region: false,
  station: false,
  inspectionTableName: false
})

const filters = ref(currentRole.value === 'station_manager' ? { region: '', station: '', inspectionTableName: '' } : emptyReviewFilters())
const notificationIssueId = ref('')
const isReviewQueue = computed(() => currentRole.value !== 'station_manager')
const appliedFilters = ref(JSON.parse(JSON.stringify(filters.value)))
const serverTotal = ref(0), listError = ref(''), optionsError = ref(''), optionsLoading = ref(false)
const serverOptions = ref({})
const scopeTables = ref([])
let listController, optionsController, listSequence = 0, initialized = false, acceptingPage = false

const isMobileView = ref(false)
const isMobileReview = computed(() => isMobileView.value && isReviewQueue.value)
const visibleReviewFilterDefinitions = computed(() => isMobileReview.value ? mobileReviewFilterDefinitions : reviewFilterDefinitions)
const showMobileFilters = ref(false)
const columnSettingsOpen = ref(false)
const tableCardRef = ref(null), tableScrollRef = ref(null), overlayHostRef = ref(null), tableFullscreen = ref(false)
const tableZoom = ref(1)
function handleFullscreenKey(event) {
  if (event.key === 'Escape' && columnSettingsOpen.value) {
    columnSettingsOpen.value = false
    return
  }
  if (event.key === 'Escape' && transferItem.value) {
    if (!transferring.value) transferItem.value = null
    return
  }
  if (event.key === 'Escape' && tableFullscreen.value && !document.fullscreenElement && !actionDrawer.value.visible && !previewState.value.visible && !standardDetailState.value.visible && !flowDialog.value) exitTableFullscreen()
}

const MY_ISSUES_COLUMNS_STORAGE_KEY = 'my_issues_visible_columns_v1'
const MY_ISSUES_MOBILE_STATION_STORAGE_KEY = 'my_issues_mobile_station_filter_v1'
const myIssueColumnDefinitions = [
  { key: 'id', label: 'ID', group: '基础信息', width: 72 },
  { key: 'month', label: '检查月度', group: '基础信息', width: 104 },
  { key: 'time', label: '检查时间', group: '基础信息', width: 148 },
  { key: 'issue_category', label: '巡检问题类别', group: '基础信息', width: 128 },
  { key: 'region', label: '站点所属地', group: '基础信息', width: 126 },
  { key: 'station', label: '站点', group: '基础信息', width: 150 },
  { key: 'inspection_table_name', label: '检查表', group: '规范问题', width: 146 },
  { key: 'inspection_sign_status', label: '检查表签名状态', group: '规范问题', width: 136 },
  { key: 'standard_id', label: '规范ID', group: '规范问题', width: 150 },
  { key: 'standard_detail', label: '规范详情', group: '规范问题', width: 250 },
  { key: 'description', label: '问题描述', group: '规范问题', width: 250 },
  { key: 'issue_photo', label: '问题照片', group: '规范问题', width: 104 },
  { key: 'rectification_result', label: '站点整改结果', group: '整改复核', width: 136 },
  { key: 'rectification_note', label: '站点反馈整改说明', group: '整改复核', width: 210 },
  { key: 'rectification_at', label: '整改时间', group: '整改复核', width: 148 },
  { key: 'rectification_photo', label: '站点反馈整改照片', group: '整改复核', width: 120 },
  { key: 'review_result', label: '问题复核结果', group: '整改复核', width: 136 },
  { key: 'review_note', label: '问题复核说明', group: '整改复核', width: 210 },
  { key: 'reviewer', label: '问题复核人员', group: '整改复核', width: 190 },
  { key: 'review_at', label: '问题复核时间', group: '整改复核', width: 148 },
  { key: 'review_photo', label: '问题复核照片', group: '整改复核', width: 120 },
  { key: 'status', label: '问题状态', group: '状态操作', width: 210 },
  { key: 'action', label: '操作', group: '状态操作', width: 128 }
]
const defaultMyIssueColumnKeys = new Set([
  'id',
  ...(isReviewQueue.value ? ['month', 'region'] : []),
  'time',
  'station',
  'inspection_table_name',
  'standard_id',
  'standard_detail',
  'description',
  'issue_photo',
  'rectification_result',
  'rectification_note',
  'rectification_at',
  'rectification_photo',
  ...(isReviewQueue.value ? [] : ['review_photo']),
  'status',
  'action'
])

const buildDefaultMyIssueColumnVisibility = () => Object.fromEntries(
  myIssueColumnDefinitions.map((column) => [column.key, defaultMyIssueColumnKeys.has(column.key)])
)

const loadMyIssueColumnVisibility = () => {
  try {
    const parsed = JSON.parse(localStorage.getItem(MY_ISSUES_COLUMNS_STORAGE_KEY) || '{}')
    const oldDefaultKeys = new Set([...defaultMyIssueColumnKeys].filter(key => !['month', 'region'].includes(key)).concat('review_photo'))
    const wasOldDefault = myIssueColumnDefinitions.every(column => parsed[column.key] === oldDefaultKeys.has(column.key))
    if (wasOldDefault) return buildDefaultMyIssueColumnVisibility()
    return Object.fromEntries(
      myIssueColumnDefinitions.map((column) => [
        column.key,
        typeof parsed[column.key] === 'boolean'
          ? parsed[column.key]
          : defaultMyIssueColumnKeys.has(column.key)
      ])
    )
  } catch {
    return buildDefaultMyIssueColumnVisibility()
  }
}

const myIssueColumnVisibility = ref(loadMyIssueColumnVisibility())

const filteredData = computed(() => isReviewQueue.value ? issues.value : issues.value.filter(item => matchesMyIssue(item, filters.value)))
const resultTotal = computed(() => isReviewQueue.value ? serverTotal.value : filteredData.value.length)

const visibleMyIssueColumns = computed(() => (
  myIssueColumnDefinitions.filter((column) => myIssueColumnVisibility.value[column.key])
))
const myIssueTableMinWidth = computed(() => Math.max(980, 96 + visibleMyIssueColumns.value.reduce((total, column) => total + column.width, 0)))
const fullscreenController = createTableFullscreen({ active: tableFullscreen, zoom: tableZoom, target: tableCardRef,
  minWidth: myIssueTableMinWidth, nextTick, window, document })
const { exit: exitTableFullscreen, toggle: toggleTableFullscreen, change: handleFullscreenChange,
  fit: setAutoTableZoom, restoreZoom: applyRememberedOrAutoTableZoom, rememberZoom: rememberTableZoom,
  beginPreservation: beginFullscreenDomPreservation, finishPreservation: finishFullscreenDomPreservation } = fullscreenController
watch(myIssueTableMinWidth, () => { if (tableFullscreen.value) setAutoTableZoom() })
const myIssueTableColspan = computed(() => Math.max(1, visibleMyIssueColumns.value.length))
const groupedMyIssueColumns = computed(() => {
  const groups = []
  myIssueColumnDefinitions.forEach((column) => {
    let group = groups.find((item) => item.name === column.group)
    if (!group) {
      group = { name: column.group, columns: [] }
      groups.push(group)
    }
    group.columns.push(column)
  })
  return groups
})

const regionOptions = computed(() => uniqueSortedOptions(isReviewQueue.value ? serverOptions.value.regions || [] : issues.value.map((item) => item.region)))
const stationOptions = computed(() => uniqueSortedOptions(isReviewQueue.value ? serverOptions.value.stations || [] : issues.value.map((item) => item.station)))
const inspectionTableOptions = computed(() => uniqueSortedOptions(isReviewQueue.value ? serverOptions.value.inspection_tables || [] : issues.value.map((item) => item.inspection_table_name)))

const reviewMultiOptions = computed(() => ({
  region: regionOptions.value, station: stationOptions.value, inspectionTableName: inspectionTableOptions.value,
  inspector: uniqueSortedOptions(isReviewQueue.value ? serverOptions.value.inspectors || [] : issues.value.map(item => item.inspector))
}))
const filteredRegionOptions = computed(() => filterOptionByKeyword(regionOptions.value, filters.value.region))
const filteredStationOptions = computed(() => filterOptionByKeyword(stationOptions.value, filters.value.station))
const filteredInspectionTableOptions = computed(() => filterOptionByKeyword(inspectionTableOptions.value, filters.value.inspectionTableName))


const filterSummaryFields = computed(() => buildFilterSummary(
  currentRole.value === 'station_manager' ? [["region","站点所属地"],["station","站点名称"],["inspectionTableName","检查表"]] : visibleReviewFilterDefinitions.value,
  filters.value, isReviewQueue.value ? appliedFilters.value : filters.value
))
const filterFieldState = (key) => filterSummaryFields.value.find((item) => item.key === key)?.state || 'empty'

const activeFilterCount = computed(() => filterSummaryFields.value.filter((item) => item.value).length)

const pageSizeOptions = computed(() => isMobileView.value ? [5, 10, 20] : [20, 50, 100])

const page = ref(1)
const pageSize = ref(20)

const totalPage = computed(() => Math.max(1, Math.ceil(resultTotal.value / pageSize.value)))

const paginatedData = computed(() => {
  if (isReviewQueue.value) return issues.value
  const start = (page.value - 1) * pageSize.value
  return filteredData.value.slice(start, start + pageSize.value)
})

const visiblePageNumbers = computed(() => {
  const maxVisible = 7
  const total = totalPage.value
  if (total <= maxVisible) {
    return Array.from({ length: total }, (_item, index) => index + 1)
  }
  const half = Math.floor(maxVisible / 2)
  let start = Math.max(1, page.value - half)
  let end = Math.min(total, start + maxVisible - 1)
  start = Math.max(1, end - maxVisible + 1)
  return Array.from({ length: end - start + 1 }, (_item, index) => start + index)
})

const mobilePageNumbers = computed(() => (
  isReviewQueue.value ? visiblePageNumbers.value : Array.from({ length: totalPage.value }, (_item, index) => index + 1)
))

watch(filters, () => {
  if (!isReviewQueue.value) page.value = 1
}, { deep: true })
watch([page, pageSize], (_next, previous) => {
  if (acceptingPage) return
  if (_next[1] !== previous[1]) { acceptingPage = true; page.value = 1; acceptingPage = false }
  if (isReviewQueue.value && initialized) fetchMyIssues()
  if (tableFullscreen.value) tableScrollRef.value?.scrollTo({ top: 0, left: tableScrollRef.value.scrollLeft, behavior: 'smooth' })
}, { flush: 'sync' })

watch(totalPage, (value) => {
  if (!isReviewQueue.value && page.value > value) {
    page.value = value
  }
})

const normalizedKeyword = (value) => String(value || '').trim().toLowerCase()

const uniqueSortedOptions = (values) => {
  return [...new Set(values.map((item) => String(item || '').trim()).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'))
}

const filterOptionByKeyword = (options, keyword) => {
  const normalized = normalizedKeyword(keyword)
  return options.filter((item) => !normalized || normalizedKeyword(item).includes(normalized))
}

const saveMyIssueColumnVisibility = () => {
  localStorage.setItem(MY_ISSUES_COLUMNS_STORAGE_KEY, JSON.stringify(myIssueColumnVisibility.value))
}

const isMyIssueColumnVisible = (key) => myIssueColumnVisibility.value[key] !== false

const toggleMyIssueColumn = (key) => {
  myIssueColumnVisibility.value = {
    ...myIssueColumnVisibility.value,
    [key]: !isMyIssueColumnVisible(key)
  }

  if (visibleMyIssueColumns.value.length === 0) {
    myIssueColumnVisibility.value = {
      ...myIssueColumnVisibility.value,
      [key]: true
    }
  }

  saveMyIssueColumnVisibility()
}

const showAllMyIssueColumns = () => {
  myIssueColumnVisibility.value = Object.fromEntries(
    myIssueColumnDefinitions.map((column) => [column.key, true])
  )
  saveMyIssueColumnVisibility()
}

const applyDefaultMyIssueColumns = () => {
  myIssueColumnVisibility.value = buildDefaultMyIssueColumnVisibility()
  saveMyIssueColumnVisibility()
}

const resetMyIssueColumns = () => {
  applyDefaultMyIssueColumns()
}

const applyCompactMyIssueColumns = () => {
  const compact = new Set(['id', 'station', 'inspection_table_name', 'description', 'rectification_result', 'status', 'action'])
  myIssueColumnVisibility.value = Object.fromEntries(myIssueColumnDefinitions.map(({ key }) => [key, compact.has(key)]))
  saveMyIssueColumnVisibility()
}

const toggleColumnSettings = () => {
  columnSettingsOpen.value = !columnSettingsOpen.value
}

const myIssueCategoryLabel = () => {
  return currentRole.value === 'station_manager' ? '待整改问题' : '待复核问题'
}

const getMobileStationStorageKey = () => {
  const userId = localStorage.getItem('user_id') || 'anonymous'
  return `${MY_ISSUES_MOBILE_STATION_STORAGE_KEY}:${userId}:${currentRole.value || 'unknown'}`
}

const restoreMobileStationFilter = () => {
  if (!isMobileView.value) return
  const remembered = String(localStorage.getItem(getMobileStationStorageKey()) || '').trim()
  if (currentRole.value === 'station_manager') filters.value.station = remembered
  else {
    try { filters.value.station = remembered.startsWith('[') ? JSON.parse(remembered) : remembered ? [remembered] : [] }
    catch { filters.value.station = [] }
  }
}

const rememberMobileStationFilter = (value) => {
  if (!isMobileView.value) return
  const station = Array.isArray(value) ? (value.length ? JSON.stringify(value) : '') : String(value || '').trim()
  if (station) {
    localStorage.setItem(getMobileStationStorageKey(), station)
  } else {
    localStorage.removeItem(getMobileStationStorageKey())
  }
}

const reviewLocationHint = ref('')
const reviewLocating = ref(false)
let reviewLocationRequest
function cancelReviewLocation() {
  reviewLocationRequest?.abort()
  reviewLocationRequest = null
  reviewLocating.value = false
  reviewLocationHint.value = ''
}

watch(() => filters.value.station, value => {
  cancelReviewLocation()
  if (!notificationIssueId.value) rememberMobileStationFilter(value)
}, { deep: true, flush: 'sync' })
watch([reviewDepartment, nonOilQueueView, notificationIssueId], cancelReviewLocation, { flush: 'sync' })

async function locateReviewStation(retry = false) {
  if (!isMobileReview.value || notificationIssueId.value) return
  cancelReviewLocation()
  const request = new AbortController()
  reviewLocationRequest = request
  reviewLocating.value = true
  const sequence = listSequence
  const { match, reason } = await stationLocator.findNearest(request.signal, retry)
  if (request.signal.aborted) return
  reviewLocationRequest = null
  reviewLocating.value = false
  if (!initialized || !isMobileReview.value || notificationIssueId.value || listSequence !== sequence || actionDrawer.value.visible) return
  if (!match) {
    const fallback = filters.value.station.length ? (retry ? '已保留所选站点' : '已沿用上次站点') : '可手动选择站点'
    reviewLocationHint.value = `${reason}，${fallback}。`
    return
  }
  const name = match.station.station_name
  filters.value.station = [name]
  reviewLocationHint.value = `已按定位筛选，距离约 ${Math.round(match.distance)} 米`
  if (appliedFilters.value.station.length === 1 && appliedFilters.value.station[0] === name) return
  appliedFilters.value = { ...appliedFilters.value, station: [name] }
  acceptingPage = true; page.value = 1; acceptingPage = false
  fetchMyIssues()
}

const resetFilters = () => {
  filters.value = isMobileReview.value
    ? { ...filters.value, station: [], checklistMode: '', inspectionTableName: [], keyword: '' }
    : currentRole.value === 'station_manager' ? { region: '', station: '', inspectionTableName: '' } : emptyReviewFilters()
  if (isMobileView.value) {
    localStorage.removeItem(getMobileStationStorageKey())
  }
  closeAllDropdowns()
}

const prevPage = () => {
  if (page.value > 1) page.value -= 1
}

const nextPage = () => {
  if (page.value < totalPage.value) page.value += 1
}

const goToPage = (targetPage) => {
  const nextPage = Number(targetPage)
  if (Number.isNaN(nextPage)) return
  page.value = Math.min(Math.max(nextPage, 1), totalPage.value)
}

const previewState = ref({
  visible: false,
  url: '',
  title: ''
})

const preview = (url, title) => {
  previewState.value = {
    visible: true,
    url,
    title
  }
}

const closePreview = () => {
  previewState.value = {
    visible: false,
    url: '',
    title: ''
  }
}

const standardDetailState = ref({
  visible: false,
  title: '',
  content: ''
})

const standardDetailEntries = computed(() => {
  return parseStandardDetailText(standardDetailState.value.content)
})

const openStandardDetail = (item) => {
  standardDetailState.value = {
    visible: true,
    title: `规范详情｜${item.inspection_table_name || '未命名检查表'}｜${item.standard_id || '暂无'}`,
    content: item.standard_detail_text || '暂无规范详情'
  }
}

const closeStandardDetail = () => {
  standardDetailState.value = {
    visible: false,
    title: '',
    content: ''
  }
}


const openFilterDropdown = (key) => {
  dropdownVisible.value[key] = true
}

const selectFilterOption = (key, value) => {
  filters.value[key] = value
  dropdownVisible.value[key] = false
  if (key === 'station') {
    rememberMobileStationFilter(value)
  }
}

const closeAllDropdowns = () => {
  dropdownVisible.value = {
    region: false,
    station: false,
    inspectionTableName: false
  }
}

const handleClickOutside = (event) => {
  if (regionSelectRef.value && !regionSelectRef.value.contains(event.target)) {
    dropdownVisible.value.region = false
  }
  if (stationSelectRef.value && !stationSelectRef.value.contains(event.target)) {
    dropdownVisible.value.station = false
  }
  if (inspectionTableSelectRef.value && !inspectionTableSelectRef.value.contains(event.target)) {
    dropdownVisible.value.inspectionTableName = false
  }
  if (columnSettingsRef.value && !columnSettingsRef.value.contains(event.target)) {
    columnSettingsOpen.value = false
  }
}

const actionDrawer = ref({
  visible: false,
  item: null
})

const flowDialog = ref(null)
const openFlowDialog = (item) => {
  flowDialog.value = item
  fetchIssueFlowHistory(item.id)
}
const closeFlowDialog = () => {
  flowDialog.value = null
  flowHistoryRequestSequence += 1
}
const showFlowPhoto = (event) => preview(resolveImage(event.photo_path), `${event.action_label}照片`)

const flowHistory = ref({
  loading: false,
  error: '',
  events: []
})
let flowHistoryRequestSequence = 0

const actionForm = ref({
  rectificationResult: '',
  rectificationNote: '',
  rectificationPhotoFile: null,
  rectificationPhotoPreview: '',
  reviewResult: '',
  reviewNote: '',
  reviewPhotoFile: null
})

const shouldShowRectificationPhotoUpload = computed(() => actionForm.value.rectificationResult === '已整改')
const shouldShowReviewPhotoUpload = computed(() => reviewAllowsPhoto(actionForm.value.reviewResult))
const reviewOutcomeHint = computed(() => {
  const stage = actionDrawer.value.item?.non_oil_review_stage
  if (actionForm.value.reviewResult && (stage === 'field' || (!isReviewReturned(actionForm.value.reviewResult) && isNonOilPreliminary(actionDrawer.value.item)))) {
    return { type: 'closed', title: '交非油事业部终审', description: '本轮意见将独立留痕，问题仍为待复核，最终结论由非油事业部提交。' }
  }
  if (actionForm.value.reviewResult && stage === 'department' && isReviewReturned(actionForm.value.reviewResult)) {
    return { type: 'returned', title: '交所属片区退回站点', description: '本次驳回先流转至片区，仍为待复核；片区确认退回后，站点才会收到重新整改任务。' }
  }
  if (actionForm.value.reviewResult === '通过站级无法整改') return { type: 'closed', title: '通过站级无法整改申请', description: '问题将结束流转，最终状态为站级无法整改。问题复核照片选填。' }
  if (isReviewReturned(actionForm.value.reviewResult)) {
    return {
      type: 'returned',
      title: '将退回站经理重新整改',
      description: '提交后该问题重新进入待整改，站经理再次提交后会回到待复核。' + (reviewAllowsPhoto(actionForm.value.reviewResult) ? '问题复核照片选填，可用于说明退回原因。' : '')
    }
  }
  if (actionForm.value.reviewResult === '整改通过') {
    return {
      type: 'closed',
      title: '将完成问题闭环',
      description: '本次问题复核照片为选填，可不上传；提交后问题将变为已闭环。'
    }
  }

  return null
})

const actionMessage = ref('')
const actionMessageType = ref('info')
let actionMessageTimer = null

const resolveImage = (path) => {
  if (!path) return ''
  if (path.startsWith('http')) return path
  const normalizedPath = String(path).startsWith('/') ? path.slice(1) : path
  return `/storage/${normalizedPath}`
}



const reviewQueueParams = () => reviewDepartment.value ? { review_department: reviewDepartment.value } :
  nonOilQueueView.value ? { review_view: nonOilQueueView.value } : {}

const fetchMyIssues = async ({ preserveList = false } = {}) => {
  const userId = localStorage.getItem('user_id') || ''
  if (!userId) {
    showActionToast('当前登录信息缺失，请重新登录。', 'error')
    return
  }

  const sequence = ++listSequence
  const preserveFullscreen = beginFullscreenDomPreservation()
  listController?.abort()
  listController = new AbortController()
  listError.value = ''
  if (isReviewQueue.value && !preserveList) issues.value = []
  try {
    // Keep the list mounted after submission so its scroll range cannot collapse.
    loading.value = !preserveList
    const response = await axios.get(isReviewQueue.value ? '/api/my-review-issues' : '/api/my-rectification-issues', {
      params: isReviewQueue.value ? {
        ...reviewRequestParams(isMobileReview.value ? mobileReviewFilters(appliedFilters.value) : appliedFilters.value, page.value, pageSize.value),
        ...(isMobileReview.value ? { issue_id: notificationIssueId.value, keyword: appliedFilters.value.keyword.trim() } : {}),
        ...reviewQueueParams(),
      } : { user_id: userId },
      signal: listController.signal,
    })
    if (sequence !== listSequence) return
    if (isReviewQueue.value) {
      if (!response.data?.success) throw new Error(response.data?.error || '待复核数据格式不正确。')
      issues.value = response.data.items || []
      serverTotal.value = response.data.total || 0
      if (isNonOilDepartmentQueue.value) nonOilWaitingCounts.value = response.data.non_oil_waiting_counts || {}
      acceptingPage = true; page.value = response.data.page || 1; acceptingPage = false
    } else issues.value = response.data || []
  } catch (error) {
    if (sequence !== listSequence || axios.isCancel(error)) return
    listError.value = error?.response?.data?.error || error.message || '获取待办问题失败。'
    showActionToast(listError.value, 'error')
  } finally {
    if (sequence === listSequence) {
      loading.value = false
      if (initialized) await finishFullscreenDomPreservation(preserveFullscreen)
    }
  }
}

const applyFilters = () => {
  if (!isMobileReview.value && filters.value.dateFrom && filters.value.dateTo && filters.value.dateFrom > filters.value.dateTo) {
    showActionToast('开始日期不能晚于结束日期。', 'error'); return
  }
  // Mobile applies only its visible fields, preserving desktop draft/applied conditions.
  appliedFilters.value = JSON.parse(JSON.stringify(isMobileReview.value
    ? { ...appliedFilters.value, station: filters.value.station, checklistMode: filters.value.checklistMode, inspectionTableName: filters.value.inspectionTableName, rectificationResult: filters.value.rectificationResult, keyword: filters.value.keyword }
    : filters.value))
  acceptingPage = true; page.value = 1; acceptingPage = false
  fetchMyIssues()
}

const fetchReviewOptions = async () => {
  if (!isReviewQueue.value) return
  optionsController?.abort()
  const controller = new AbortController()
  optionsController = controller
  optionsLoading.value = true; optionsError.value = ''
  try {
    const { data } = await axios.get('/api/my-review-issues/filter-options', {
      signal: controller.signal, params: reviewQueueParams(),
    })
    if (controller.signal.aborted) return
    if (!data?.success) throw new Error(data?.error)
    serverOptions.value = data.filter_options || {}
    scopeTables.value = data.scope_tables || []
  } catch (error) {
    if (!controller.signal.aborted && !axios.isCancel(error)) optionsError.value = '筛选选项暂未加载成功，请重试。'
  } finally { if (optionsController === controller) optionsLoading.value = false }
}

const switchNonOilQueue = view => {
  if (nonOilQueueView.value === view) return
  nonOilQueueView.value = view
  acceptingPage = true; page.value = 1; acceptingPage = false
  serverOptions.value = {}
  fetchMyIssues()
  fetchReviewOptions()
}

const switchReviewDepartment = department => {
  if (!isSupervisionPerspective || (department && !Object.hasOwn(reviewDepartments, department)) || department === reviewDepartment.value) return
  reviewDepartment.value = department
  scopeTables.value = []
  serverOptions.value = {}
  // An old issue/checklist selection can belong to a different department.
  filters.value = { ...filters.value, id: '', inspectionTableName: [] }
  appliedFilters.value = { ...appliedFilters.value, id: '', inspectionTableName: [] }
  if (notificationIssueId.value) {
    notificationIssueId.value = ''
    clearReviewFocus()
  }
  acceptingPage = true; page.value = 1; acceptingPage = false
  fetchMyIssues()
  fetchReviewOptions()
}

const transferItem = ref(null)
const transferReason = ref('')
const transferReasonInput = ref(null)
const transferError = ref('')
const transferring = ref(false)
const openTransfer = async item => {
  if (reviewIsReadOnly(item) || (!item?.can_transfer_to_field && !item?.can_transfer_to_quality)) return
  transferItem.value = item
  transferReason.value = ''
  transferError.value = ''
  await nextTick()
  transferReasonInput.value?.focus()
}
const openTransferFromReview = () => {
  const item = actionDrawer.value.item
  closeActionDrawer()
  openTransfer(item)
}
const submitTransfer = async () => {
  if (transferring.value || !transferItem.value || !transferReason.value.trim()) return
  const item = transferItem.value
  if (reviewIsReadOnly(item)) return
  const id = item.id
  const position = captureIssueListPosition(pageRef.value, id)
  transferring.value = true
  transferError.value = ''
  try {
    const endpoint = item.can_transfer_to_field ? 'non-oil-field-transfer' : 'review-transfer'
    const payload = { reason: transferReason.value.trim() }
    if (item.can_transfer_to_field) payload.non_oil_review_token = item.non_oil_review_token
    const { data } = await axios.post(`/api/issues/${id}/${endpoint}`, payload)
    transferItem.value = null
    window.dispatchEvent(new Event('my-pending-rectification-refresh'))
    await fetchMyIssues({ preserveList: true })
    fetchReviewOptions()
    await nextTick()
    if (initialized) restoreIssueListPosition(pageRef.value, position)
    showActionToast(data.message || (item.can_transfer_to_field ? '已转交盛大现场复核。' : '已转交质安部。'), 'success')
  } catch (error) {
    transferError.value = error?.response?.data?.error || '转交失败，请稍后重试。'
  } finally {
    transferring.value = false
  }
}

const focusNotifiedReview = value => {
  if (!isReviewQueue.value || typeof value !== 'string' || !/^[1-9][0-9]{0,9}$/.test(value)) return false
  if (reviewDepartment.value) {
    reviewDepartment.value = ''
    scopeTables.value = []
    serverOptions.value = {}
    fetchReviewOptions()
  }
  notificationIssueId.value = value
  filters.value = { ...emptyReviewFilters(), id: value }
  return true
}
const clearReviewFocus = () => {
  const { issue_id: _, ...query } = route.query
  router.replace({ query })
}
watch(() => route.query.issue_id, value => {
  if (!initialized || !isReviewQueue.value) return
  if (focusNotifiedReview(value)) applyFilters()
  else if (notificationIssueId.value) {
    notificationIssueId.value = ''
    filters.value.id = ''
    applyFilters()
  }
})

const fetchIssueFlowHistory = async (issueId) => {
  const requestSequence = ++flowHistoryRequestSequence
  flowHistory.value = {
    loading: true,
    error: '',
    events: []
  }
  try {
    const response = await axios.get(`/api/issues/${issueId}/flow-history`)
    if (requestSequence !== flowHistoryRequestSequence) return
    flowHistory.value = {
      loading: false,
      error: '',
      events: Array.isArray(response.data?.events) ? response.data.events : []
    }
  } catch (error) {
    if (requestSequence !== flowHistoryRequestSequence) return
    flowHistory.value = {
      loading: false,
      error: error?.response?.data?.error || '流转记录读取失败，请稍后重试。',
      events: []
    }
  }
}

const openActionDrawer = (item) => {
  if (!canSubmitQueue.value && !reviewIsReadOnly(item)) {
    showActionToast('当前账号只有查看权限，不能提交处理。', 'error')
    return
  }
  if (currentRole.value === 'station_manager' && !isInspectionSigned(item)) {
    showActionToast('当前问题所属检查表尚未完成站经理签名确认，暂不可提交整改。', 'error')
    return
  }
  clearReviewFile()
  actionListPosition = isReviewQueue.value ? captureIssueListPosition(pageRef.value, item.id) : null
  actionDrawer.value = {
    visible: true,
    item
  }
  actionMessage.value = ''
  actionForm.value = {
    ...rectificationDraftFor(item, resolveImage),
    reviewResult: item.non_oil_review_stage === 'area_return' ? item.review_result : '',
    reviewNote: item.non_oil_review_stage ? '' : item.review_note || '',
    reviewPhotoFile: null
  }
  if (currentRole.value !== 'station_manager') fetchIssueFlowHistory(item.id)
}

const closeActionDrawer = () => {
  flowHistoryRequestSequence += 1
  clearReviewFile()
  revokeObjectUrl(actionForm.value.rectificationPhotoPreview)

  actionDrawer.value = {
    visible: false,
    item: null
  }
  actionMessage.value = ''
  actionMessageType.value = 'info'
  flowHistory.value = {
    loading: false,
    error: '',
    events: []
  }
}

const handleRectificationFileChange = async (event) => {
  const file = event.target.files?.[0]

  if (!file) {
    clearRectificationFile()
    return
  }

  try {
    const prepared = await prepareImagePreview(file)
    actionForm.value.rectificationPhotoFile = prepared.file
    revokeObjectUrl(actionForm.value.rectificationPhotoPreview)
    actionForm.value.rectificationPhotoPreview = prepared.previewUrl
    if (actionMessageTimer) {
      clearTimeout(actionMessageTimer)
      actionMessageTimer = null
    }
    actionMessage.value = ''
    actionMessageType.value = 'info'
  } catch (error) {
    showActionToast(error?.message || '图片处理失败，请更换图片后重试。', 'error')
    clearRectificationFile()
  }
}

const clearRectificationFile = () => {
  actionForm.value.rectificationPhotoFile = null
  revokeObjectUrl(actionForm.value.rectificationPhotoPreview)
  actionForm.value.rectificationPhotoPreview = ''
  clearFileInputsById(['rectification-photo-upload', 'rectification-photo-camera'])
}

const reviewPhotoProcessing = ref(false)
const reviewPhotoUploadRef = ref(null)
const clearReviewFile = () => {
  reviewPhotoUploadRef.value?.clear()
  reviewPhotoProcessing.value = false
  actionForm.value.reviewPhotoFile = null
}

watch(
  () => actionForm.value.rectificationResult,
  (value) => {
    if (isUnableRectification(value)) {
      clearRectificationFile()
    }
  }
)

watch(
  () => actionForm.value.reviewResult,
  (value) => {
    if (!reviewAllowsPhoto(value)) {
      clearReviewFile()
    }
  }
)

const showActionToast = (message, type = 'info') => {
  if (actionMessageTimer) {
    clearTimeout(actionMessageTimer)
    actionMessageTimer = null
  }

  actionMessageType.value = type
  actionMessage.value = message

  actionMessageTimer = setTimeout(() => {
    actionMessage.value = ''
    actionMessageTimer = null
  }, type === 'success' ? 4500 : 6500)
}

const submitAction = async () => {
  if (!actionDrawer.value.item || submittingAction.value || reviewPhotoProcessing.value) return
  if (!canSubmitQueue.value || reviewIsReadOnly(actionDrawer.value.item)) {
    showActionToast('当前账号没有提交处理权限。', 'error')
    return
  }

  const userId = localStorage.getItem('user_id') || ''
  if (!userId) {
    showActionToast('当前登录信息缺失，请重新登录。', 'error')
    return
  }

  try {
    submittingAction.value = true
    if (actionMessageTimer) {
      clearTimeout(actionMessageTimer)
      actionMessageTimer = null
    }
    actionMessage.value = ''
    actionMessageType.value = 'info'

    if (currentRole.value === 'station_manager') {
      if (!actionForm.value.rectificationResult) {
        showActionToast('请选择整改结果。', 'error')
        return
      }
      if (!actionForm.value.rectificationNote.trim()) {
        showActionToast('请填写整改说明。', 'error')
        return
      }
      const rectificationPhotoRequired = shouldShowRectificationPhotoUpload.value
      if (rectificationPhotoRequired && !actionForm.value.rectificationPhotoFile) {
        showActionToast('请上传整改照片。', 'error')
        return
      }

      const formData = new FormData()
      formData.append('user_id', userId)
      formData.append('rectification_result', actionForm.value.rectificationResult)
      formData.append('rectification_note', actionForm.value.rectificationNote)
      if (rectificationPhotoRequired && actionForm.value.rectificationPhotoFile) {
        formData.append('rectification_photo', actionForm.value.rectificationPhotoFile)
      }

      const response = await axios.post(
        `/api/issues/${actionDrawer.value.item.id}/rectification`,
        formData
      )
      await fetchMyIssues()
      window.dispatchEvent(new Event('my-pending-rectification-refresh'))
      closeActionDrawer()
      showActionToast(response.data.message || '整改提交成功。', 'success')
      return
    }

    if (!actionForm.value.reviewResult) {
      showActionToast('请选择问题复核结果。', 'error')
      return
    }
    const item = actionDrawer.value.item
    if (!await stationLocationRef.value.confirm({ id: item.station_id, station_name: item.station,
      longitude: item.station_longitude, latitude: item.station_latitude })) return
    if (actionDrawer.value.item !== item) return

    const formData = new FormData()
    formData.append('user_id', userId)
    formData.append('review_result', actionForm.value.reviewResult)
    formData.append('review_note', actionForm.value.reviewNote)
    if (item.non_oil_review_stage) formData.append('non_oil_review_token', item.non_oil_review_token)
    if (reviewAllowsPhoto(actionForm.value.reviewResult) && actionForm.value.reviewPhotoFile) {
      formData.append('review_photo', actionForm.value.reviewPhotoFile)
    }

    const response = await axios.post(
      `/api/issues/${actionDrawer.value.item.id}/review`,
      formData
    )
    window.dispatchEvent(new Event('my-pending-rectification-refresh'))
    await fetchMyIssues({ preserveList: true })
    closeActionDrawer()
    await nextTick()
    if (initialized) restoreIssueListPosition(pageRef.value, actionListPosition)
    actionListPosition = null
    if (isNonOilDepartmentQueue.value) fetchReviewOptions()
    showActionToast(response.data.message || '复核提交成功。', 'success')
  } catch (error) {
    showActionToast(error?.response?.data?.error || '提交失败，请稍后重试。', 'error')
  } finally {
    submittingAction.value = false
  }
}

const statusClass = (status) => {
  if (status === '待审核') return 'status-tag audit'
  if (status === '待签名') return 'status-tag pending'
  if (status === '待整改') return 'status-tag danger'
  if (status === '待复核') return 'status-tag warning'
  if (status === '已闭环') return 'status-tag success'
  if (status === '站级无法整改') return 'status-tag neutral'
  return 'status-tag'
}

const updateResponsiveState = () => {
  const nextIsMobile = window.matchMedia?.('(max-width: 768px)').matches ?? false
  if (tableFullscreen.value) applyRememberedOrAutoTableZoom()
  if (nextIsMobile === isMobileView.value) return
  if (!nextIsMobile) cancelReviewLocation()
  isMobileView.value = nextIsMobile
  if (nextIsMobile && tableFullscreen.value) exitTableFullscreen()
  pageSize.value = nextIsMobile ? 5 : 20
  if (nextIsMobile) {
    restoreMobileStationFilter()
  }
}

onMounted(() => {
  document.addEventListener('fullscreenchange', handleFullscreenChange)
  document.addEventListener('keydown', handleFullscreenKey)
  document.addEventListener('click', handleClickOutside)
  updateResponsiveState()
  focusNotifiedReview(route.query.issue_id)
  window.addEventListener('resize', updateResponsiveState)
  appliedFilters.value = JSON.parse(JSON.stringify(filters.value))
  initialized = true
  fetchMyIssues()
  fetchReviewOptions()
  locateReviewStation()
})

onBeforeUnmount(() => {
  cancelReviewLocation()
  document.removeEventListener('fullscreenchange', handleFullscreenChange)
  document.removeEventListener('keydown', handleFullscreenKey)
  fullscreenController.dispose()
  listSequence++; listController?.abort(); optionsController?.abort(); initialized = false
  document.removeEventListener('click', handleClickOutside)
  window.removeEventListener('resize', updateResponsiveState)
  if (actionMessageTimer) {
    clearTimeout(actionMessageTimer)
    actionMessageTimer = null
  }
  revokeObjectUrl(actionForm.value.rectificationPhotoPreview)
})
</script>

<style scoped>
.review-station-location {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: #466278;
  font-size: 12px;
}
.review-station-location button {
  flex: none;
  padding: 7px 11px;
  font-size: 13px;
  font-weight: 700;
  background: #effbf8;
  border: 1px solid #a7e4d8;
  border-radius: 10px;
  color: #0f766e;
}
.review-overview { overflow:hidden; border:1px solid #cfdde6; border-radius:18px; background:#fff; }
.review-overview-main { display:flex; justify-content:space-between; align-items:center; gap:24px; padding:24px 28px; color:#fff; background:linear-gradient(112deg,#123552,#216779); }
.review-overview-kicker { color:#b9dce6; font-size:12px; font-weight:600; letter-spacing:.08em; }
.review-overview-main h2 { margin:7px 0 0; font-size:clamp(22px,3vw,30px); }
.review-overview-count { flex:none; min-width:108px; padding:0 0 0 24px; border-left:1px solid #ffffff54; }
.review-overview-count > span { color:#d9edf2; font-size:13px; }
.review-overview-count strong { font-size:34px; line-height:1.15; font-variant-numeric:tabular-nums; }
.review-overview-scope { display:flex; flex-wrap:wrap; align-items:center; gap:8px 14px; padding:16px 28px; background:#f7fafc; }
.review-scope-heading { display:flex; align-items:center; flex-wrap:wrap; gap:8px; color:#163851; }
.review-scope-label,.handoff-badge { padding:3px 8px; border-radius:6px; background:#e5eff5; color:#285777; font-size:12px; }
.review-department-switch {
  display:flex; align-items:center; flex-wrap:wrap; gap:6px 9px; margin-left:auto;
  font-size:13px; font-weight:700; color:#33556d;
}
.review-department-switch select {
  min-height:36px; max-width:100%; padding:5px 10px; border:1px solid #bad8e7;
  border-radius:8px; color:#184565; background:#fff; font:inherit; cursor:pointer;
}
.review-overview-scope .scope-checklists { margin:0; }
.review-overview-scope p { flex-basis:100%; margin:0; color:#425e72; font-size:13px; line-height:1.55; }
.review-scope-details { flex-basis:100%; font-size:13px; color:#285777; }
.review-scope-details summary { cursor:pointer; width:fit-content; }
.review-scope-details .scope-checklists { margin-top:8px; }
.review-handoff-note { display:grid; gap:5px; padding:12px 14px; margin-bottom:12px; border-left:3px solid #367f96; border-radius:7px; background:#eef6fa; color:#264c61; white-space:pre-wrap; overflow-wrap:anywhere; }
.mobile-card-actions .review-handoff-note { width:100%; box-sizing:border-box; }
.review-handoff-note span,.review-handoff-note small { font-size:13px; }
.transfer-panel { max-width:540px; }
@media (max-width:768px) {
  .review-overview-main { padding:16px; gap:12px; }
  .review-overview-count { min-width:0; padding-left:13px; }
  .review-overview-count strong { font-size:27px; }
  .review-overview-scope { padding:12px 16px; }
  .review-department-switch { flex-basis:100%; margin-left:0; justify-content:space-between; }
}
.scope-checklists { display:flex; flex-wrap:wrap; gap:7px; margin:14px 0; max-width:680px; }
.scope-checklists > span { display:inline-flex; align-items:center; gap:5px; padding:6px 10px; border:1px solid #cbdde8; border-radius:8px; background:#eaf3f8; color:#244e69; font-size:12px; font-weight:600; line-height:1.5; }
.scope-checklists small { color:#64748b; font-weight:400; }
.table-view-actions {
  --review-tool-height: 38px;
  --review-tool-font: 13px;
  display:flex; align-items:center; justify-content:flex-end; gap:8px; flex-wrap:wrap;
}
.table-view-actions > .btn, .table-view-actions .column-settings-btn {
  display:inline-flex; align-items:center; gap:6px; height:var(--review-tool-height);
  padding:6px 11px; border-radius:10px; font-size:var(--review-tool-font); font-weight:700;
  line-height:1.3; white-space:nowrap;
}
.mobile-review-queue { padding:10px; }
.review-table-card .table-scroll { max-height:none; overflow-x:auto; }
.review-table-card .table-scroll-wrap { min-width:0; }
.review-table-card .issues-table { width:100%; min-width:var(--review-table-min-width); }
.queue-action-toast { position:fixed; z-index:16000; top:22px; left:50%; transform:translateX(-50%); display:flex; align-items:flex-start; gap:12px; width:max-content; max-width:min(560px,calc(100vw - 32px)); padding:16px 18px; box-sizing:border-box; border:1px solid #bdd9e9; border-radius:12px; box-shadow:0 12px 36px #17384c26; color:#214c68; background:#f2f8fc; }
.queue-action-toast.success { color:#176452; border-color:#a8d4c1; background:#effaf5; }
.queue-action-toast.error { color:#9c3337; border-color:#e6b9bc; background:#fff4f4; }
.queue-action-toast p { margin:5px 0 0; font-size:13px; line-height:1.6; overflow-wrap:anywhere; }
.queue-action-toast button { border:0; background:none; color:inherit; font-size:20px; padding:0 3px; cursor:pointer; }
.queue-toast-icon { display:grid; place-items:center; width:26px; height:26px; flex-shrink:0; border:1px solid currentColor; border-radius:50%; font-weight:700; }
.submit-spinner { display:inline-block; width:13px; height:13px; margin-right:8px; border:2px solid #ffffff66; border-top-color:#fff; border-radius:50%; animation:queue-spin .8s linear infinite; }
@keyframes queue-spin { to { transform:rotate(360deg); } }
@media (prefers-reduced-motion:reduce) { .submit-spinner { animation:none; } }
.queue-hint { margin: 12px 0 0; color: #64748b; font-size: 13px; }
.queue-error { padding: 14px; color: #b42318; }
.queue-progress { display: flex; align-items: center; gap: 14px; padding: 18px; margin-bottom: 16px; color: #265d91; }
.queue-progress .empty-state-orb { flex: 0 0 30px; width: 30px; height: 30px; margin: 0; }
.queue-progress p { margin: 4px 0 0; color: #64748b; font-size: 13px; }
.action-stack { display: flex; flex-direction: column; align-items: stretch; gap: 8px; }
.action-stack .btn.appeal-action { margin: 0; color: #fff; background: #dc3545; border-color: #dc3545; }
.action-stack .btn.appeal-action:hover { background: #bd2433; border-color: #bd2433; }
.action-stack .btn.appeal-action:disabled { background: #e2e8f0; border-color: #cbd5e1; color: #64748b; cursor: not-allowed; }
.review-date-range { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-width: 0; }
.review-date-range input { flex: 1 1 120px; min-width: 0; width: 100%; }

/* --- Consistent page shell and card styles --- */
.page-shell {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.card-surface {
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid #dbe4ee;
  border-radius: 22px;
  box-shadow: 0 16px 36px rgba(15, 23, 42, 0.06);
}

.page-header {
  padding: 24px 28px;
}

.page-kicker {
  display: inline-flex;
  padding: 6px 12px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 700;
  margin-bottom: 14px;
}

.page-header h2 {
  margin: 0;
  font-size: 34px;
  color: #0f172a;
}


.filter-card,
.table-card {
  padding: 20px;
}

.filter-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.filter-kicker {
  display: inline-flex;
  margin-bottom: 8px;
  padding: 5px 10px;
  border-radius: 999px;
  background: #ecfeff;
  color: #0f766e;
  font-size: 12px;
  font-weight: 900;
}

.filter-head h3 {
  margin: 0;
  color: #0f172a;
  font-size: 18px;
}

.filter-head-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.active-filter-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  padding: 0 11px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 900;
}

.mobile-filter-toggle {
  display: none;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(200px, 1fr));
  gap: 16px;
}

.filter-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.filter-item-wide {
  grid-column: span 2;
  min-width: 0;
}

.search-select {
  position: relative;
}

.search-select input {
  width: 100%;
}

.search-select-dropdown {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  max-height: 240px;
  overflow-y: auto;
  background: #fff;
  border: 1px solid #dbe4ee;
  border-radius: 14px;
  box-shadow: 0 14px 30px rgba(15, 23, 42, 0.12);
  z-index: 200;
}

.search-select-option {
  padding: 10px 12px;
  cursor: pointer;
  border-bottom: 1px solid #eef2f7;
}

.search-select-option:last-child {
  border-bottom: none;
}

.search-select-option:hover {
  background: #f8fafc;
}

.search-select-empty {
  padding: 12px;
  color: #64748b;
  font-size: 13px;
}

.option-main {
  font-size: 14px;
  color: #0f172a;
}

.filter-item label,
.form-item label {
  font-size: 14px;
  font-weight: 700;
  color: #374151;
}

.filter-item input,
.filter-item select,
.form-item input,
.form-item select,
.form-item textarea {
  width: 100%;
  border: 1px solid #d1d5db;
  border-radius: 12px;
  padding: 0 14px;
  font-size: 14px;
  color: #111827;
  background: #fff;
}

.filter-item input,
.filter-item select,
.form-item input,
.form-item select {
  height: 44px;
}

.form-item textarea {
  min-height: 112px;
  padding: 12px 14px;
  resize: vertical;
  line-height: 1.7;
}

.filter-actions,
.drawer-actions {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(240px, 1fr));
  gap: 16px;
}

.summary-grid-station {
  grid-template-columns: repeat(3, minmax(220px, 1fr));
}

.summary-card {
  padding: 20px;
}

.summary-card-danger {
  border-color: #fecaca;
  background: linear-gradient(180deg, #fff7f7 0%, #fff 100%);
}

.summary-value-returned {
  color: #be123c;
}

.summary-label {
  color: #6b7280;
  font-size: 14px;
  margin-bottom: 10px;
}

.summary-value {
  font-size: 34px;
  font-weight: 800;
  color: #111827;
  line-height: 1;
  margin-bottom: 8px;
}

.summary-value-small {
  font-size: 24px;
}

.summary-desc {
  color: #6b7280;
  font-size: 14px;
  line-height: 1.6;
}

.return-overview-alert {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 18px 20px;
  border-color: #fecdd3;
  background:
    radial-gradient(circle at 100% 0%, rgba(244, 63, 94, 0.12), transparent 34%),
    linear-gradient(135deg, #fff1f2 0%, #fff 72%);
}

.return-overview-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: #be123c;
  color: #fff;
  font-size: 24px;
  font-weight: 900;
  box-shadow: 0 10px 22px rgba(190, 18, 60, 0.2);
  flex: 0 0 auto;
}

.return-overview-copy {
  min-width: 0;
}

.return-overview-kicker {
  margin-bottom: 4px;
  color: #be123c;
  font-size: 11px;
  font-weight: 900;
  letter-spacing: 0.12em;
}

.return-overview-copy h3 {
  margin: 0;
  color: #881337;
  font-size: 18px;
}

.return-overview-copy p {
  margin: 6px 0 0;
  color: #9f1239;
  font-size: 13px;
  line-height: 1.7;
}

.return-overview-alert.is-appeal-return {
  border-color: #fed7aa;
  background: radial-gradient(circle at 100% 0%, #f59e0b18, transparent 34%), linear-gradient(135deg, #fff7ed, #fff 72%);
}
.is-appeal-return .return-overview-icon { background: #b45309; box-shadow: 0 10px 22px #b4530926; }
.is-appeal-return .return-overview-kicker,
.is-appeal-return .return-overview-copy p { color: #9a4a0d; }
.is-appeal-return .return-overview-copy h3 { color: #78350f; }

.mobile-issue-list {
  display: none;
}

.mobile-pagination-bar {
  display: none;
}

.mobile-issue-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mobile-issue-card {
  padding: 16px;
}

.mobile-issue-card.is-review-returned {
  border-color: #fecdd3;
  box-shadow: 0 12px 28px rgba(190, 18, 60, 0.09);
}

.mobile-card-head {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 14px;
}

.mobile-card-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.mobile-card-category {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 5px 10px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 800;
}

.mobile-card-code {
  font-size: 13px;
  color: #64748b;
}

.mobile-card-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.mobile-card-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.mobile-card-row span {
  font-size: 12px;
  color: #64748b;
  flex-shrink: 0;
}

.mobile-card-row strong,
.mobile-card-value {
  font-size: 14px;
  color: #0f172a;
  text-align: right;
}

.mobile-card-row strong,
.mobile-card-value.is-emphasized,
.is-review-card .mobile-card-text {
  font-weight: 700;
}

.mobile-card-value {
  min-width: 0;
  overflow-wrap: anywhere;
  font-weight: 400;
}

.mobile-card-row-top {
  align-items: flex-start;
}

.mobile-card-text {
  flex: 1;
  font-size: 14px;
  line-height: 1.7;
  color: #334155;
  text-align: right;
}

.mobile-review-return-notice {
  margin-top: 4px;
  padding: 13px 14px;
  border: 1px solid #fecdd3;
  border-radius: 15px;
  background: linear-gradient(135deg, #fff1f2 0%, #fff 100%);
}

.mobile-review-return-head,
.mobile-review-return-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.mobile-review-return-head strong {
  color: #9f1239;
  font-size: 14px;
}

.mobile-review-return-head span {
  padding: 3px 8px;
  border-radius: 999px;
  background: #ffe4e6;
  color: #be123c;
  font-size: 11px;
  font-weight: 900;
  flex: 0 0 auto;
}

.mobile-review-return-notice p {
  margin: 9px 0;
  color: #881337;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.mobile-review-return-foot small {
  color: #9f1239;
  font-size: 11px;
}

.mobile-card-standard-box {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}

.mobile-card-standard-preview {
  width: 100%;
  text-align: left;
  white-space: pre-line;
}

.is-review-card .mobile-card-standard-box {
  min-width: 0;
  flex-direction: row;
  align-items: center;
  gap: 8px;
}

.is-review-card .mobile-card-standard-preview {
  flex: 1;
  min-width: 0;
  width: auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: inherit;
  font-size: 14px;
  font-weight: 400;
  line-height: 1.5;
  color: #334155;
}

.is-review-card .mobile-card-standard-box .text-link-btn {
  flex-shrink: 0;
  white-space: nowrap;
  line-height: 1.5;
}

.mobile-card-images {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 14px;
}

.mobile-image-btn {
  border: 1px solid #dbe4ee;
  border-radius: 14px;
  background: #fff;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: pointer;
}

.mobile-image-btn span {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
}

.mobile-thumb {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid #cbd5e1;
}

.mobile-card-actions {
  margin-top: 14px;
}

.mobile-action-tip {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.7;
  color: #b45309;
}

.mobile-empty {
  margin-top: 2px;
}

.empty-state-card,
.empty-state-inline {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 8px;
  padding: 34px 22px;
  color: #475569;
}

.empty-state-card {
  min-height: 260px;
  background:
    radial-gradient(circle at 50% 0%, rgba(37, 99, 235, 0.12), transparent 36%),
    linear-gradient(180deg, rgba(255, 255, 255, 0.98), rgba(248, 250, 252, 0.94));
}

.empty-state-inline {
  min-height: 220px;
  padding: 32px 20px;
}

.empty-state-orb {
  width: 54px;
  height: 54px;
  border-radius: 20px;
  background:
    radial-gradient(circle at 30% 25%, rgba(255, 255, 255, 0.9), transparent 28%),
    linear-gradient(135deg, #dbeafe 0%, #93c5fd 100%);
  box-shadow:
    0 16px 34px rgba(37, 99, 235, 0.16),
    inset 0 1px 0 rgba(255, 255, 255, 0.86);
}

.empty-state-orb.loading {
  animation: emptyPulse 1.45s ease-in-out infinite;
}

.empty-state-kicker {
  margin-top: 4px;
  color: #2563eb;
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0.08em;
}

.empty-state-card h3,
.empty-state-inline h3 {
  margin: 0;
  color: #0f172a;
  font-size: 20px;
  line-height: 1.35;
}

.empty-state-card p,
.empty-state-inline p {
  max-width: 420px;
  margin: 0;
  color: #64748b;
  font-size: 14px;
  line-height: 1.8;
}

.empty-state-action {
  margin-top: 8px;
}

@keyframes emptyPulse {
  0%,
  100% {
    transform: translateY(0) scale(1);
    opacity: 0.82;
  }

  50% {
    transform: translateY(-4px) scale(1.03);
    opacity: 1;
  }
}

.table-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.table-card-head h3 {
  margin: 0;
  color: #0f172a;
  font-size: 18px;
}

.column-settings-wrap {
  position: relative;
  flex-shrink: 0;
}

.column-settings-btn {
  border-color: #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
}
.column-settings-btn span { font-variant-numeric: tabular-nums; }

.column-settings-panel {
  position: absolute;
  top: calc(100% + 12px);
  right: 0;
  z-index: 50;
  width: min(620px, calc(100vw - 48px));
  padding: 16px;
  border-radius: 16px;
  box-shadow: 0 24px 58px rgba(15, 23, 42, 0.18);
}

.column-settings-panel::before {
  content: '';
  position: absolute;
  top: -7px;
  right: 34px;
  width: 14px;
  height: 14px;
  transform: rotate(45deg);
  background: #fff;
  border-left: 1px solid #dbe4ee;
  border-top: 1px solid #dbe4ee;
}

.column-settings-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.column-settings-header strong {
  display: block;
  color: #0f172a;
  font-size: 16px;
}

.column-settings-header p {
  margin: 5px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
}

.column-settings-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.column-settings-groups {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  max-height: min(52vh, 520px);
  overflow: auto;
  padding-right: 2px;
}

.column-settings-group {
  padding: 12px;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  background: radial-gradient(circle at 100% 0%, #2563eb14, transparent 34%), #f8fafc;
}

.column-settings-group-title {
  margin-bottom: 10px;
  color: #0f172a;
  font-size: 13px;
  font-weight: 900;
}

.column-toggle-item {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 34px;
  margin-top: 7px;
  padding: 0 10px;
  border: 1px solid #e2e8f0;
  border-radius: 999px;
  background: #fff;
  color: #475569;
  font-size: 13px;
  cursor: pointer;
}

.column-toggle-item:hover {
  background: #eef6ff;
}

.column-toggle-item.active {
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 800;
}

.column-toggle-item input {
  accent-color: #2563eb;
}

.table-scroll-wrap {
  border: 1px solid #e5e7eb;
  border-radius: 14px;
  overflow: hidden;
}

.table-scroll {
  max-height: 60vh;
  overflow: auto;
}

.issues-table {
  width: max-content;
  min-width: 100%;
  border-collapse: collapse;
}

.issues-table th,
.issues-table td {
  border: 1px solid #e5e7eb;
  padding: 10px 12px;
  text-align: left;
  vertical-align: top;
  font-size: 14px;
  color: #111827;
}

.issues-table th {
  background: #f8fafc;
  font-weight: 700;
  white-space: nowrap;
}

.nowrap-col {
  white-space: nowrap;
}

.action-col {
  min-width: 110px;
}

.status-flow-col {
  min-width: 210px;
  max-width: 260px;
  white-space: normal;
}

.issue-status-flow {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 7px;
}

.issue-status-flow.is-returned {
  padding: 10px 11px;
  border: 1px solid #fecdd3;
  border-radius: 14px;
  background: linear-gradient(145deg, #fff1f2 0%, #fff 100%);
}

.issue-status-flow strong {
  color: #9f1239;
  font-size: 12px;
}

.issue-status-flow p {
  display: -webkit-box;
  margin: 0;
  overflow: hidden;
  color: #881337;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.issue-status-flow small {
  color: #9f1239;
  font-size: 11px;
}

.status-flow-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: #2563eb;
  font-size: 12px;
  font-weight: 900;
  cursor: pointer;
  text-decoration: none;
}

.status-flow-link:hover {
  color: #1d4ed8;
  text-decoration: underline;
}

.action-lock-tip {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.6;
  color: #b45309;
}

.long-text {
  min-width: 200px;
  max-width: 260px;
  white-space: normal;
  line-height: 1.7;
  word-break: break-word;
}

.standard-detail-cell {
  width: 360px;
  min-width: 320px;
  max-width: 360px;
}

.standard-detail-box {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  width: 100%;
  max-width: 336px;
}

.standard-detail-preview {
  width: 100%;
  line-height: 1.75;
  color: #334155;
  word-break: break-word;
  white-space: pre-line;
}

.multiline-clamp {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.text-link-btn {
  border: none;
  background: transparent;
  padding: 0;
  color: #2563eb;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.thumb {
  width: 88px;
  height: 66px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid #cbd5e1;
}

.issues-table th:nth-child(1),
.issues-table td:nth-child(1) {
  width: 64px;
  min-width: 64px;
  white-space: nowrap;
}

.issues-table th:nth-child(2),
.issues-table td:nth-child(2) {
  width: 116px;
  min-width: 116px;
}

.issues-table th:nth-child(3),
.issues-table td:nth-child(3) {
  width: 126px;
  min-width: 126px;
}

.issues-table th:nth-child(4),
.issues-table td:nth-child(4) {
  width: 92px;
  min-width: 92px;
  white-space: nowrap;
}

.image-btn {
  border: none;
  padding: 0;
  background: transparent;
  cursor: zoom-in;
}

.pagination-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-top: 16px;
  flex-wrap: wrap;
}

.pagination-summary {
  color: #475569;
  font-size: 14px;
}

.pagination-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.pagination-controls select {
  height: 40px;
  border: 1px solid #d1d5db;
  border-radius: 10px;
  padding: 0 10px;
}

.page-jump-strip {
  display: flex;
  align-items: center;
  gap: 6px;
  max-width: min(420px, 46vw);
  overflow-x: auto;
  padding: 2px;
}

.page-number-btn {
  min-width: 36px;
  height: 36px;
  border: 1px solid #dbe4ee;
  border-radius: 10px;
  background: #fff;
  color: #475569;
  font-size: 13px;
  font-weight: 900;
  cursor: pointer;
  flex: 0 0 auto;
}

.page-number-btn.active {
  border-color: #2563eb;
  background: #2563eb;
  color: #fff;
  box-shadow: 0 8px 18px rgba(37, 99, 235, 0.18);
}

.page-total-label {
  color: #64748b;
  font-size: 13px;
  font-weight: 800;
}

.btn {
  height: 40px;
  padding: 0 16px;
  border-radius: 10px;
  border: 1px solid #d1d5db;
  background: #fff;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.btn-sm {
  height: 34px;
  padding: 0 12px;
  font-size: 13px;
}

.btn-primary {
  background: #2563eb;
  border-color: #2563eb;
  color: #fff;
}

.btn-primary:hover {
  background: #1d4ed8;
}

.btn-secondary:hover:not(:disabled) {
  background: #f8fafc;
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.empty-row {
  text-align: center;
  color: #6b7280;
  padding: 0 !important;
  background:
    radial-gradient(circle at 50% 0%, rgba(37, 99, 235, 0.08), transparent 32%),
    #fff;
}

.status-tag {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
}

.status-tag.danger {
  background: #fef2f2;
  color: #dc2626;
}

.status-tag.audit {
  background: #f5f3ff;
  color: #7c3aed;
}

.status-tag.pending {
  background: #ecfeff;
  color: #0891b2;
}

.status-tag.warning {
  background: #fff7ed;
  color: #d97706;
}

.status-tag.success {
  background: #f0fdf4;
  color: #16a34a;
}

.status-tag.neutral {
  background: #f8fafc;
  color: #475569;
}

.status-tag.returned {
  border: 1px solid #fecdd3;
  background: #ffe4e6;
  color: #be123c;
}

.drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  justify-content: flex-end;
  z-index: 1000;
}

.drawer-panel {
  width: min(520px, 100%);
  height: 100%;
  background: #fff;
  display: flex;
  flex-direction: column;
  box-shadow: -12px 0 30px rgba(15, 23, 42, 0.16);
}

.drawer-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  padding: 20px 22px;
  border-bottom: 1px solid #e5e7eb;
}

.drawer-header h3 {
  margin: 0 0 6px;
  font-size: 24px;
  color: #111827;
}

.drawer-header p {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

.drawer-close,
.close-btn {
  border: none;
  background: transparent;
  font-size: 28px;
  line-height: 1;
  cursor: pointer;
}

.drawer-content {
  padding: 20px 22px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.drawer-info-card {
  padding: 14px 16px;
  background: #f8fafc;
  border-radius: 14px;
  border: 1px solid #e5e7eb;
  color: #334155;
  line-height: 1.8;
}

.review-return-alert {
  padding: 15px 16px;
  border: 1px solid #fecaca;
  border-left: 4px solid #dc2626;
  border-radius: 16px;
  background: linear-gradient(135deg, #fff7f7 0%, #fff 100%);
  color: #7f1d1d;
}

.review-return-alert-title {
  margin-bottom: 6px;
  font-weight: 900;
}

.review-return-alert p {
  margin: 0;
  color: #991b1b;
  font-size: 14px;
  line-height: 1.75;
  white-space: pre-wrap;
}

.review-return-alert span {
  display: block;
  margin-top: 8px;
  color: #b45309;
  font-size: 12px;
  font-weight: 800;
}

.workflow-history-card {
  padding: 16px;
  border: 1px solid #dbe4ee;
  border-radius: 18px;
  background: linear-gradient(180deg, #fbfdff 0%, #f8fafc 100%);
}

.workflow-history-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 13px;
  border-bottom: 1px solid #e2e8f0;
}

.workflow-history-head span {
  display: block;
  color: #2563eb;
  font-size: 11px;
  font-weight: 900;
  letter-spacing: 0.12em;
}

.workflow-history-head h4 {
  margin: 4px 0 0;
  color: #0f172a;
  font-size: 16px;
}

.workflow-history-head small {
  color: #64748b;
  font-size: 12px;
}

.workflow-history-state {
  padding: 24px 8px 10px;
  color: #64748b;
  text-align: center;
  font-size: 13px;
}

.workflow-history-state.error {
  color: #b91c1c;
}

.workflow-timeline {
  position: relative;
  margin: 16px 0 0;
  padding: 0;
  list-style: none;
}

.workflow-timeline::before {
  content: '';
  position: absolute;
  top: 8px;
  bottom: 12px;
  left: 7px;
  width: 2px;
  background: #dbeafe;
}

.workflow-timeline li {
  position: relative;
  padding: 0 0 14px 28px;
}

.workflow-timeline li:last-child {
  padding-bottom: 0;
}

.workflow-timeline-dot {
  position: absolute;
  top: 7px;
  left: 1px;
  width: 14px;
  height: 14px;
  border: 3px solid #fff;
  border-radius: 50%;
  background: #64748b;
  box-shadow: 0 0 0 2px #cbd5e1;
}

.workflow-timeline li.rectification .workflow-timeline-dot {
  background: #2563eb;
  box-shadow: 0 0 0 2px #bfdbfe;
}

.workflow-timeline li.completed .workflow-timeline-dot {
  background: #16a34a;
  box-shadow: 0 0 0 2px #bbf7d0;
}

.workflow-timeline li.returned .workflow-timeline-dot {
  background: #dc2626;
  box-shadow: 0 0 0 2px #fecaca;
}

.workflow-event-card {
  padding: 12px 13px;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  background: #fff;
}

.workflow-timeline li.returned .workflow-event-card {
  border-color: #fecaca;
  background: #fffafa;
}

.workflow-event-head,
.workflow-event-meta,
.workflow-status-path {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.workflow-event-head {
  justify-content: space-between;
}

.workflow-event-head strong {
  color: #0f172a;
  font-size: 14px;
}

.workflow-event-head > span {
  color: #64748b;
  font-size: 12px;
}

.workflow-event-meta {
  margin-top: 7px;
}

.workflow-event-meta span,
.workflow-status-path span {
  padding: 3px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 11px;
  font-weight: 800;
}

.workflow-status-path {
  margin-top: 9px;
}

.workflow-status-path b {
  color: #94a3b8;
}

.workflow-event-note {
  margin: 9px 0 0;
  padding-top: 9px;
  border-top: 1px dashed #e2e8f0;
  color: #334155;
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.workflow-photo-btn {
  margin-top: 9px;
  padding: 0;
  border: none;
  background: transparent;
  color: #2563eb;
  font-size: 12px;
  font-weight: 900;
  cursor: pointer;
}

.optional-field-tag,
.required-field-tag {
  display: inline-flex;
  align-items: center;
  min-height: 20px;
  margin-left: 6px;
  padding: 0 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #64748b;
  font-size: 11px;
  font-weight: 800;
}

.required-field-tag {
  background: #fef2f2;
  color: #b91c1c;
}

.field-help-text {
  margin-top: 7px;
  color: #64748b;
  font-size: 12px;
  line-height: 1.65;
}

.review-outcome-hint {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 13px 15px;
  border: 1px solid #bfdbfe;
  border-radius: 15px;
  background: #eff6ff;
  color: #1e40af;
  font-size: 13px;
  line-height: 1.65;
}

.review-outcome-hint.returned {
  border-color: #fecaca;
  background: #fff7f7;
  color: #991b1b;
}

.review-outcome-hint.closed {
  border-color: #bbf7d0;
  background: #f0fdf4;
  color: #166534;
}

.review-outcome-hint.unable {
  border-color: #fed7aa;
  background: #fff7ed;
  color: #9a3412;
}

.drawer-upload-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.drawer-upload-input {
  display: none;
}

.drawer-upload-dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  text-align: center;
  min-height: 168px;
  padding: 22px 18px;
  border: 1px dashed #cbd5e1;
  border-radius: 18px;
  background: linear-gradient(180deg, #f8fbff 0%, #f8fafc 100%);
  cursor: pointer;
  transition: all 0.18s ease;
}

.drawer-upload-dropzone:hover {
  border-color: #93c5fd;
  background: linear-gradient(180deg, #eff6ff 0%, #f8fafc 100%);
}

.drawer-upload-icon {
  width: 48px;
  height: 48px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #eff6ff;
  color: #2563eb;
  font-size: 22px;
  font-weight: 800;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7);
}

.drawer-upload-title {
  font-size: 16px;
  font-weight: 800;
  color: #0f172a;
}

.drawer-upload-desc {
  max-width: 520px;
  font-size: 13px;
  line-height: 1.8;
  color: #64748b;
}

.drawer-upload-trigger-group {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  flex-wrap: wrap;
}

.drawer-upload-trigger {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 96px;
  height: 36px;
  padding: 0 14px;
  border-radius: 10px;
  background: #2563eb;
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}

.drawer-upload-trigger-secondary {
  background: #eef4ff;
  color: #1d4ed8;
  border: 1px solid #bfd3ff;
}

.drawer-upload-trigger:hover {
  filter: brightness(0.98);
}

.drawer-upload-trigger-secondary:hover {
  background: #e0edff;
  border-color: #93c5fd;
}

.drawer-photo-skip-note {
  margin-top: -2px;
  padding: 14px 16px;
  border: 1px solid #bae6fd;
  border-radius: 16px;
  background: linear-gradient(135deg, #f0f9ff 0%, #f8fafc 100%);
  color: #0369a1;
  font-size: 13px;
  font-weight: 800;
  line-height: 1.7;
}

.drawer-image-preview-panel {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px;
  border: 1px solid #dbe4ee;
  border-radius: 18px;
  background: #fff;
  flex-wrap: wrap;
}

.drawer-preview-thumb {
  width: 148px;
  height: 108px;
  object-fit: cover;
  border-radius: 14px;
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  flex-shrink: 0;
}

.drawer-preview-meta {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 220px;
  flex: 1;
}

.drawer-preview-title {
  font-size: 15px;
  font-weight: 800;
  color: #0f172a;
}

.drawer-preview-name {
  font-size: 13px;
  line-height: 1.7;
  color: #64748b;
  word-break: break-all;
}

.drawer-preview-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.drawer-preview-btn {
  min-width: 96px;
  justify-content: center;
  text-decoration: none;
}

.submit-toast {
  position: fixed;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  width: min(calc(100vw - 32px), 420px);
  z-index: 1200;
  font-size: 14px;
  line-height: 1.7;
  color: #2563eb;
  background: rgba(239, 246, 255, 0.98);
  border: 1px solid #bfdbfe;
  border-radius: 14px;
  padding: 12px 14px;
  box-shadow: 0 14px 28px rgba(15, 23, 42, 0.16);
  backdrop-filter: blur(8px);
  text-align: center;
}

.submit-toast.success {
  color: #166534;
  background: rgba(236, 253, 245, 0.98);
  border-color: #bbf7d0;
}

.submit-toast.error {
  color: #b91c1c;
  background: rgba(254, 242, 242, 0.98);
  border-color: #fecaca;
}

.toast-fade-enter-active,
.toast-fade-leave-active {
  transition: opacity 0.22s ease, transform 0.22s ease;
}

.toast-fade-enter-from,
.toast-fade-leave-to {
  opacity: 0;
  transform: translate(-50%, calc(-50% + 12px));
}

.image-modal {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.75);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1100;
  padding: 24px;
}

.image-modal-content {
  width: min(1000px, 100%);
  background: #fff;
  border-radius: 18px;
  overflow: hidden;
}

.image-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 20px;
  border-bottom: 1px solid #e5e7eb;
  font-weight: 700;
}

.drawer-photo-trigger { display: block; max-width: 100%; padding: 0; border: 0; background: transparent; cursor: zoom-in; }
.drawer-photo-trigger:focus-visible { outline: 2px solid #2563eb; outline-offset: 3px; }

.standard-detail-modal {
  width: min(880px, 100%);
}

.standard-detail-modal-body {
  padding: 20px;
  max-height: 70vh;
  overflow: auto;
  line-height: 1.9;
  color: #334155;
  background: #f8fafc;
}

.standard-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(240px, 1fr));
  gap: 14px;
}

.standard-detail-card {
  padding: 16px 18px;
  border-radius: 16px;
  background: #ffffff;
  border: 1px solid #e7edf4;
}

.standard-detail-card-label {
  font-size: 12px;
  font-weight: 700;
  color: #64748b;
  margin-bottom: 8px;
}

.standard-detail-card-value {
  font-size: 14px;
  line-height: 1.9;
  color: #334155;
}

@media (max-width: 1200px) {
  .filter-grid {
    grid-template-columns: repeat(3, minmax(180px, 1fr));
  }

  .filter-item-wide {
    grid-column: span 2;
  }

  .summary-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .filter-item-wide {
    grid-column: span 1;
  }

  .standard-detail-grid {
    grid-template-columns: 1fr;
  }

  .page-shell {
    gap: 14px;
  }

  .page-header {
    padding: 18px 16px;
  }

  .page-header h2 {
    font-size: 28px;
  }

  .page-kicker {
    margin-bottom: 10px;
  }

  .filter-card,
  .table-card,
  .summary-card {
    padding: 16px;
  }

  .filter-card {
    order: 1;
    padding: 14px;
    border-radius: 20px;
  }

  .mobile-issue-list {
    order: 2;
  }

  .table-card {
    order: 3;
  }

  .filter-head {
    align-items: center;
    margin-bottom: 0;
  }

  .filter-card.mobile-expanded .filter-head {
    margin-bottom: 14px;
  }

  .filter-head h3 {
    font-size: 17px;
  }

  .filter-head-actions {
    align-items: flex-end;
    flex-direction: column;
    gap: 8px;
  }

  .mobile-filter-toggle {
    display: inline-flex;
    min-height: 38px;
    width: auto;
  }

  .filter-card:not(.mobile-expanded) .filter-grid,
  .filter-card:not(.mobile-expanded) .filter-actions {
    display: none;
  }

  .filter-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }

  .filter-item label,
  .form-item label {
    font-size: 13px;
  }

  .filter-item input,
  .filter-item select,
  .form-item input,
  .form-item select {
    height: 46px;
    font-size: 15px;
    padding: 0 12px;
  }

  .form-item textarea {
    min-height: 108px;
    padding: 12px;
    font-size: 15px;
  }

  .filter-actions,
  .drawer-actions {
    flex-direction: column;
    align-items: stretch;
  }

  .mobile-review-filters .filter-actions {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .mobile-review-filters .filter-actions .btn {
    min-height: 44px;
    width: 100%;
  }

  .mobile-review-filters :deep(.filter-summary) {
    margin-bottom: 14px;
    padding: 10px 12px;
  }

  .pagination-bar {
    flex-direction: column;
    align-items: stretch;
  }

  .summary-grid {
    grid-template-columns: 1fr;
  }

  .summary-value {
    font-size: 30px;
  }

  .table-card {
    display: none;
  }

  .mobile-issue-list {
    display: block;
  }

  .mobile-pagination-bar {
    display: flex;
    padding: 14px;
    margin-top: 12px;
    border-radius: 20px;
  }

  .mobile-pagination-bar .pagination-summary {
    text-align: center;
    font-weight: 900;
  }

  .mobile-pagination-bar .pagination-controls {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .mobile-pagination-bar .pagination-controls label {
    grid-column: 1;
    grid-row: 1;
    align-self: center;
    color: #64748b;
    font-size: 13px;
    font-weight: 900;
  }

  .mobile-pagination-bar .pagination-controls select {
    grid-column: 2;
    grid-row: 1;
    width: 100%;
    height: 42px;
  }

  .mobile-pagination-bar .pagination-controls > .btn:first-of-type {
    grid-column: 1;
    grid-row: 2;
  }

  .mobile-pagination-bar .pagination-controls > .btn:last-of-type {
    grid-column: 2;
    grid-row: 2;
  }

  .mobile-pagination-bar .page-jump-strip,
  .mobile-pagination-bar .page-total-label {
    grid-column: 1 / -1;
  }

  .mobile-pagination-bar .page-jump-strip {
    grid-row: 3;
    width: 100%;
    max-width: 100%;
    box-sizing: border-box;
    justify-content: flex-start;
    gap: 8px;
    padding: 8px;
    border: 1px solid #e2e8f0;
    border-radius: 16px;
    background: linear-gradient(135deg, #f8fbff 0%, #eef6ff 100%);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.85);
    scrollbar-width: thin;
  }

  .mobile-pagination-bar .page-jump-strip:not(.is-scrollable) .page-number-btn {
    flex: 1 1 0;
    min-width: 0;
  }

  .mobile-pagination-bar .page-jump-strip.is-scrollable {
    overflow-x: auto;
  }

  .mobile-pagination-bar .page-jump-strip.is-scrollable .page-number-btn {
    min-width: 42px;
  }

  .mobile-pagination-bar .page-number-btn {
    height: 38px;
    border-radius: 12px;
  }

  .mobile-pagination-bar .page-total-label {
    grid-row: 4;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: 34px;
    border-radius: 999px;
    background: #eff6ff;
    color: #1d4ed8;
    font-weight: 900;
    text-align: center;
  }

  .drawer-panel {
    width: 100%;
    height: 100%;
    border-radius: 0;
  }

  .drawer-header {
    padding: 16px;
  }

  .drawer-header h3 {
    font-size: 20px;
  }

  .drawer-content {
    padding: 16px;
  }

  .workflow-history-card {
    padding: 14px;
  }

  .workflow-history-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 5px;
  }

  .workflow-event-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 4px;
  }

  .drawer-image-preview-panel {
    flex-direction: column;
    align-items: stretch;
  }

  .drawer-preview-thumb {
    width: 100%;
    max-width: none;
    height: auto;
    aspect-ratio: 4 / 3;
  }

  .drawer-preview-meta {
    min-width: 0;
    width: 100%;
    align-items: stretch;
  }

  .drawer-preview-title,
  .drawer-preview-name {
    word-break: break-word;
    text-align: left;
  }

  .drawer-preview-actions {
    width: 100%;
    flex-direction: column;
    align-items: stretch;
  }

  .drawer-preview-btn,
  .btn {
    width: 100%;
  }

  .image-modal {
    padding: 12px;
  }

  .submit-toast {
    width: min(calc(100vw - 24px), 420px);
    top: 50%;
    font-size: 13px;
    line-height: 1.7;
  }
}
</style>
<style scoped src="../../styles/tableFullscreen.css"></style>
