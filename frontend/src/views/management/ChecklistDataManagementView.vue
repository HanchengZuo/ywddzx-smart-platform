<template>
  <div class="page-shell checklist-management-page">
    <div class="page-header card-surface">
      <div>
        <div class="page-kicker">管理系统</div>
        <h2>检查表数据管理</h2>
        <p class="page-desc">检查表身份保持不变，字段、规范与原件按版本管理。历史问题保留录入时的版本与规范快照。</p>
      </div>
      <div v-if="hasPermission" class="header-actions">
        <button class="btn btn-secondary" type="button" :disabled="loading" @click="fetchChecklists">
          {{ loading ? '刷新中...' : '刷新数据' }}
        </button>
        <button class="btn btn-secondary" type="button" :disabled="backupExporting" @click="exportBackup">
          {{ backupExporting ? '导出中...' : '导出备份' }}
        </button>
        <button class="btn btn-primary" type="button" @click="openCreateDialog">新建检查表</button>
      </div>
    </div>

    <div v-if="!hasPermission" class="card-surface permission-card">
      <div class="permission-icon">!</div>
      <div class="permission-title">无权限访问</div>
      <div class="permission-desc">当前账号无权访问检查表数据管理页面。</div>
    </div>

    <template v-else>
      <div v-if="message.text" :class="['message-card', message.type]">{{ message.text }}</div>

      <div class="management-layout">
        <section class="card-surface list-card">
          <div class="section-head">
            <div>
              <div class="section-kicker">检查表清单</div>
              <h3>共 {{ checklists.length }} 张检查表</h3>
            </div>
          </div>

          <div class="checklist-list">
            <article v-for="item in checklists" :key="item.id" class="checklist-item"
              :class="{ active: selectedChecklist && String(selectedChecklist.id) === String(item.id) }"
              @click="selectChecklist(item)">
              <div>
                <div class="table-code">{{ item.versions?.length || 1 }} 个版本 · {{ item.is_active ? '当前' : '保留' }} v{{ item.versions?.find(v => v.id === item.active_version_id)?.version_number || '—' }}</div>
                <strong>{{ item.table_name }}</strong>
              </div>
              <div class="item-meta">
                <span :class="['status-pill', item.is_active ? 'success' : 'neutral']">
                  {{ item.is_active ? '启用' : '停用' }}
                </span>
                <span :class="['status-pill', item.checklist_mode === 'offline' ? 'warning' : 'info']">
                  {{ checklistModeLabel(item.checklist_mode) }}
                </span>
                <span>{{ item.fields?.length || 0 }} 个字段</span>
                <span>{{ item.standard_count || 0 }} 条规范</span>
              </div>
              <div class="item-actions">
                <span class="version-footnote">点击查看版本、字段及规范</span>
              </div>
            </article>
            <div v-if="!loading && !checklists.length" class="empty-block">
              暂无检查表，请点击右上角“新建检查表”开始配置。
            </div>
          </div>
        </section>

        <section ref="standardsPanelRef" class="card-surface standards-card">
          <div v-if="selectedChecklist" class="standards-panel">
            <div class="pane-head checklist-pane-head">
              <div class="checklist-pane-title">
                <div class="section-kicker">外部规范数据清单</div>
                <h3>{{ selectedChecklist.table_name }}</h3>
                <p>{{ selectedChecklist.description || '当前检查表暂无说明。' }}</p>
              </div>
              <div class="checklist-pane-actions" role="group" aria-label="检查表维护操作">
                <button class="btn checklist-action" type="button" aria-haspopup="dialog"
                  :disabled="loading || saving" @click="newVersion.visible = true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M5 5h14v14H5zM12 8v8m-4-4h8" />
                  </svg>
                  <span>新增版本</span>
                </button>
                <button ref="editVersionTriggerRef" class="btn checklist-action" type="button"
                  aria-haspopup="dialog" :disabled="!selectedVersion || loading || saving" @click="openEditDialog(selectedChecklist)">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M14 5H5v14h14v-9M10 14l4-.8L21 6l-3-3-7 7.2-1 3.8Z" />
                  </svg>
                  <span>维护版本与字段</span>
                </button>
                <button class="btn checklist-action" type="button" aria-haspopup="dialog"
                  :disabled="loading" @click="openStandardDialog">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M5 5h14v14H5zM8 9h8m-8 3h8m-8 3h8" />
                  </svg>
                  <span>维护规范数据</span>
                </button>
              </div>
            </div>

            <div class="version-workspace">
              <div v-if="retainedVersion" class="family-state" :class="{ paused: !selectedChecklist.is_active }">
                <div>
                  <strong>整表{{ selectedChecklist.is_active ? '已启用' : '已停用' }}</strong>
                  <span>{{ selectedChecklist.is_active ? '登记使用' : '重新启用将恢复' }} v{{ retainedVersion.version_number }} · {{ retainedVersion.version_name }}</span>
                </div>
                <button type="button" :disabled="loading || saving" @click="toggleChecklist">
                  {{ selectedChecklist.is_active ? '停用检查表' : '启用检查表' }}
                </button>
              </div>
              <div><label for="edition-picker">检查表版本</label><select id="edition-picker" v-model="selectedVersionId" @change="changeVersion">
                <option v-for="v in selectedChecklist.versions" :key="v.id" :value="v.id">v{{ v.version_number }} · {{ v.version_name }}（{{ v.is_active ? '当前启用' : '未启用' }}）</option>
              </select></div>
              <div v-if="selectedChecklist.is_active && selectedVersion && !selectedVersion.is_active" class="version-actions">
                <button class="btn btn-primary" type="button"
                  :disabled="saving" @click="activateVersion">启用此版本</button>
              </div>
              <p v-if="!selectedChecklist.is_active">所有版本均不可用于新登记。仍可维护版本、规范和原件，历史记录不受影响。</p>
              <p v-else>{{ selectedVersion?.is_active ? '当前可用于登记；其他版本仅供历史查看。' : '此版本未启用，规范不会出现在巡检登记或 AI 引用中。' }} 字段结构大改请新增版本，不会覆盖旧版。</p>
              <small v-if="selectedVersion">最近维护：{{ selectedVersion.updated_by_name }} · {{ formatVersionDate(selectedVersion.updated_at) }}</small>
            </div>

            <div class="summary-grid">
              <div>
                <span>检查表编码</span>
                <strong>{{ selectedChecklist.table_code }}</strong>
              </div>
              <div>
                <span>检查表模式</span>
                <strong>{{ checklistModeLabel(selectedChecklist.checklist_mode) }}</strong>
              </div>
              <div>
                <span>外部规范ID号段</span>
                <strong>{{ standardIdRangeLabel(selectedChecklist) }}</strong>
              </div>
              <div>
                <span>字段数量</span>
                <strong>{{ selectedFields.length }} 个字段</strong>
              </div>
              <div>
                <span>规范数量</span>
                <strong>{{ standardState.total }} 条</strong>
              </div>
            </div>

            <div class="standard-list-card embedded-list-card">
              <div class="standard-toolbar">
                <div>
                  <strong>已维护规范</strong>
                  <span>摘要按字段的「可显示」配置展示，点击「详情」可查看全部字段。</span>
                </div>
                <div class="standard-toolbar-controls">
                  <label class="standard-search">
                    <input v-model.trim="standardState.keyword" type="search" aria-label="检索已维护规范" placeholder="搜索外部规范ID或字段内容"
                      @keyup.enter="fetchStandards(standardState, selectedChecklist.id, selectedFields, 1)" />
                    <button class="btn btn-secondary btn-sm" type="button"
                      @click="fetchStandards(standardState, selectedChecklist.id, selectedFields, 1)">
                      搜索
                    </button>
                  </label>
                  <select v-model.number="standardState.pageSize" aria-label="已维护规范每页条数"
                    @change="fetchStandards(standardState, selectedChecklist.id, selectedFields, 1)">
                    <option :value="8">8条/页</option>
                    <option :value="15">15条/页</option>
                    <option :value="30">30条/页</option>
                  </select>
                </div>
              </div>

              <div v-if="standardState.loading" class="standard-empty">规范数据加载中...</div>
              <div v-else-if="standardState.error" class="standard-empty" role="alert">{{ standardState.error }}</div>
              <div v-else-if="!standardState.items.length" class="standard-empty">
                {{ standardState.appliedKeyword ? '没有匹配的规范，请调整搜索条件。' : '当前版本暂无规范数据。' }}
              </div>
              <ChecklistStandardList v-else :items="standardState.items" :fields="selectedFields" />

              <div class="pagination-bar">
                <span>共 {{ standardState.total }} 条，第 {{ standardState.page }} / {{ standardState.totalPages }} 页</span>
                <div>
                  <button class="btn btn-secondary btn-sm" type="button" :disabled="standardState.page <= 1"
                    @click="changeStandardPage(standardState, selectedChecklist.id, selectedFields, standardState.page - 1)">
                    上一页
                  </button>
                  <button class="btn btn-secondary btn-sm" type="button"
                    :disabled="standardState.page >= standardState.totalPages"
                    @click="changeStandardPage(standardState, selectedChecklist.id, selectedFields, standardState.page + 1)">
                    下一页
                  </button>
                </div>
              </div>
            </div>
          </div>

          <div v-else class="empty-block empty-standards">
            请先在左侧选择一张检查表；如果还没有检查表，请点击右上角新建。
          </div>
        </section>
      </div>
    </template>

    <Teleport to="body"><div v-if="newVersion.visible" class="version-overlay" @click.self="!saving && (newVersion.visible = false)"><form class="version-create card-surface" role="dialog" aria-modal="true" aria-labelledby="new-version-title" @submit.prevent="createVersion">
      <div class="pane-head"><div><div class="section-kicker">保留历史 · 新建草稿</div><h3 id="new-version-title">新增检查表版本</h3></div><button type="button" class="btn btn-secondary" :disabled="saving" @click="newVersion.visible = false">关闭</button></div>
      <p>{{ selectedChecklist?.table_name }}</p><label>版本名称<input v-model.trim="newVersion.name" maxlength="80" required placeholder="例如：2026年11月修订版" /></label>
      <label>修订说明<textarea v-model="newVersion.description" maxlength="1000" rows="3" /></label>
      <p>仅复制所选版本的字段结构，不复制规范与规范 ID。请先在「维护版本与字段」中配置并保存字段，再到「维护规范数据」下载 Excel 模板批量导入，核对后再启用。</p><button class="btn btn-primary" :disabled="saving">{{ saving ? '创建中…' : '创建未启用版本' }}</button>
    </form></div></Teleport>

    <Teleport to="body">
      <dialog v-if="createDialog.visible" ref="createDialogRef" class="create-dialog card-surface"
        aria-labelledby="create-checklist-title" @cancel.prevent="!saving && closeCreateDialog()">
        <div class="dialog-head">
          <div>
            <div class="section-kicker">新建检查表</div>
            <h3 id="create-checklist-title" tabindex="-1" autofocus>配置检查表与字段</h3>
            <p>新建检查表只需要定义基础信息和字段结构，规范数据创建后再维护。</p>
          </div>
          <button class="dialog-close" type="button" aria-label="关闭新建检查表" :disabled="saving" @click="closeCreateDialog">×</button>
        </div>

        <div class="dialog-body">
          <div class="edit-section">
            <div class="edit-section-head">
              <strong>基础信息</strong>
            </div>

            <div class="form-grid">
              <label class="form-field">
                <span>检查表名称</span>
                <input v-model.trim="form.table_name" type="text" placeholder="例如：安全管理检查表" />
              </label>

              <label class="form-field">
                <span>检查表编码</span>
                <div class="auto-code-field">
                  <input v-model.trim="form.table_code" type="text" disabled />
                  <strong>系统生成</strong>
                </div>
                <small>用户无需填写；物理表名将自动生成为 inspection_table_编码。</small>
              </label>

              <label class="form-field">
                <span>检查表模式</span>
                <select v-model="form.checklist_mode">
                  <option v-for="option in checklistModeOptions" :key="option.value" :value="option.value">
                    {{ option.label }}
                  </option>
                </select>
                <small>预留属性，用于后续区分线上检查表和线下检查表。</small>
              </label>

              <label class="form-field span-2">
                <span>检查表说明</span>
                <textarea v-model.trim="form.description" rows="3" placeholder="说明这张检查表的使用场景"></textarea>
              </label>

              <label class="switch-field">
                <input v-model="form.is_active" type="checkbox" />
                <span>启用这张检查表</span>
              </label>
            </div>
          </div>

          <div class="edit-section">
            <div class="edit-section-head">
              <strong>字段结构</strong>
              <button class="btn btn-secondary btn-sm" type="button" @click="addField">末尾添加字段</button>
            </div>

            <div class="field-table">
              <div class="field-row field-row-head">
                <span>顺序</span>
                <span>字段名称</span>
                <span>字段属性</span>
                <span>操作</span>
              </div>
              <div v-for="(field, index) in form.fields" :key="field.local_id" class="field-row">
                <div class="field-order-control">
                  <strong>#{{ index + 1 }}</strong>
                  <div>
                    <button class="mini-icon-btn" type="button" :disabled="index === 0" @click="moveFieldUp(index)">
                      上移
                    </button>
                    <button class="mini-icon-btn" type="button" :disabled="index === form.fields.length - 1"
                      @click="moveFieldDown(index)">
                      下移
                    </button>
                  </div>
                </div>
                <label>
                  <input v-model.trim="field.field_label" type="text" placeholder="检查内容" />
                </label>
                <div class="field-flag-group">
                  <label class="mini-check">
                    <input v-model="field.is_filterable" type="checkbox" />
                    <span>可筛选</span>
                  </label>
                  <label class="mini-check">
                    <input v-model="field.is_register_visible" type="checkbox" />
                    <span>可显示</span>
                  </label>
                  <label class="mini-check">
                    <input v-model="field.is_scorable" type="checkbox" />
                    <span>可评分</span>
                  </label>
                </div>
                <div class="field-action-group">
                  <button class="mini-icon-btn" type="button" @click="insertFieldBefore(index)">前插</button>
                  <button class="mini-icon-btn" type="button" @click="insertFieldAfter(index)">后插</button>
                  <button class="btn btn-danger btn-sm" type="button" :disabled="form.fields.length <= 1"
                    @click="removeField(index)">
                    删除
                  </button>
                </div>
              </div>
            </div>

            <div class="schema-note">
              可筛选用于规范库筛选；可显示用于巡检登记规范搜索下拉和外部规范清单摘要，长文本在清单中仍需展开；可评分用于站点评分统计。
            </div>
          </div>
        </div>

        <div v-if="createDialog.error" class="create-error" role="alert">{{ createDialog.error }}</div>
        <div class="dialog-actions">
          <button class="btn btn-secondary" type="button" :disabled="saving" @click="closeCreateDialog">取消</button>
          <button class="btn btn-primary" type="button" :disabled="saving" @click="saveChecklist">
            {{ saving ? '创建中...' : '创建检查表' }}
          </button>
        </div>
      </dialog>
    </Teleport>

    <Teleport to="body">
      <dialog v-if="editDialog.visible" ref="editDialogRef" class="version-editor card-surface"
        aria-labelledby="version-editor-title" @cancel.prevent="cancelEditDialog">
        <header class="version-editor-head">
          <span class="version-mark">v{{ editDialog.version_number }}</span>
          <div class="version-editor-heading">
            <h3 id="version-editor-title" tabindex="-1" autofocus>维护版本与字段</h3>
            <p>{{ editDialog.checklist_name }}</p>
          </div>
          <span :class="['status-pill', editDialog.is_active ? 'success' : 'neutral']">
            {{ editDialog.is_active ? '当前启用' : '未启用' }}
          </span>
          <button class="dialog-close version-close" type="button" aria-label="关闭版本维护"
            :disabled="editDialog.saving" @click="cancelEditDialog">×</button>
        </header>

        <form class="version-form" @submit.prevent="saveEditDialog">
          <div class="version-editor-scroll">
            <section class="version-editor-section" aria-labelledby="edition-details-heading">
              <div class="version-section-heading">
                <span class="version-section-number" aria-hidden="true">01</span>
                <h4 id="edition-details-heading">版本信息</h4>
              </div>
              <div class="version-info-grid">
                <label class="form-field">
                  <span>版本名称</span>
                  <input v-model.trim="editDialog.version_name" type="text" maxlength="80" placeholder="输入版本名称"
                    :disabled="editDialog.saving" />
                </label>
                <label class="form-field">
                  <span>版本说明 <small>选填</small></span>
                  <textarea v-model.trim="editDialog.description" rows="2" maxlength="1000" placeholder="记录修订内容或适用范围"
                    :disabled="editDialog.saving"></textarea>
                </label>
              </div>
              <dl class="version-identity">
                <div><dt>检查表编码</dt><dd><code>{{ editDialog.table_code }}</code></dd></div>
                <div><dt>检查表模式</dt><dd>{{ checklistModeLabel(editDialog.checklist_mode) }}</dd></div>
              </dl>
            </section>

            <section class="version-editor-section" aria-labelledby="edition-fields-heading">
              <div class="version-section-heading">
                <span class="version-section-number" aria-hidden="true">02</span>
                <h4 id="edition-fields-heading">字段设置</h4>
                <span class="version-field-count">{{ editDialog.fields.length }} 个字段</span>
                <button v-if="!editDialog.structure_locked" class="btn btn-secondary btn-sm version-add-field" type="button"
                  :disabled="editDialog.saving" @click="addEditField">添加字段</button>
              </div>
              <p class="version-field-note" :class="{ locked: editDialog.structure_locked }">
                {{ editDialog.structure_locked
                  ? '此版本已有规范，字段名称、顺序和数量已锁定，仍可调整字段属性。修改结构请新增版本。'
                  : '有规范或业务记录的版本不得修改字段结构，以保留历史记录。' }}
              </p>
              <ol class="version-field-list">
                <li v-for="(field, index) in editDialog.fields" :key="field.local_id" class="version-field-row">
                  <div class="version-field-name">
                    <span class="version-field-index">{{ String(index + 1).padStart(2, '0') }}</span>
                    <strong v-if="editDialog.structure_locked">{{ field.field_label }}</strong>
                    <input v-else v-model.trim="field.field_label" type="text" placeholder="输入字段名称"
                      :aria-label="`字段 ${index + 1} 名称`" :disabled="editDialog.saving" />
                  </div>
                  <div class="version-field-flags" role="group" :aria-label="`${field.field_label || `字段 ${index + 1}`}属性`">
                    <label v-for="flag in versionFieldFlags" :key="flag.key" class="mini-check">
                      <input v-model="field[flag.key]" type="checkbox" :disabled="editDialog.saving" />
                      <span>{{ flag.label }}</span>
                    </label>
                  </div>
                  <div v-if="!editDialog.structure_locked" class="version-field-actions">
                    <button class="mini-icon-btn" type="button" :disabled="editDialog.saving || index === 0"
                      @click="moveEditFieldUp(index)">上移</button>
                    <button class="mini-icon-btn" type="button" :disabled="editDialog.saving || index === editDialog.fields.length - 1"
                      @click="moveEditFieldDown(index)">下移</button>
                    <button class="mini-icon-btn" type="button" :disabled="editDialog.saving" @click="insertEditFieldBefore(index)">前插</button>
                    <button class="mini-icon-btn" type="button" :disabled="editDialog.saving" @click="insertEditFieldAfter(index)">后插</button>
                    <button class="btn btn-danger btn-sm" type="button" :disabled="editDialog.saving || editDialog.fields.length <= 1"
                      @click="removeEditField(index)">删除</button>
                  </div>
                </li>
              </ol>
              <p class="version-flag-guide">可筛选：规范库筛选。可显示：巡检登记下拉和规范清单摘要（长文本需展开）。可评分：站点评分统计。</p>
            </section>
          </div>
          <footer class="version-editor-footer">
            <p v-if="editDialog.error" class="version-edit-error" role="alert">{{ editDialog.error }}</p>
            <div class="version-footer-row">
              <span>仅保存本版本的设置，不会切换启用版本。</span>
              <div>
                <button class="btn btn-secondary" type="button" :disabled="editDialog.saving" @click="cancelEditDialog">取消</button>
                <button class="btn btn-version-maintenance" type="submit" :disabled="editDialog.saving">
                  {{ editDialog.saving ? '保存中...' : '保存设置' }}
                </button>
              </div>
            </div>
          </footer>
        </form>
      </dialog>

      <dialog v-if="standardDialog.visible && selectedChecklist" ref="standardDialogRef" class="standard-dialog card-surface"
        aria-labelledby="standard-dialog-title" @cancel.prevent="handleStandardCancel">
        <header class="standard-dialog-head">
          <div>
            <div class="standard-dialog-kicker">外部规范数据维护</div>
            <h3 id="standard-dialog-title" ref="standardTitleRef" tabindex="-1" autofocus>{{ selectedChecklist.table_name }}</h3>
            <div v-if="selectedVersion" class="standard-version-meta">
              <span>v{{ selectedVersion.version_number }} · {{ selectedVersion.version_name }}</span>
              <span :class="['status-pill', selectedVersion.is_active ? 'success' : 'neutral']">
                {{ !selectedChecklist.is_active ? '整表已停用' : selectedVersion.is_active ? '当前启用' : '版本未启用' }}
              </span>
            </div>
          </div>
          <button class="dialog-close standard-close" type="button" aria-label="关闭规范维护"
            :disabled="standardBusy" @click="closeStandardDialog">×</button>
        </header>

        <div v-if="standardDialog.error || standardDialog.notice" class="standard-feedback">
          <p v-if="standardDialog.error" class="standard-notice error" role="alert">{{ standardDialog.error }}</p>
          <p v-else class="standard-notice" role="status">{{ standardDialog.notice }}</p>
        </div>
        <template v-if="standardDialog.mode === 'list'">
          <div class="standard-dialog-toolbar">
            <form class="standard-search" @submit.prevent="loadStandardList(1)">
              <input v-model.trim="standardState.keyword" type="search" aria-label="搜索规范"
                placeholder="搜索外部规范ID或字段内容" :disabled="standardBusy" />
              <button class="btn btn-secondary btn-sm" type="submit" :disabled="standardBusy || standardState.loading">搜索</button>
            </form>
            <div class="standard-toolbar-controls">
              <select v-model.number="standardState.pageSize" aria-label="每页规范条数"
                :disabled="standardBusy || standardState.loading" @change="loadStandardList(1)">
                <option :value="8">8条/页</option>
                <option :value="15">15条/页</option>
                <option :value="30">30条/页</option>
              </select>
              <button type="button" class="btn btn-sm standard-import"
                :disabled="standardBusy || standardState.loading || !selectedVersion || !selectedFields.length"
                @click="showStandardEditor('excel')">Excel 批量导入</button>
              <button class="btn btn-primary btn-sm standard-add" type="button" :disabled="standardBusy || !selectedFields.length"
                @click="openNewStandard"><span aria-hidden="true">+</span> 新增规范</button>
            </div>
          </div>
          <div ref="standardListBodyRef" class="standard-dialog-scroll" :aria-busy="standardState.loading">
            <p v-if="!selectedFields.length" class="standard-list-hint">请先在「维护版本与字段」中配置并保存字段，再新增或批量导入规范。</p>
            <p v-else class="standard-list-hint">摘要按字段的「可显示」配置展示。点开详情可查看依据、评分说明等完整字段。</p>
            <div v-if="standardState.loading" class="standard-empty" role="status">规范数据加载中...</div>
            <div v-else-if="standardState.error" class="standard-empty standard-empty-actions">
              <span role="alert">{{ standardState.error }}</span>
              <button class="btn btn-secondary btn-sm" type="button" @click="loadStandardList(standardState.page)">重新加载</button>
            </div>
            <div v-else-if="!standardState.items.length" class="standard-empty standard-empty-actions">
              <span>{{ standardState.appliedKeyword ? '没有匹配的规范。' : '当前版本暂无外部规范。' }}</span>
              <button v-if="standardState.appliedKeyword" class="btn btn-secondary btn-sm" type="button"
                @click="clearStandardSearch">清除搜索</button>
            </div>
            <ChecklistStandardList v-else :items="standardState.items" :fields="selectedFields">
              <template #actions="{ item }">
                <button type="button" role="switch" :aria-checked="item.standard_enabled !== false"
                  :aria-label="`外部规范 ${standardNumber(item.standard_id)} 启用状态`"
                  class="standard-switch" :class="{ enabled: item.standard_enabled !== false }"
                  :disabled="standardBusy" @click="toggleStandard(item)">
                  <span class="switch-track" aria-hidden="true"><span /></span>
                  {{ togglingStandards.has(item.standard_id) ? '保存中' : item.standard_enabled === false ? '已停用' : selectedChecklist.is_active ? '已启用' : '随表恢复' }}
                </button>
                <button class="btn btn-secondary btn-sm" type="button" :disabled="standardBusy"
                  :aria-label="`编辑外部规范 ${standardNumber(item.standard_id)}`" @click="startEditStandard(item)">编辑</button>
                <button class="btn btn-danger btn-sm standard-delete" type="button" :disabled="standardBusy"
                  :aria-label="`删除外部规范 ${standardNumber(item.standard_id)}`"
                  @click="deleteStandard(standardState, selectedChecklist.id, selectedFields, item)">
                  {{ standardState.deletingId === item.standard_id ? '删除中' : '删除' }}
                </button>
              </template>
            </ChecklistStandardList>
          </div>
          <footer class="standard-dialog-footer">
            <span>共 <strong>{{ standardState.total }}</strong> 条 · 第 {{ standardState.page }} / {{ standardState.totalPages }} 页</span>
            <nav aria-label="外部规范清单分页">
              <button class="btn btn-secondary btn-sm" type="button"
                :disabled="standardBusy || standardState.loading || standardState.page <= 1"
                @click="loadStandardList(standardState.page - 1)">上一页</button>
              <button class="btn btn-secondary btn-sm" type="button"
                :disabled="standardBusy || standardState.loading || standardState.page >= standardState.totalPages"
                @click="loadStandardList(standardState.page + 1)">下一页</button>
            </nav>
          </footer>
        </template>
        <ChecklistStandardImport v-else-if="standardDialog.mode === 'excel' && selectedVersion"
          :table-id="selectedChecklist.id" :version-id="selectedVersion.id" :fields="selectedFields"
          @cancel="returnToStandardList" @busy="standardDialog.importBusy = $event" @imported="finishStandardImport" />
        <form v-else-if="activeStandardDraft" class="standard-dialog-editor" @submit.prevent="saveStandardEditor">
          <div class="standard-dialog-scroll">
            <div class="standard-editor-heading">
              <h4 ref="standardEditorTitleRef" tabindex="-1">{{ isEditingStandard ? '编辑外部规范' : '新增外部规范' }}</h4>
              <p>{{ isEditingStandard ? `外部规范ID ${standardNumber(standardState.editingStandardId)} 不可修改。` : '各版本共用号段，自动顺延。已删除且未被使用的编号可回收，号段用完后按字母扩展。' }}</p>
            </div>
            <div class="standard-form-grid">
              <label v-for="field in standardEditorFields" :key="field.field_key" class="form-field" :class="{ wide: field.wide }">
                <span>{{ field.field_label }}</span>
                <textarea v-model.trim="activeStandardDraft.values[field.field_key]" :rows="field.wide ? 5 : 2"
                  :placeholder="`填写${field.field_label}`" :disabled="standardState.saving"></textarea>
              </label>
            </div>
          </div>
          <footer class="standard-dialog-footer standard-editor-footer">
            <button v-if="!isEditingStandard" class="btn btn-secondary btn-sm" type="button" :disabled="standardBusy"
              @click="resetStandardDraft(standardState, selectedFields)">清空内容</button>
            <div>
              <button class="btn btn-secondary" type="button" :disabled="standardBusy" @click="returnToStandardList">取消</button>
              <button class="btn btn-primary" type="submit" :disabled="standardBusy">
                {{ standardState.saving ? '保存中...' : isEditingStandard ? '保存修改' : '保存新增' }}
              </button>
            </div>
          </footer>
        </form>
      </dialog>
    </Teleport>
  </div>
</template>

<script setup>
import { standardNumber } from '../../utils/standardNumber.js'
import axios from 'axios'
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import ChecklistStandardList from '../../components/ChecklistStandardList.vue'
import ChecklistStandardImport from '../../components/ChecklistStandardImport.vue'
import { getStandardValue, isLongStandardField } from '../../utils/checklistStandardDisplay'

const currentUserId = localStorage.getItem('user_id') || ''
const currentRole = localStorage.getItem('user_role') || ''
let localPermissions
try {
  localPermissions = JSON.parse(localStorage.getItem('permissions') || '{}')
} catch {
  localPermissions = {}
}
const hasPermission = currentRole === 'root' || Boolean(localPermissions.manage_checklists)

const loading = ref(false)
const saving = ref(false)
const deletingId = ref(null)
const backupExporting = ref(false)
const backupImporting = ref(false)
const backupFileInputRef = ref(null)
const checklists = ref([])
const selectedChecklist = ref(null)
const standardsPanelRef = ref(null)
const selectedVersionId = ref(null)
const selectedVersion = computed(() => selectedChecklist.value?.versions?.find(v => v.id === Number(selectedVersionId.value)))
const retainedVersion = computed(() => selectedChecklist.value?.versions?.find(v => v.id === selectedChecklist.value.active_version_id))
const newVersion = reactive({ visible: false, name: '', description: '' })
const formatVersionDate = value => value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '—'
function ensureVersion() {
  const versions = selectedChecklist.value?.versions || []
  if (!versions.some(v => v.id === Number(selectedVersionId.value))) selectedVersionId.value = retainedVersion.value?.id || versions[0]?.id
}
async function changeVersion() {
  resetStandardState(standardState, selectedFields.value)
  await fetchStandards(standardState, selectedChecklist.value.id, selectedFields.value, 1)
}
async function createVersion() {
  saving.value = true
  try {
    const { data } = await axios.post(`/api/management/checklists/${selectedChecklist.value.id}/versions`, { version_name: newVersion.name, description: newVersion.description, fields: selectedFields.value })
    selectedVersionId.value = data.version_id; newVersion.visible = false; newVersion.name = ''; newVersion.description = ''
    await fetchChecklists(); openEditDialog(selectedChecklist.value); setMessage(data.message, 'success')
  } catch (e) { setMessage(e.response?.data?.error || '版本创建失败。', 'error') }
  finally { saving.value = false }
}
async function toggleChecklist() {
  const table = selectedChecklist.value
  if (!table || !retainedVersion.value || saving.value) return
  const enabled = !table.is_active
  const prompt = enabled
    ? `启用「${table.table_name}」并恢复 v${retainedVersion.value.version_number}？单独停用的规范仍保持停用。`
    : `停用「${table.table_name}」？所有版本将停止新登记，历史问题仍可生成 AI 报告。保留原版本、规范关联、历史记录和原件，不会永久封存内部规范。`
  if (!window.confirm(prompt)) return
  saving.value = true
  try {
    const { data } = await axios.put(`/api/management/checklists/${table.id}/status`, {
      is_active: enabled, expected_active_version_id: table.active_version_id
    })
    if (selectedChecklist.value?.id === table.id) selectedVersionId.value = table.active_version_id
    await fetchChecklists()
    setMessage(data.message, 'success')
  } catch (e) {
    setMessage(e.response?.data?.error || '检查表状态更新失败。', 'error')
  } finally {
    saving.value = false
  }
}
async function activateVersion() {
  if (!window.confirm(`启用 v${selectedVersion.value.version_number}？关联旧版规范的内部规范将永久封存，旧版不能用于新登记，历史问题仍可查询和生成 AI 报告。`)) return
  saving.value = true
  try {
    const { data } = await axios.post(`/api/management/checklists/${selectedChecklist.value.id}/versions/${selectedVersionId.value}/activate`, { expected_active_version_id: selectedChecklist.value.active_version_id })
    await fetchChecklists(); setMessage(data.message, 'success')
  } catch (e) { setMessage(e.response?.data?.error || '启用失败，原版保持不变。', 'error') }
  finally { saving.value = false }
}
const message = reactive({
  text: '',
  type: 'info'
})

const checklistModeOptions = [
  { value: 'online', label: '线上检查表' },
  { value: 'offline', label: '线下检查表' }
]

const normalizeChecklistMode = (value) => (
  checklistModeOptions.some((option) => option.value === value) ? value : 'online'
)

const checklistModeLabel = (value) => {
  const normalized = normalizeChecklistMode(value)
  return checklistModeOptions.find((option) => option.value === normalized)?.label || '线上检查表'
}

const standardIdRangeLabel = (checklist) => {
  const base = Number(checklist?.standard_id_base || checklist?.id * 1000 || 0)
  if (!base) return '-'
  return `${base}-${base + 999}，之后 ${base / 1000}A000 起`
}

const selectedFields = computed(() => selectedVersion.value?.fields || selectedChecklist.value?.fields || [])

const normalizeKey = (value) => String(value || '')
  .trim()
  .toLowerCase()
  .replace(/[^a-z0-9_]+/g, '_')
  .replace(/^_+|_+$/g, '')
  .replace(/_+/g, '_')

const createDefaultCode = () => {
  const now = new Date()
  const stamp = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
    String(now.getHours()).padStart(2, '0'),
    String(now.getMinutes()).padStart(2, '0'),
    String(now.getSeconds()).padStart(2, '0')
  ].join('')
  const suffix = Math.random().toString(36).slice(2, 6)
  return `checklist_${stamp}_${suffix}`
}

const createFieldKey = (tableCode, index = 1) => {
  const normalizedTableCode = normalizeKey(tableCode || createDefaultCode())
  const orderText = String(Math.max(Number(index) || 1, 1)).padStart(3, '0')
  const suffix = Math.random().toString(36).slice(2, 8)
  return `f_${normalizedTableCode}_${orderText}_${suffix}`
}

const createField = (field = {}, index = 1, tableCode = '') => ({
  local_id: field.local_id || `field_${field.id || Date.now()}_${Math.random().toString(16).slice(2)}`,
  field_key: field.field_key || createFieldKey(tableCode, index),
  field_label: field.field_label || '',
  is_filterable: field.is_filterable ?? true,
  is_register_visible: field.is_register_visible ?? true,
  is_long_text: field.is_long_text ?? false,
  is_scorable: field.is_scorable ?? false
})

const defaultFields = (tableCode) => [
  createField({ field_label: '序号' }, 1, tableCode),
  createField({ field_label: '检查内容' }, 2, tableCode),
  createField({ field_label: '规范要求' }, 3, tableCode),
  createField({ field_label: '检查方法' }, 4, tableCode)
]

const createEmptyForm = () => {
  const tableCode = createDefaultCode()
  return {
    id: null,
    table_code: tableCode,
    table_name: '',
    checklist_mode: 'online',
    description: '',
    is_active: true,
    fields: defaultFields(tableCode)
  }
}

const form = reactive(createEmptyForm())

const createStandardDraft = (fields = []) => ({
  values: fields.reduce((result, field) => {
    result[field.field_key] = ''
    return result
  }, {})
})

const createStandardState = () => ({
  items: [],
  page: 1,
  pageSize: 15,
  total: 0,
  totalPages: 1,
  keyword: '',
  appliedKeyword: '',
  error: '',
  loading: false,
  saving: false,
  deletingId: null,
  draft: createStandardDraft(),
  editingStandardId: null,
  editingDraft: null
})

const createDialog = reactive({ visible: false, error: '' })
const createDialogRef = ref(null)
const standardDialog = reactive({ visible: false, mode: 'list', error: '', notice: '', importBusy: false })
const editDialog = reactive({
  visible: false,
  id: null,
  version_id: null,
  version_number: null,
  revision: null,
  checklist_name: '',
  table_code: '',
  version_name: '',
  checklist_mode: 'online',
  description: '',
  is_active: false,
  fields: [],
  structure_locked: false,
  error: '',
  saving: false
})
const editDialogRef = ref(null)
const editVersionTriggerRef = ref(null)
const versionFieldFlags = [
  { key: 'is_filterable', label: '可筛选' },
  { key: 'is_register_visible', label: '可显示' },
  { key: 'is_scorable', label: '可评分' }
]

const standardState = reactive(createStandardState())
const standardDialogRef = ref(null)
const standardTitleRef = ref(null)
const standardEditorTitleRef = ref(null)
const standardListBodyRef = ref(null)
const togglingStandards = ref(new Set())
const standardBusy = computed(() => standardDialog.importBusy || standardState.saving || standardState.deletingId !== null || togglingStandards.value.size > 0)
const isEditingStandard = computed(() => standardDialog.mode === 'edit')
const activeStandardDraft = computed(() => isEditingStandard.value ? standardState.editingDraft : standardState.draft)
const standardEditorFields = computed(() => {
  const current = isEditingStandard.value
    ? standardState.items.find(item => item.standard_id === standardState.editingStandardId)
    : null
  return selectedFields.value.map(field => ({
    ...field, wide: isLongStandardField(field, getStandardValue(current, field.field_key))
  }))
})
let standardListScroll = 0
let standardRequestSequence = 0
let messageTimer = null

const setMessage = (text, type = 'info') => {
  if (messageTimer) {
    window.clearTimeout(messageTimer)
    messageTimer = null
  }
  message.text = text
  message.type = type
  if (text) {
    messageTimer = window.setTimeout(() => {
      message.text = ''
      messageTimer = null
    }, 2600)
  }
}

const ensureStandardDraftFields = (draft, fields = []) => {
  if (!draft.values) draft.values = {}
  fields.forEach((field) => {
    if (!(field.field_key in draft.values)) draft.values[field.field_key] = ''
  })
}

const resetStandardDraft = (state, fields = []) => {
  state.draft = createStandardDraft(fields)
}

const resetStandardState = (state, fields = []) => {
  standardRequestSequence += 1
  const pageSize = state.pageSize || 15
  state.items = []
  state.page = 1
  state.pageSize = pageSize
  state.total = 0
  state.totalPages = 1
  state.keyword = ''
  state.appliedKeyword = ''
  state.error = ''
  state.loading = false
  state.saving = false
  state.deletingId = null
  state.draft = createStandardDraft(fields)
  state.editingStandardId = null
  state.editingDraft = null
}

const buildStandardPayload = (draft, fields) => {
  if (!fields.length) throw new Error('请先配置检查表字段。')
  const values = {}
  fields.forEach((field) => {
    values[field.field_key] = String(draft?.values?.[field.field_key] ?? '').trim()
  })
  if (!Object.values(values).some((value) => value)) {
    throw new Error('请至少填写一项规范内容。')
  }
  return {
    user_id: currentUserId,
    version_id: selectedVersionId.value,
    values
  }
}

const checklistFieldsPayload = (fields) => fields.map((field) => ({
  field_key: normalizeKey(field.field_key),
  field_label: field.field_label,
  is_filterable: Boolean(field.is_filterable),
  is_register_visible: Boolean(field.is_register_visible),
  is_long_text: Boolean(field.is_long_text),
  is_scorable: Boolean(field.is_scorable)
}))

const buildChecklistPayload = (source) => ({
  user_id: currentUserId,
  table_code: normalizeKey(source.table_code),
  table_name: source.table_name,
  checklist_mode: normalizeChecklistMode(source.checklist_mode),
  description: source.description,
  is_active: source.is_active,
  fields: checklistFieldsPayload(source.fields)
})

const validateFieldRows = (fields, tableCode) => {
  const keys = new Set()
  const labels = new Set()
  for (const [index, field] of fields.entries()) {
    field.field_key = normalizeKey(field.field_key)
    if (!field.field_key) {
      field.field_key = createFieldKey(tableCode, index + 1)
    }
    if (!field.field_label) return '请填写字段名称。'
    if (['id', 'standard_id', 'created_at', 'updated_at'].includes(field.field_key)) {
      return '字段系统标识生成异常，请重新进入页面后再试。'
    }
    if (keys.has(field.field_key)) return '字段系统标识重复，请重新进入页面后再试。'
    if (labels.has(field.field_label)) return `字段名称【${field.field_label}】重复。`
    keys.add(field.field_key)
    labels.add(field.field_label)
  }
  return ''
}

const fetchStandards = async (state, checklistId, fields = [], page = state.page) => {
  if (!checklistId) {
    resetStandardState(state, fields)
    return null
  }
  ensureStandardDraftFields(state.draft, fields)
  if (state.editingDraft) ensureStandardDraftFields(state.editingDraft, fields)
  const sequence = ++standardRequestSequence
  const versionId = selectedVersionId.value
  const keyword = state.keyword
  try {
    state.loading = true
    state.error = ''
    const response = await axios.get(`/api/management/checklists/${checklistId}/standards`, {
      params: {
        user_id: currentUserId,
        version_id: versionId,
        page,
        page_size: state.pageSize,
        keyword,
        _ts: Date.now()
      }
    })
    if (sequence !== standardRequestSequence) return null
    state.items = response.data?.items || []
    state.page = Number(response.data?.page || 1)
    state.pageSize = Number(response.data?.page_size || state.pageSize || 8)
    state.total = Number(response.data?.total || 0)
    state.totalPages = Number(response.data?.total_pages || 1)
    state.appliedKeyword = keyword
    if (!keyword && selectedChecklist.value && String(selectedChecklist.value.id) === String(checklistId)) {
      selectedChecklist.value.standard_count = state.total
    }
    return response.data
  } catch (error) {
    if (sequence === standardRequestSequence) state.error = error?.response?.data?.error || '规范数据加载失败。'
    return null
  } finally {
    if (sequence === standardRequestSequence) state.loading = false
  }
}

const fetchChecklists = async (options = {}) => {
  if (!hasPermission) return
  const reloadStandards = options.reloadStandards !== false
  const previousSelectedId = selectedChecklist.value?.id
  try {
    loading.value = true
    const response = await axios.get('/api/management/checklists', {
      params: {
        user_id: currentUserId,
        _ts: Date.now()
      }
    })
    checklists.value = response.data?.checklists || []
    const nextSelected = previousSelectedId
      ? checklists.value.find((item) => String(item.id) === String(previousSelectedId))
      : checklists.value[0]
    selectedChecklist.value = nextSelected || null
    ensureVersion()
    if (selectedChecklist.value && reloadStandards) {
      await fetchStandards(standardState, selectedChecklist.value.id, selectedFields.value, standardState.page || 1)
    } else if (!selectedChecklist.value) {
      resetStandardState(standardState)
    }
  } catch (error) {
    setMessage(error?.response?.data?.error || '检查表数据加载失败。', 'error')
  } finally {
    loading.value = false
  }
}

const selectChecklist = async (item, options = {}) => {
  selectedChecklist.value = item
  selectedVersionId.value = item.active_version_id || item.versions?.[0]?.id
  resetStandardState(standardState, selectedFields.value)
  await fetchStandards(standardState, item.id, selectedFields.value, 1)
  await nextTick()
  standardsPanelRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  if (!options.silent) setMessage(`已选择【${item.table_name}】。`, 'info')
}

const openCreateDialog = async () => {
  Object.assign(form, createEmptyForm())
  createDialog.error = ''
  createDialog.visible = true
  setMessage('')
  await nextTick()
  createDialogRef.value?.showModal()
}

const closeCreateDialog = () => {
  createDialogRef.value?.close()
  createDialog.visible = false
}

const openEditDialog = async (item) => {
  const version = selectedVersion.value
  if (!item || !version || editDialog.visible) return
  const fields = version.fields || []
  Object.assign(editDialog, {
    visible: true,
    id: item.id,
    version_id: version.id,
    version_number: version.version_number,
    revision: version.revision,
    checklist_name: item.table_name || '未命名检查表',
    table_code: item.table_code || '',
    version_name: version.version_name || '',
    checklist_mode: normalizeChecklistMode(item.checklist_mode),
    description: version.description || '',
    is_active: Boolean(version.is_active),
    fields: fields.length ? fields.map((field, index) => createField(field, index + 1, item.table_code)) : defaultFields(item.table_code),
    structure_locked: Number(version.standard_count) > 0,
    error: '',
    saving: false
  })
  setMessage('')
  await nextTick()
  editDialogRef.value?.showModal()
}

const closeEditDialog = () => {
  if (!editDialog.visible) return
  editDialogRef.value?.close()
  editDialog.visible = false
  editVersionTriggerRef.value?.focus({ preventScroll: true })
}

const cancelEditDialog = () => {
  if (!editDialog.saving) closeEditDialog()
}

const resetStandardNotice = () => {
  standardDialog.error = ''
  standardDialog.notice = ''
}

const openStandardDialog = async () => {
  if (!selectedChecklist.value || standardDialog.visible) return
  standardListScroll = 0
  Object.assign(standardDialog, { visible: true, mode: 'list', error: '', notice: '' })
  await nextTick()
  standardDialogRef.value?.showModal()
}

const closeStandardDialog = () => {
  if (standardBusy.value) return
  standardDialogRef.value?.close()
  standardDialog.visible = false
  standardState.editingStandardId = null
  standardState.editingDraft = null
}

const handleStandardCancel = () => {
  if (standardDialog.mode === 'list') closeStandardDialog()
  else returnToStandardList()
}

const loadStandardList = async (page) => {
  if (standardBusy.value || standardState.loading) return
  resetStandardNotice()
  await fetchStandards(standardState, selectedChecklist.value.id, selectedFields.value, page)
  standardListBodyRef.value?.scrollTo({ top: 0 })
}

const clearStandardSearch = () => {
  standardState.keyword = ''
  return loadStandardList(1)
}

const showStandardEditor = async (mode) => {
  resetStandardNotice()
  standardListScroll = standardListBodyRef.value?.scrollTop || 0
  standardDialog.mode = mode
  await nextTick()
  standardEditorTitleRef.value?.focus()
}

const openNewStandard = () => {
  if (standardBusy.value || !selectedFields.value.length) return
  resetStandardDraft(standardState, selectedFields.value)
  return showStandardEditor('create')
}

const returnToStandardList = async () => {
  if (standardBusy.value) return
  resetStandardNotice()
  standardState.editingStandardId = null
  standardState.editingDraft = null
  standardDialog.mode = 'list'
  await nextTick()
  standardTitleRef.value?.focus({ preventScroll: true })
  standardListBodyRef.value?.scrollTo({ top: standardListScroll })
}

const toggleStandard = async (item) => {
  if (standardBusy.value) return
  if (item.standard_enabled !== false && !window.confirm(`单独停用外部规范 ${standardNumber(item.standard_id)}？关联的内部规范将永久封存，重新启用也不会恢复。仅需暂停整张表时，请使用「停用检查表」。`)) return
  resetStandardNotice()
  togglingStandards.value.add(item.standard_id)
  try {
    const { data } = await axios.put(`/api/management/checklists/${selectedChecklist.value.id}/standards/${item.standard_id}/status`, { is_active: item.standard_enabled === false })
    item.standard_enabled = data.is_active
    item.is_active = data.is_active && (selectedVersion.value?.is_active ?? selectedChecklist.value.is_active)
  } catch (error) {
    standardDialog.error = error.response?.data?.error || '规范状态保存失败，请重试。'
  } finally { togglingStandards.value.delete(item.standard_id) }
}

const insertFieldAt = (fields, tableCode, index) => {
  const safeIndex = Math.min(Math.max(Number(index) || 0, 0), fields.length)
  fields.splice(safeIndex, 0, createField({}, safeIndex + 1, tableCode))
}

const moveFieldInList = (fields, index, direction) => {
  const targetIndex = index + direction
  if (targetIndex < 0 || targetIndex >= fields.length) return
  const [field] = fields.splice(index, 1)
  fields.splice(targetIndex, 0, field)
}

const addField = () => {
  insertFieldAt(form.fields, form.table_code, form.fields.length)
}

const insertFieldBefore = (index) => {
  insertFieldAt(form.fields, form.table_code, index)
}

const insertFieldAfter = (index) => {
  insertFieldAt(form.fields, form.table_code, index + 1)
}

const moveFieldUp = (index) => {
  moveFieldInList(form.fields, index, -1)
}

const moveFieldDown = (index) => {
  moveFieldInList(form.fields, index, 1)
}

const removeField = (index) => {
  form.fields.splice(index, 1)
}

const addEditField = () => {
  insertFieldAt(editDialog.fields, editDialog.table_code, editDialog.fields.length)
}

const insertEditFieldBefore = (index) => {
  insertFieldAt(editDialog.fields, editDialog.table_code, index)
}

const insertEditFieldAfter = (index) => {
  insertFieldAt(editDialog.fields, editDialog.table_code, index + 1)
}

const moveEditFieldUp = (index) => {
  moveFieldInList(editDialog.fields, index, -1)
}

const moveEditFieldDown = (index) => {
  moveFieldInList(editDialog.fields, index, 1)
}

const removeEditField = (index) => {
  editDialog.fields.splice(index, 1)
}

const saveChecklist = async () => {
  createDialog.error = validateFieldRows(form.fields, form.table_code) || ''
  if (createDialog.error) return

  try {
    saving.value = true
    const response = await axios.post('/api/management/checklists', buildChecklistPayload(form))
    const newId = response.data?.id
    closeCreateDialog()
    setMessage(response.data?.message || '检查表已创建。', 'success')
    await fetchChecklists({ reloadStandards: false })
    const latest = checklists.value.find((item) => String(item.id) === String(newId))
    if (latest) await selectChecklist(latest, { silent: true })
  } catch (error) {
    const reason = error?.response?.data?.error || '检查表创建失败。'
    if (createDialog.visible) createDialog.error = reason
    else setMessage(reason, 'error')
  } finally {
    saving.value = false
  }
}

const saveEditDialog = async () => {
  if (!editDialog.id || !editDialog.version_id || editDialog.saving) return
  editDialog.error = editDialog.version_name ? validateFieldRows(editDialog.fields, editDialog.table_code) : '请填写版本名称。'
  if (editDialog.error) return

  try {
    editDialog.saving = true
    const response = await axios.put(`/api/management/checklists/${editDialog.id}/versions/${editDialog.version_id}`, {
      version_name: editDialog.version_name,
      revision: editDialog.revision,
      description: editDialog.description,
      fields: checklistFieldsPayload(editDialog.fields)
    })
    await fetchChecklists()
    closeEditDialog()
    setMessage(response.data?.message || '版本设置已保存。', 'success')
  } catch (error) {
    editDialog.error = error?.response?.data?.error || '版本设置保存失败，请重试。'
  } finally {
    editDialog.saving = false
  }
}

const deleteChecklist = async (item) => {
  if (!item?.id) return
  const confirmed = window.confirm(`确定删除【${item.table_name || '当前检查表'}】吗？删除会同时移除字段结构、规范数据和对应物理表。`)
  if (!confirmed) return

  try {
    deletingId.value = item.id
    setMessage('')
    const response = await axios.delete(`/api/management/checklists/${item.id}`, {
      data: { user_id: currentUserId }
    })
    if (String(editDialog.id) === String(item.id)) closeEditDialog()
    if (selectedChecklist.value && String(selectedChecklist.value.id) === String(item.id)) {
      selectedChecklist.value = null
      closeStandardDialog()
    }
    await fetchChecklists()
    setMessage(response.data?.message || '检查表已删除。', 'success')
  } catch (error) {
    setMessage(error?.response?.data?.error || '检查表删除失败。', 'error')
  } finally {
    deletingId.value = null
  }
}

const getDownloadFileName = (disposition, fallback) => {
  const value = String(disposition || '')
  const matched = value.match(/filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i)
  return decodeURIComponent(matched?.[1] || matched?.[2] || '') || fallback
}

const exportBackup = async () => {
  try {
    backupExporting.value = true
    setMessage('')
    const response = await axios.get('/api/management/checklists/export', {
      params: {
        user_id: currentUserId,
        _ts: Date.now()
      },
      responseType: 'blob'
    })
    const blobUrl = window.URL.createObjectURL(response.data)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = getDownloadFileName(
      response.headers['content-disposition'],
      `ywddzx_checklists_backup_${new Date().toISOString().slice(0, 10)}.json`
    )
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(blobUrl)
    setMessage('巡检表数据备份文件已生成。', 'success')
  } catch (error) {
    setMessage(error?.response?.data?.error || '巡检表数据导出失败。', 'error')
  } finally {
    backupExporting.value = false
  }
}

const triggerBackupImport = () => {
  backupFileInputRef.value?.click()
}

const importBackup = async (event) => {
  const input = event.target
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  if (!file.name.toLowerCase().endsWith('.json')) {
    setMessage('只能导入 JSON 格式的巡检表备份文件。', 'error')
    return
  }

  const confirmed = window.confirm('导入备份会覆盖当前所有巡检表配置与规范数据。若当前检查表已被业务数据引用且备份不包含它，系统会阻止导入。确定继续吗？')
  if (!confirmed) return

  try {
    backupImporting.value = true
    setMessage('')
    const formData = new FormData()
    formData.append('user_id', currentUserId)
    formData.append('file', file)
    const response = await axios.post('/api/management/checklists/import', formData)
    closeCreateDialog()
    closeEditDialog()
    closeStandardDialog()
    selectedChecklist.value = null
    setMessage(response.data?.message || '巡检表备份已导入。', 'success')
    await fetchChecklists()
  } catch (error) {
    setMessage(error?.response?.data?.error || '巡检表备份导入失败。', 'error')
  } finally {
    backupImporting.value = false
  }
}

const refreshChecklistMetaAfterStandardChange = async (state, checklistId, fields, page = state.page) => {
  await fetchStandards(state, checklistId, fields, page)
  await fetchChecklists({ reloadStandards: false })
  const latest = checklists.value.find((item) => String(item.id) === String(checklistId))
  if (latest) selectedChecklist.value = latest
}

const finishStandardImport = async ({ count, first_id, last_id }) => {
  const version = selectedVersion.value
  const lastPage = Math.ceil((Number(version.standard_count || 0) + count) / standardState.pageSize)
  standardState.keyword = ''
  standardListScroll = 0
  try {
    await refreshChecklistMetaAfterStandardChange(standardState, selectedChecklist.value.id, selectedFields.value, lastPage)
  } finally {
    standardDialog.importBusy = false
    await returnToStandardList()
    const ids = count === 1 ? standardNumber(first_id) : `首号 ${standardNumber(first_id)}，末号 ${standardNumber(last_id)}`
    standardDialog.notice = `已向 v${version.version_number} 导入 ${count} 条规范，外部规范 ID：${ids}。版本启用状态未变。`
  }
}

const startEditStandard = (item) => {
  if (standardBusy.value) return
  standardState.editingStandardId = item.standard_id
  standardState.editingDraft = {
    values: selectedFields.value.reduce((result, field) => {
      result[field.field_key] = getStandardValue(item, field.field_key)
      return result
    }, {})
  }
  return showStandardEditor('edit')
}

const saveStandardEditor = async () => {
  const checklistId = selectedChecklist.value?.id
  if (!checklistId || !activeStandardDraft.value || standardBusy.value) return
  const fields = selectedFields.value
  const editing = isEditingStandard.value
  const url = `/api/management/checklists/${checklistId}/standards`
  let notice = ''
  try {
    standardState.saving = true
    resetStandardNotice()
    const payload = buildStandardPayload(activeStandardDraft.value, fields)
    const response = editing
      ? await axios.put(`${url}/${encodeURIComponent(standardState.editingStandardId)}`, payload)
      : await axios.post(url, payload)
    await refreshChecklistMetaAfterStandardChange(standardState, checklistId, fields, editing ? standardState.page : 1)
    notice = response.data?.message || (editing ? '规范数据已保存。' : '规范数据已新增。')
  } catch (error) {
    standardDialog.error = error?.response?.data?.error || error?.message || '规范数据保存失败。'
  } finally {
    standardState.saving = false
  }
  if (notice) {
    if (!editing) standardListScroll = 0
    await returnToStandardList()
    standardDialog.notice = notice
  }
}

const deleteStandard = async (state, checklistId, fields = [], item) => {
  if (!checklistId || !item?.standard_id || standardBusy.value) return
  const confirmed = window.confirm(`确定删除外部规范ID【${standardNumber(item.standard_id)}】吗？`)
  if (!confirmed) return

  try {
    state.deletingId = item.standard_id
    resetStandardNotice()
    const response = await axios.delete(
      `/api/management/checklists/${checklistId}/standards/${encodeURIComponent(item.standard_id)}`,
      { data: { user_id: currentUserId, version_id: selectedVersionId.value } }
    )
    const nextPage = state.items.length <= 1 && state.page > 1 ? state.page - 1 : state.page
    await refreshChecklistMetaAfterStandardChange(state, checklistId, fields, nextPage)
    standardDialog.notice = response.data?.message || '规范数据已删除。'
  } catch (error) {
    standardDialog.error = error?.response?.data?.error || '规范数据删除失败。'
  } finally {
    state.deletingId = null
  }
}

const changeStandardPage = (state, checklistId, fields = [], page) => {
  fetchStandards(state, checklistId, fields, page)
}

onMounted(fetchChecklists)
</script>

<style scoped>
.version-workspace{padding:20px;background:linear-gradient(115deg,#edf6f7,#f4f7fb);border:1px solid #c4dbe2;border-radius:14px;margin:18px 0;color:#294b65}.version-workspace label{display:block;font-weight:700;margin-bottom:8px}.version-workspace select{width:100%;padding:12px;border:1px solid #acc6d4;background:white;border-radius:9px;font:inherit;color:#173b56}.version-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}.version-workspace p,.version-create p{font-size:14px;line-height:1.7}.version-footnote,.version-workspace small{font-size:12px;color:#688296}.version-overlay{position:fixed;inset:0;z-index:4000;display:grid;place-items:center;background:#102d4766;padding:20px}.version-create{width:min(600px,95vw);padding:28px;max-height:90dvh;overflow:auto}.version-create label{display:grid;gap:8px;margin:16px 0;font-weight:600}.version-create input,.version-create textarea{padding:12px;border:1px solid #b9cddc;border-radius:8px;font:inherit}.standards-panel{min-height:100%}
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
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}

.page-kicker,
.section-kicker {
  display: inline-flex;
  padding: 6px 12px;
  border-radius: 999px;
  background: #ecfeff;
  color: #0e7490;
  font-size: 12px;
  font-weight: 900;
  margin-bottom: 10px;
}

.page-header h2,
.section-head h3,
.pane-head h3 {
  margin: 0;
  color: #0f172a;
}

.page-header h2 {
  font-size: 32px;
}

.page-desc,
.pane-head p,
.checklist-item p,
.dialog-head p {
  margin: 8px 0 0;
  color: #64748b;
  font-size: 14px;
  line-height: 1.8;
}

.header-actions,
.form-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.message-card {
  position: fixed;
  top: 96px;
  left: 50%;
  z-index: 160;
  min-width: min(420px, calc(100vw - 40px));
  text-align: center;
  padding: 13px 16px;
  border-radius: 16px;
  border: 1px solid #bfdbfe;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 14px;
  font-weight: 800;
  box-shadow: 0 20px 46px rgba(15, 23, 42, 0.18);
  transform: translateX(-50%);
  animation: toast-flash 2.6s ease both;
}

.message-card.success {
  border-color: #bbf7d0;
  background: #ecfdf5;
  color: #15803d;
}

.message-card.error {
  border-color: #fecaca;
  background: #fef2f2;
  color: #dc2626;
}

@keyframes toast-flash {
  0% {
    opacity: 0;
    transform: translate(-50%, -12px) scale(0.96);
  }
  12%,
  78% {
    opacity: 1;
    transform: translate(-50%, 0) scale(1);
  }
  18%,
  30% {
    filter: brightness(1.08);
  }
  24%,
  36% {
    filter: brightness(1);
  }
  100% {
    opacity: 0;
    transform: translate(-50%, -8px) scale(0.98);
  }
}

.management-layout {
  display: grid;
  grid-template-columns: minmax(320px, 390px) minmax(0, 1fr);
  gap: 20px;
  align-items: stretch;
}

.list-card,
.standards-card {
  padding: 20px;
  scroll-margin-top: 110px;
}

.section-head,
.pane-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.checklist-pane-head { flex-wrap: wrap; }
.checklist-pane-title { flex: 1 1 230px; min-width: 0; overflow-wrap: anywhere; }
.family-state, .family-state > div { display: flex; align-items: center; gap: 8px 14px; flex-wrap: wrap; }
.family-state { justify-content: space-between; border-bottom: 1px solid #c4dbe2; padding-bottom: 12px; margin-bottom: 14px; font-size: 13px; }
.family-state strong { color: #087962; display: inline-flex; align-items: center; gap: 7px; }
.family-state strong::before { content: ''; background: currentColor; width: 8px; height: 8px; border-radius: 50%; }
.family-state.paused strong { color: #a34910; }
.family-state button { color: #9a3412; border: 1px solid #f5c997; background: #fffaf2; padding: 8px 14px; border-radius: 9px; cursor: pointer; font: inherit; font-weight: 700; }
.family-state.paused button { background: #047866; color: white; border-color: #047866; }
.family-state button:enabled:hover { filter: brightness(.94); }
.family-state button:disabled { opacity: .55; cursor: wait; }
.checklist-pane-actions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  width: min(420px, 100%);
  margin-inline-start: auto;
}

.checklist-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: visible;
  padding-right: 4px;
}

.checklist-item {
  width: 100%;
  border: 1px solid #e2e8f0;
  background: #fff;
  border-radius: 18px;
  padding: 15px;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 12px;
  cursor: pointer;
  transition: all 0.18s ease;
}

.checklist-item:hover,
.checklist-item.active {
  border-color: #67e8f9;
  background: linear-gradient(180deg, #ecfeff 0%, #ffffff 100%);
}

.table-code {
  color: #0891b2;
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0.04em;
}

.checklist-item strong {
  display: block;
  margin-top: 5px;
  color: #0f172a;
  font-size: 16px;
}

.item-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  color: #64748b;
  font-size: 12px;
  font-weight: 800;
}

.item-actions {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  flex-wrap: wrap;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  min-height: 26px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 900;
}

.status-pill.success {
  background: #ecfdf5;
  color: #15803d;
}

.status-pill.neutral {
  background: #f1f5f9;
  color: #475569;
}

.status-pill.info {
  background: #eff6ff;
  color: #2563eb;
}

.status-pill.warning {
  background: #fff7ed;
  color: #c2410c;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.summary-grid div {
  padding: 14px;
  border-radius: 16px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
}

.summary-grid span {
  display: block;
  color: #64748b;
  font-size: 12px;
  font-weight: 800;
  margin-bottom: 6px;
}

.summary-grid strong {
  color: #0f172a;
  word-break: break-word;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.form-field,
.switch-field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.form-field span,
.switch-field span {
  color: #334155;
  font-size: 13px;
  font-weight: 900;
}

.form-field input,
.form-field select,
.form-field textarea {
  width: 100%;
  border: 1px solid #d7e0ea;
  border-radius: 14px;
  background: #fff;
  padding: 11px 12px;
  color: #0f172a;
  font-size: 14px;
  box-sizing: border-box;
}

.form-field input:disabled {
  background: #f1f5f9;
  color: #64748b;
}

.form-field small {
  color: #64748b;
  font-size: 12px;
  line-height: 1.5;
}

.span-2 {
  grid-column: 1 / -1;
}

.auto-code-field {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: center;
}

.auto-code-field input {
  cursor: not-allowed;
  border-color: #cbd5e1;
  background: #f1f5f9;
  color: #64748b;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

.auto-code-field strong {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 42px;
  padding: 0 12px;
  border-radius: 12px;
  background: #e2e8f0;
  color: #475569;
  font-size: 12px;
  font-weight: 900;
  white-space: nowrap;
}

.switch-field {
  flex-direction: row;
  align-items: center;
  min-height: 44px;
}

.field-table {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.field-row {
  display: grid;
  grid-template-columns: 150px minmax(220px, 1fr) 190px minmax(220px, auto);
  gap: 10px;
  align-items: center;
  padding: 10px;
  border-radius: 16px;
  border: 1px solid #e2e8f0;
  background: #fff;
}

.field-row-head {
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  font-weight: 900;
}

.field-row input[type='text'] {
  width: 100%;
  border: 1px solid #d7e0ea;
  border-radius: 12px;
  padding: 10px;
  box-sizing: border-box;
}

.field-order-control {
  display: flex;
  align-items: center;
  gap: 8px;
}

.field-order-control strong {
  min-width: 42px;
  min-height: 32px;
  padding: 0 10px;
  border-radius: 999px;
  background: #ecfeff;
  color: #0e7490;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 900;
}

.field-order-control > div,
.field-action-group {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.field-action-group {
  justify-content: flex-start;
}

.field-flag-group {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.mini-icon-btn {
  min-height: 30px;
  padding: 0 9px;
  border-radius: 10px;
  border: 1px solid #dbeafe;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 900;
  cursor: pointer;
  transition: all 0.18s ease;
}

.mini-icon-btn:hover:not(:disabled) {
  border-color: #93c5fd;
  background: #dbeafe;
}

.mini-icon-btn:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.mini-check {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid #dbeafe;
  background: #f8fafc;
  color: #334155;
  font-size: 13px;
  font-weight: 800;
  cursor: pointer;
}

.mini-check:has(input:checked) {
  border-color: #93c5fd;
  background: #eff6ff;
  color: #1d4ed8;
}

.mini-check input {
  width: 14px;
  height: 14px;
  accent-color: #2563eb;
}

.schema-note {
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 14px;
  background: #fffbeb;
  color: #92400e;
  font-size: 13px;
  line-height: 1.7;
}

.embedded-list-card {
  border: 1px solid #dbe4ee;
  border-radius: 16px;
  background: #fff;
  padding: 14px;
}

.standard-toolbar,
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.standard-toolbar strong {
  display: block;
  color: #0f172a;
  font-size: 16px;
  margin-bottom: 5px;
}

.standard-toolbar span {
  color: #64748b;
  font-size: 13px;
  line-height: 1.6;
}

.standard-toolbar {
  align-items: flex-start;
  flex-wrap: wrap;
  margin-bottom: 14px;
}

.standard-toolbar-controls {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}

.standard-search {
  min-width: min(250px, 100%);
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
}

.standard-search input,
.standard-toolbar-controls select {
  min-height: 38px;
  border: 1px solid #d7e0ea;
  border-radius: 12px;
  background: #fff;
  padding: 0 12px;
  color: #0f172a;
  font-size: 13px;
  box-sizing: border-box;
}

.standard-search input { width: 100%; min-width: 0; }

.standard-empty {
  min-height: 150px;
  border: 1px dashed #cbd5e1;
  border-radius: 18px;
  background: #f8fafc;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #64748b;
  font-size: 14px;
  line-height: 1.8;
  text-align: center;
}

.pagination-bar {
  margin-top: 14px;
  color: #64748b;
  font-size: 13px;
  font-weight: 800;
}

.pagination-bar > div {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.empty-block,
.permission-card {
  min-height: 240px;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  color: #64748b;
  line-height: 1.8;
}

.empty-standards {
  min-height: 560px;
}

.permission-card {
  flex-direction: column;
  margin: 24px;
  padding: 32px;
}

.permission-icon {
  width: 56px;
  height: 56px;
  border-radius: 999px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #ecfeff;
  color: #0891b2;
  font-size: 28px;
  font-weight: 900;
  margin-bottom: 14px;
}

.permission-title {
  font-size: 22px;
  font-weight: 900;
  color: #0f172a;
  margin-bottom: 8px;
}

.permission-desc {
  color: #64748b;
  font-size: 14px;
}

.btn {
  min-height: 42px;
  padding: 0 16px;
  border-radius: 12px;
  border: 1px solid #d7e0ea;
  background: #fff;
  color: #0f172a;
  font-size: 14px;
  font-weight: 800;
  cursor: pointer;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.18s ease;
}

.btn-sm {
  min-height: 34px;
  padding: 0 12px;
  font-size: 12px;
}

.btn-primary {
  border-color: #0891b2;
  background: #0891b2;
  color: #fff;
}

.btn.checklist-action {
  gap: 6px;
  height: auto;
  padding-inline: 8px;
  border-color: #c5dee7;
  background: #ecf6f8;
  color: #175269;
  font-size: 13px;
  line-height: 1.3;
}
.checklist-action svg { flex: none; width: 16px; height: 16px; }
.checklist-action span { min-width: 0; }
.btn.checklist-action:hover:not(:disabled) { border-color: #8cbfcf; background: #dcf0f4; }
.checklist-action:focus-visible { outline: 2px solid #0e7490; outline-offset: 2px; }

.btn-version-maintenance {
  gap: 8px;
  border-color: #93551e;
  background: #93551e;
  color: #fff;
  white-space: nowrap;
}

.btn-version-maintenance:hover:not(:disabled) { border-color: #773f12; background: #773f12; }

.btn-danger {
  border-color: #fecaca;
  background: #fef2f2;
  color: #dc2626;
}

.btn-import {
  border-color: #fed7aa;
  background: #fff7ed;
  color: #c2410c;
}

.btn:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}

.hidden-file-input {
  display: none;
}

.create-dialog::backdrop { background: #13263c70; backdrop-filter: blur(4px); }
.create-error { padding: 10px 18px; color: #a52424; background: #fff1f0; }
.create-dialog {
  width: min(940px, calc(100vw - 32px));
  max-width: none;
  height: calc(100dvh - 32px);
  max-height: none;
  margin: auto 16px auto auto;
  color: #183449;
  box-sizing: border-box;
  padding: 0;
  overflow: hidden;
}
.create-dialog[open] {
  display: flex;
  flex-direction: column;
}

.version-editor {
  --edition-gutter: 14px;
  --edition-padding: clamp(12px, 2.2vw, 24px);
  --edition-border: #dde5ed;
  --edition-ink: #183449;
  --edition-muted: #52677a;
  width: min(980px, calc(100% - 2 * var(--edition-gutter)));
  max-width: none;
  max-height: calc(100dvh - 2 * var(--edition-gutter));
  box-sizing: border-box;
  padding: 0;
  overflow: hidden;
  background: #f5f8fa;
  color: var(--edition-ink);
}

.version-editor[open] { display: flex; flex-direction: column; }
.version-editor::backdrop { background: #13263c70; backdrop-filter: blur(4px); }
.version-editor :is(button, input, textarea):focus-visible { outline: 2px solid #93551e; outline-offset: 2px; }
.version-editor-head {
  display: grid; flex: none; align-items: center; gap: 12px;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  padding: 16px var(--edition-padding);
  border-bottom: 1px solid var(--edition-border);
  background: linear-gradient(108deg, #fff2df, #fff 64%);
}
.version-mark {
  display: grid; place-items: center; min-width: 46px; min-height: 46px; padding: 2px 6px;
  border: 1px solid #ecd5b4; border-radius: 13px; background: #fff8ed; color: #814615;
  font-size: 16px; font-weight: 900; font-variant-numeric: tabular-nums;
}
.version-editor-heading h3 { margin: 0; font-size: clamp(18px, 2vw, 23px); line-height: 1.3; }
.version-editor-heading p { margin: 4px 0 0; color: var(--edition-muted); font-size: 13px; overflow-wrap: anywhere; }
.version-editor-head .status-pill { white-space: nowrap; }
.version-editor .version-close { border: 1px solid var(--edition-border); background: #fff; }
.version-close:hover:not(:disabled) { background: #f1f5f8; }
.version-close:disabled { opacity: 0.6; cursor: wait; }
.version-form { display: flex; flex: 1; flex-direction: column; min-height: 0; }
.version-editor-scroll {
  display: flex; flex: 1; flex-direction: column; gap: 12px; min-height: 0;
  padding: 14px var(--edition-padding); overflow: auto; overscroll-behavior: contain;
}
.version-editor-section {
  flex: none; min-width: 0; padding: 14px; border: 1px solid var(--edition-border); border-radius: 14px; background: #fff;
}
.version-section-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.version-section-heading h4 { margin: 0; font-size: 16px; }
.version-section-number {
  padding: 3px 7px; border-radius: 6px; background: #fff0db; color: #854919;
  font-size: 11px; font-weight: 900; font-variant-numeric: tabular-nums;
}
.version-field-count { color: var(--edition-muted); font-size: 12px; }
.version-add-field { margin-inline-start: auto; white-space: nowrap; }
.version-info-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr); gap: 12px; }
.version-info-grid > label { min-width: 0; }
.version-info-grid textarea { min-height: 60px; resize: vertical; }
.version-identity {
  display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 12px 0 0; padding: 9px 10px;
  border-radius: 8px; background: #f4f7fa; color: var(--edition-muted); font-size: 12px;
}
.version-identity > div { display: flex; align-items: baseline; flex-wrap: wrap; gap: 3px 8px; min-width: 0; }
.version-identity dt { font-weight: 750; }
.version-identity dd { min-width: 0; margin: 0; color: var(--edition-ink); overflow-wrap: anywhere; }
.version-field-note, .version-flag-guide { margin: 0 0 10px; color: var(--edition-muted); font-size: 12px; line-height: 1.6; }
.version-field-note.locked { padding: 8px 10px; border-radius: 8px; background: #fff6e8; color: #774418; }
.version-flag-guide { margin: 10px 0 0; }
.version-field-list { padding: 0; margin: 0; list-style: none; border: 1px solid var(--edition-border); border-radius: 10px; overflow: hidden; }
.version-field-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 8px 12px; padding: 8px 10px; }
.version-field-row:has(.version-field-actions) { grid-template-columns: minmax(0, 1fr) auto auto; }
.version-field-row + .version-field-row { border-top: 1px solid #e8eef3; }
.version-field-row:nth-child(even) { background: #f7f9fb; }
.version-field-name { display: flex; align-items: center; gap: 8px; min-width: 0; }
.version-field-name strong { font-size: 14px; overflow-wrap: anywhere; }
.version-field-index {
  flex: none; min-width: 25px; padding: 3px 4px; border-radius: 6px;
  background: #edf2f6; color: #4a6376; font-size: 11px; font-weight: 900; text-align: center;
}
.version-field-name input {
  width: 100%; min-width: 0; padding: 7px 8px; border: 1px solid var(--edition-border);
  border-radius: 8px; background: #fff; color: var(--edition-ink); font-size: 13px;
}
.version-field-flags, .version-field-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.version-field-flags .mini-check { padding-inline: 7px; font-size: 12px; white-space: nowrap; }
.version-field-actions { justify-content: flex-end; }
.version-field-actions .btn-sm { min-height: 30px; padding-inline: 9px; }
.version-editor-footer { flex: none; padding: 10px var(--edition-padding); border-top: 1px solid var(--edition-border); background: #fff; }
.version-footer-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.version-footer-row > span { color: var(--edition-muted); font-size: 12px; }
.version-footer-row > div { display: flex; gap: 8px; margin-inline-start: auto; }
.version-edit-error {
  max-height: min(100px, 22dvh); overflow-y: auto; margin: 0 0 8px; padding: 8px 10px;
  border: 1px solid #f1c9cf; border-radius: 8px; background: #fff3f3; color: #9f293e; font-size: 13px; overflow-wrap: anywhere;
}

@media (max-width: 820px) {
  .version-field-row:has(.version-field-actions) { grid-template-columns: minmax(0, 1fr) auto; }
  .version-field-actions { grid-column: 1 / -1; }
}

@media (max-width: 570px) {
  .version-editor { --edition-gutter: 8px; }
  .version-editor-head { grid-template-columns: auto minmax(0, 1fr) auto; gap: 5px 9px; padding-block: 10px; }
  .version-mark { min-width: 36px; min-height: 38px; }
  .version-editor-head .status-pill { grid-area: 2 / 2; justify-self: start; min-height: 0; }
  .version-editor-head .version-close { grid-area: 1 / 3; }
  .version-editor-section { padding: 10px; }
  .version-info-grid, .version-field-row, .version-field-row:has(.version-field-actions) { grid-template-columns: minmax(0, 1fr); }
  .version-field-row { gap: 6px; padding: 7px 8px; }
  .version-field-flags .mini-check { padding-inline: 6px; }
}

.standard-dialog {
  --drawer-gutter: 14px;
  --drawer-padding: clamp(14px, 2vw, 24px);
  inset: 0 0 0 auto;
  width: min(1000px, calc(100% - 2 * var(--drawer-gutter)));
  height: calc(100dvh - 2 * var(--drawer-gutter));
  max-width: none;
  max-height: none;
  box-sizing: border-box;
  margin: var(--drawer-gutter);
  padding: 0;
  overflow: hidden;
  background: #f7fafc;
  color: #183449;
}

.standard-dialog[open] { display: flex; flex-direction: column; }
.standard-dialog::backdrop { background: #13263c70; backdrop-filter: blur(4px); }
.standard-dialog-head {
  display: flex; flex: none; justify-content: space-between; align-items: flex-start; gap: 12px;
  padding: 16px var(--drawer-padding);
  border-bottom: 1px solid #d9e7ed;
  background: linear-gradient(112deg, #eaf6f8, #fff 66%);
}
.standard-dialog-head > div { min-width: 0; }
.standard-dialog-kicker { color: #0e7490; font-size: 12px; font-weight: 800; letter-spacing: .06em; }
.standard-dialog-head h3 {
  margin: 4px 0 0; color: #102f46; font-size: clamp(18px, 2vw, 23px);
  line-height: 1.35; overflow-wrap: anywhere;
}
.standard-version-meta {
  display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px;
  margin-top: 5px; color: #4e6678; font-size: 12px; overflow-wrap: anywhere;
}
.standard-version-meta .status-pill { box-sizing: border-box; min-height: 22px; padding: 2px 8px; white-space: nowrap; }
.standard-dialog .standard-close {
  flex: none; width: 38px; height: 38px; border: 1px solid #d9e7ed;
  background: #fff; color: #456277; box-shadow: none;
}
.standard-close:hover:not(:disabled) { background: #eaf3f6; }
.standard-close:disabled, .standard-switch:disabled { opacity: .6; cursor: wait; }
.standard-dialog-toolbar {
  display: grid; flex: none; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; align-items: center;
  padding: 12px var(--drawer-padding);
  background: #fff; border-bottom: 1px solid #e2ebf0;
}
.standard-dialog-toolbar .standard-search { min-width: 0; }
.standard-dialog-toolbar .btn-sm { min-height: 38px; }
.standard-dialog-toolbar .standard-import { color: #11685f; border: 1px solid #99c9bf; background: #f0faf7; }
.standard-dialog-toolbar .standard-import:hover:not(:disabled) { background: #dff4ed; border-color: #5eaa99; }
.standard-dialog .btn { white-space: nowrap; }
.standard-dialog :is(button, input, select, textarea):focus-visible { outline: 2px solid #0e7490; outline-offset: 2px; }
.standard-add { gap: 6px; }
.standard-add span { font-size: 16px; line-height: 1; }
.standard-dialog-scroll {
  flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  padding: 12px var(--drawer-padding) 18px;
}
.standard-list-hint { margin: 0 0 10px; color: #53697d; font-size: 12px; line-height: 1.6; }
.standard-empty-actions { flex-direction: column; gap: 10px; padding: 16px; }
.standard-switch {
  min-height: 34px; display: inline-flex; align-items: center; gap: 6px; padding: 3px 7px;
  border: 1px solid #dce7ee; border-radius: 10px; background: #f8fafc; color: #52687a;
  font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap;
}
.switch-track { display: flex; align-items: center; width: 29px; height: 17px; border-radius: 12px; background: #758b9b; padding: 2px; box-sizing: border-box; }
.switch-track > span { width: 13px; height: 13px; border-radius: 50%; background: white; }
.standard-switch.enabled { color: #176448; background: #f0faf4; border-color: #cbe8d9; }
.standard-switch.enabled .switch-track { background: #258658; }
.standard-switch.enabled .switch-track > span { transform: translateX(12px); }
.standard-delete { background: #fff; border-color: #f2dade; color: #b42336; }
.standard-delete:hover:not(:disabled) { background: #fff1f3; }
.standard-dialog-footer {
  display: flex; flex: none; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px var(--drawer-padding); border-top: 1px solid #dfe9ef; background: #fff;
  color: #4e6678; font-size: 13px;
}
.standard-dialog-footer strong { color: #17394d; }
.standard-dialog-footer nav, .standard-editor-footer > div { display: flex; gap: 8px; }
.standard-dialog-editor { display: flex; flex: 1; min-height: 0; flex-direction: column; }
.standard-editor-heading { margin-bottom: 14px; }
.standard-editor-heading h4 { margin: 0; color: #193951; font-size: 18px; }
.standard-editor-heading p { margin: 5px 0 0; color: #52687a; font-size: 13px; line-height: 1.6; }
.standard-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.standard-form-grid .wide { grid-column: 1 / -1; }
.standard-form-grid textarea { line-height: 1.6; resize: vertical; }
.standard-editor-footer > div { margin-inline-start: auto; }
.standard-feedback { flex: none; padding: 8px var(--drawer-padding) 0; }
.standard-notice {
  margin: 0; padding: 8px 10px; border: 1px solid #c7e6d4; border-radius: 8px;
  color: #176448; background: #eef9f3; font-size: 13px; overflow-wrap: anywhere;
}
.standard-notice.error { background: #fff3f3; border-color: #f1c9cf; color: #9f293e; }

.public-field-dialog {
  width: min(980px, calc(100vw - 32px));
}

.dialog-head {
  padding: 22px 24px 18px;
  border-bottom: 1px solid #e2e8f0;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}

.dialog-head h3 {
  margin: 0;
  color: #0f172a;
  font-size: 24px;
}

.dialog-close {
  width: 38px;
  height: 38px;
  border: 0;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 24px;
  line-height: 1;
  cursor: pointer;
}

.dialog-body {
  flex: 1;
  min-height: 0;
  overscroll-behavior: contain;
  overflow: auto;
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.edit-section {
  border: 1px solid #e2e8f0;
  border-radius: 20px;
  padding: 18px;
  background: #fff;
}

.edit-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.edit-section-head strong {
  color: #0f172a;
  font-size: 16px;
}

.dialog-actions {
  padding: 16px 24px;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  background: #f8fafc;
}

@media (max-width: 1180px) {
  .management-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .page-header,
  .pane-head,
  .standard-toolbar,
  .pagination-bar {
    align-items: stretch;
    flex-direction: column;
  }

  .form-grid,
  .standard-form-grid,
  .summary-grid {
    grid-template-columns: 1fr;
  }

  .checklist-pane-title { flex-basis: auto; }
  .checklist-pane-actions { width: 100%; }

  .field-row {
    grid-template-columns: 1fr;
  }

  .create-dialog {
    width: calc(100vw - 20px);
    height: calc(100dvh - 20px);
    margin: 10px;
  }

  .dialog-head,
  .dialog-body,
  .dialog-actions {
    padding-left: 16px;
    padding-right: 16px;
  }

  .standard-toolbar .standard-toolbar-controls,
  .standard-toolbar .standard-search {
    width: 100%;
  }

  .standard-dialog { --drawer-gutter: 8px; }
  .standard-dialog-head { padding-block: 12px; }
  .standard-dialog-toolbar { grid-template-columns: minmax(0, 1fr); gap: 8px; padding-block: 9px; }
  .standard-dialog-toolbar .standard-toolbar-controls { justify-content: space-between; }
  .standard-dialog-footer { flex-wrap: wrap; }
  .standard-dialog-footer nav { margin-inline-start: auto; }
}

@media (max-width: 520px) {
  .standard-dialog-toolbar .standard-toolbar-controls { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .standard-dialog-toolbar select { grid-column: 1 / -1; width: 100%; }
  .standard-dialog-toolbar .btn-sm { padding-inline: 6px; }
  .checklist-pane-actions { gap: 6px; }
  .btn.checklist-action { flex-direction: column; justify-content: flex-start; gap: 4px; padding: 7px 4px; font-size: 12px; }
  .checklist-action span { text-wrap: balance; }
}
</style>
