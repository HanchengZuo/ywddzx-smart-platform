<template>
  <button class="staff-head-button" type="button" aria-haspopup="dialog" :disabled="loading" @click="open">
    督导组组员带队配置
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="leader-dialog" aria-labelledby="student-field-leaders-title" @cancel="blockClose">
      <header class="leader-head">
        <div>
          <span class="eyebrow">人员档期 / 带队资格</span>
          <h2 id="student-field-leaders-title">督导组组员带队配置</h2>
        </div>
        <button type="button" class="dismiss" :disabled="!!saving" aria-label="关闭" @click="dialog.close()">×</button>
      </header>
      <div class="leader-content" :aria-busy="loading || !!saving">
        <p class="intro">启用后可在「一键安排巡检」中选择该人员现场带队。资格持续有效，直到手动取消；取消不会改变已经保存的分组或派工。</p>
        <p v-if="error" class="leader-error" role="alert">{{ error }}</p>
        <p v-if="loading" role="status">正在读取人员名单…</p>
        <button v-else-if="error && !students.length" class="close-button" type="button" @click="load">重新读取</button>
        <template v-else>
          <div class="list-heading"><strong>督导组组员名单</strong><span>{{ enabledCount }} 人已启用</span></div>
          <ul class="leader-list">
            <li v-for="person in students" :key="person.display_name">
              <div class="person">
                <strong>{{ person.display_name }}</strong>
                <small v-if="!person.id">{{ person.binding === 'ambiguous' ? '匹配到多个启用账号' : '未匹配到启用账号' }}</small>
                <small v-else>{{ person.has_driving_permit ? '持有准驾证' : '未配置准驾证' }}</small>
              </div>
              <span v-if="person.id" class="qualification" :class="{ enabled: person.staff_student_leader }">
                {{ person.staff_student_leader ? '可带队' : '未启用' }}
              </span>
              <button v-if="person.id" class="leader-toggle" :class="{ revoke: person.staff_student_leader }" type="button"
                :aria-label="person.display_name + (person.staff_student_leader ? '取消带队' : '启用带队')"
                :disabled="!!saving" @click="toggle(person)">
                {{ saving === person.id ? '保存中…' : person.staff_student_leader ? '取消带队' : '启用带队' }}
              </button>
            </li>
          </ul>
          <p v-if="!students.length">暂无可配置人员。</p>
        </template>
      </div>
      <footer class="leader-footer">
        <span role="status">{{ notice || '每个外勤组仍须至少一人持准驾证。' }}</span>
        <button class="close-button" type="button" :disabled="!!saving" @click="dialog.close()">完成</button>
      </footer>
    </dialog>
  </Teleport>
</template>

<script setup>
import axios from 'axios'
import { computed, ref } from 'vue'

const url = '/api/staff-availability/student-leaders'
const dialog = ref(null), students = ref([]), loading = ref(false), saving = ref(null)
const notice = ref(''), error = ref('')
const enabledCount = computed(() => students.value.filter(person => person.staff_student_leader).length)

function blockClose(event) {
  if (saving.value) event.preventDefault()
}
async function open() {
  students.value = []
  notice.value = ''
  dialog.value.showModal()
  await load()
}
async function load() {
  error.value = ''
  loading.value = true
  try {
    const { data } = await axios.get(url)
    students.value = data.students
  } catch (err) {
    error.value = err.response?.data?.error || '读取名单失败，请重试。'
  } finally {
    loading.value = false
  }
}
async function toggle(person) {
  if (saving.value) return
  saving.value = person.id
  error.value = notice.value = ''
  const enabled = !person.staff_student_leader
  try {
    const { data } = await axios.put(url, { id: person.id, enabled })
    students.value = data.students
    notice.value = `${person.display_name}的带队资格已${enabled ? '启用' : '取消'}。`
  } catch (err) {
    error.value = err.response?.data?.error || '保存失败，请重试。'
  } finally {
    saving.value = null
  }
}
</script>

<style scoped>
.close-button,.leader-toggle,.dismiss {
  border: 1px solid #bad2da; border-radius: 9px; background: #f6fafb; color: #23546a;
  font: inherit; font-weight: 650; cursor: pointer; padding: 8px 12px;
}
.leader-toggle:hover,.close-button:hover,.dismiss:hover { background: #e4f2f4; }
.leader-dialog button:disabled { cursor: wait; opacity: .6; }
.leader-dialog {
  margin: auto; padding: 0; width: min(580px, calc(100% - 24px)); max-height: min(720px, 90dvh);
  border: 1px solid #b7cdd9; border-radius: 18px; background: #f4f8fa; color: #17384d;
  box-shadow: 0 24px 72px #122f4660;
}
.leader-dialog[open] { display: flex; flex-direction: column; }
.leader-dialog::backdrop { background: #122c4266; }
.leader-head,.leader-footer { padding: 16px 20px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.leader-head { background: #163d50; color: white; }
.eyebrow { color: #b5dfe3; font-size: .82rem; }
h2 { margin: 3px 0 0; font-size: 1.3rem; }
.dismiss { padding: 2px 10px; font-size: 1.25rem; }
.leader-content { padding: 16px 20px; overflow: auto; }
.intro { margin: 0 0 16px; line-height: 1.6; }
.list-heading { display: flex; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.list-heading span,.person small,.leader-footer span { color: #4a6779; }
.leader-list { list-style: none; padding: 0; margin: 0; border: 1px solid #d6e3ea; border-radius: 12px; overflow: hidden; }
.leader-list li { display: flex; align-items: center; gap: 8px; background: white; padding: 10px; }
.leader-list li + li { border-top: 1px solid #e1eaf0; }
.person { flex: 1; min-width: 0; }
.person small { display: block; margin-top: 2px; }
.qualification { white-space: nowrap; padding: 3px 7px; border-radius: 99px; color: #435b6b; background: #edf2f5; font-size: .82rem; }
.qualification.enabled { color: #145e48; background: #dbf1e7; }
.leader-toggle { white-space: nowrap; }
.leader-toggle.revoke { background: white; }
.leader-toggle.revoke:hover { background: #edf3f6; }
.leader-footer { border-top: 1px solid #d6e3ea; background: white; }
.close-button { flex: none; }
.leader-error { color: #9c2d2d; }
@media (max-width: 480px) {
  .leader-head,.leader-footer,.leader-content { padding: 12px; }
  .leader-toggle { padding: 7px; }
}
</style>
