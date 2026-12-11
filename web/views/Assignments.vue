<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ArrowLeft, CheckCircle2, ChevronRight, CircleAlert, Download, FileText, Plus } from 'lucide-vue-next'
import { formatDeadline } from '../api/client'

const props = defineProps({
  request: { type: Function, required: true },
  token: { type: String, default: '' },
  teacher: { type: Boolean, required: true },
  exercises: { type: Array, required: true },
  selectedId: { type: Number, default: null },
})
const emit = defineEmits(['select', 'exercise', 'submission'])
const list = ref([])
const detail = ref(null)
const editor = ref(null)
const busy = ref(false)
const error = ref('')

const completed = computed(() => Object.values(detail.value?.progress || {}).filter(item => item.accepted).length)
const completionPct = computed(() => (
  detail.value?.problem_count ? Math.round((completed.value / detail.value.problem_count) * 100) : 0
))

async function perform(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
  } catch (problem) {
    error.value = problem.message
  } finally {
    busy.value = false
  }
}

async function open(id) {
  detail.value = await props.request('/assignments/' + id)
  emit('select', id)
}

async function loadList() {
  list.value = await props.request('/assignments')
}

function back() {
  detail.value = null
  editor.value = null
  error.value = ''
  emit('select', null)
  perform(loadList)
}

function editDeadline() {
  editor.value = { due: '' }
}

function compose() {
  editor.value = { title: '', instructions: '', due: '', exerciseIds: [] }
}

function save() {
  return perform(async () => {
    const due = new Date(editor.value.due)
    if (!Number.isFinite(due.getTime())) throw new Error('请选择有效的截止时间。')
    const body = { due_at: due.toISOString() }
    let item
    if (detail.value) {
      item = await props.request('/assignments/' + detail.value.id + '/deadline', 'PUT', body)
    } else {
      item = await props.request('/assignments', 'POST', {
        ...body,
        title: editor.value.title,
        instructions: editor.value.instructions,
        exercise_ids: editor.value.exerciseIds,
      })
    }
    editor.value = null
    await open(item.id)
  })
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function csvCell(val) {
  const s = String(val ?? '')
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

function exportCsv() {
  if (!detail.value) return
  return perform(async () => {
    const filename = `${detail.value.title || '课程作业'}-完成情况.csv`
    const response = await fetch(`/api/assignments/${detail.value.id}/export`, {
      headers: props.token ? { Authorization: 'Bearer ' + props.token } : {},
    })
    if (response.ok) {
      const blob = await response.blob()
      triggerDownload(blob, filename)
      return
    }
    if (response.status !== 404 && response.status !== 405) {
      throw new Error('导出成绩失败，请稍后重试。')
    }
    // Graceful client-side UTF-8 BOM CSV fallback while Backend Phase 2 is in progress.
    const rows = [
      ['学生姓名', '用户名', '已提交题数', '已通过题数', '题目总数', '通过率', '提交次数'],
      ...(detail.value.students || []).map(row => [
        row.name,
        row.username,
        row.attempted,
        row.accepted,
        detail.value.problem_count,
        `${detail.value.problem_count ? Math.round((row.accepted / detail.value.problem_count) * 100) : 0}%`,
        row.submissions,
      ]),
    ]
    const csv = '\uFEFF' + rows.map(line => line.map(csvCell).join(',')).join('\r\n')
    triggerDownload(new Blob([csv], { type: 'text/csv;charset=utf-8' }), filename)
  })
}

function problemStatus(problemId) {
  const record = detail.value.progress?.[problemId]
  if (record?.accepted) return { text: '已通过', tone: 'accepted' }
  return record ? { text: '已提交，待通过', tone: 'pending' } : { text: '未提交', tone: 'idle' }
}

watch(() => props.selectedId, next => {
  if (next && detail.value?.id !== next) perform(() => open(next))
})

onMounted(() => perform(async () => {
  if (props.selectedId) await open(props.selectedId)
  else await loadList()
}))
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>课程作业</h1>
        <p>{{ teacher ? '从题库选题发布限时作业（自动固化题目快照），跟踪进度并导出成绩表。' : '查看截止时间，进入作业提交代码并回看历史记录。' }}</p>
      </div>
      <button v-if="teacher && !detail && !editor" class="button primary" :disabled="busy" @click="compose">
        <Plus :size="16" /> 发布作业
      </button>
    </div>

    <div v-if="error" class="feedback error" role="alert"><CircleAlert :size="17" />{{ error }}</div>
    <p v-if="busy && !list.length && !detail && !editor" class="muted" role="status">正在加载作业…</p>

    <section v-if="editor" class="panel assignment-form">
      <div class="panel-head"><FileText :size="18" /><h2>{{ detail ? '延长截止时间' : '发布作业' }}</h2></div>
      <form class="panel-body teacher-form" @submit.prevent="save">
        <template v-if="!detail">
          <label>作业名称<input v-model.trim="editor.title" maxlength="100" required placeholder="例如：第 3 周循环与边界练习" /></label>
          <label>作业说明<textarea v-model.trim="editor.instructions" maxlength="2000" rows="3" placeholder="可选：说明本次作业重点考察的知识点与要求"></textarea></label>
          <fieldset class="assignment-options">
            <legend>从题库选择题目（已选 {{ editor.exerciseIds.length }} / 12 道）</legend>
            <label v-for="problem in exercises" :key="problem.id" class="option-row">
              <input
                v-model="editor.exerciseIds"
                :value="problem.id"
                type="checkbox"
                :disabled="editor.exerciseIds.length >= 12 && !editor.exerciseIds.includes(problem.id)"
              />
              <span>{{ problem.title }}</span>
              <small class="muted">{{ problem.topic }} · {{ problem.difficulty }}</small>
            </label>
          </fieldset>
        </template>
        <label>
          {{ detail ? '新截止时间（本地时间）' : '截止时间（本地时间）' }}
          <input v-model="editor.due" type="datetime-local" required />
        </label>
        <div class="assignment-actions">
          <button type="button" class="button secondary" :disabled="busy" @click="editor = null; error = ''">取消</button>
          <button class="button primary" :disabled="busy || (!detail && !editor.exerciseIds.length)">
            {{ detail ? '保存新截止时间' : '确认发布' }}
          </button>
        </div>
      </form>
    </section>

    <section v-else-if="detail" class="panel">
      <div class="panel-head">
        <FileText :size="18" />
        <h2>{{ detail.title }}</h2>
        <span class="pill" :class="{ 'active-pill': !detail.closed }">{{ detail.closed ? '已截止' : '进行中' }}</span>
      </div>
      <div class="panel-body assignment-meta">
        <button class="text-button" :disabled="busy" @click="back"><ArrowLeft :size="15" /> 返回作业列表</button>
        <div class="split wide">
          <p>截止时间：<strong>{{ formatDeadline(detail.due_at) }}</strong></p>
          <div v-if="teacher" class="assignment-actions">
            <button class="button secondary btn-sm" :disabled="busy" @click="exportCsv">
              <Download :size="15" /> 导出成绩 CSV
            </button>
            <button class="button secondary btn-sm" :disabled="busy" @click="editDeadline">延长截止时间</button>
          </div>
        </div>
        <p v-if="detail.instructions" class="preserve muted">{{ detail.instructions }}</p>
        <div v-if="!teacher" class="assign-progress-bar">
          <div class="split">
            <span>作业完成进度</span>
            <strong>已通过 {{ completed }} / {{ detail.problem_count }} 道题（{{ completionPct }}%）</strong>
          </div>
          <div class="bar-track"><div class="bar-fill" :style="{ width: completionPct + '%' }"></div></div>
        </div>
      </div>

      <div v-for="(problem, idx) in detail.problems" :key="problem.id" class="resource assignment-row">
        <div>
          <strong>{{ idx + 1 }}. {{ problem.title }}</strong>
          <small>{{ problem.topic }} · {{ problem.difficulty }}</small>
        </div>
        <template v-if="!teacher">
          <span class="pill" :class="{ 'active-pill': problemStatus(problem.id).tone === 'accepted' }">
            <CheckCircle2 v-if="problemStatus(problem.id).tone === 'accepted'" :size="13" />
            {{ problemStatus(problem.id).text }}
          </span>
          <button
            v-if="detail.progress?.[problem.id]"
            class="button secondary btn-sm"
            @click="emit('submission', { id: detail.progress[problem.id].last_submission_id, exercise_id: problem.id })"
          >
            查看上次提交
          </button>
          <button v-if="!detail.closed" class="button primary btn-sm" @click="emit('exercise', problem, detail)">
            进入作业题
          </button>
        </template>
      </div>

      <div v-if="teacher" class="panel-body">
        <h3>学生完成情况</h3>
        <div v-if="detail.students.length" class="assignment-table">
          <table>
            <thead>
              <tr>
                <th scope="col">学生</th>
                <th scope="col">已提交题目</th>
                <th scope="col">已通过题目</th>
                <th scope="col">通过率</th>
                <th scope="col">总提交次数</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in detail.students" :key="row.student_id">
                <td>{{ row.name }} <small class="muted">{{ row.username }}</small></td>
                <td>{{ row.attempted }} / {{ detail.problem_count }}</td>
                <td>{{ row.accepted }} / {{ detail.problem_count }}</td>
                <td>{{ detail.problem_count ? Math.round((row.accepted / detail.problem_count) * 100) : 0 }}%</td>
                <td>{{ row.submissions }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="muted">课程中暂无学生账号。</p>
      </div>
    </section>

    <section v-else-if="list.length" class="panel">
      <button
        v-for="item in list"
        :key="item.id"
        class="resource"
        :disabled="busy"
        @click="perform(() => open(item.id))"
      >
        <div>
          <strong>{{ item.title }}</strong>
          <small>{{ item.problem_count }} 道题 · 截止 {{ formatDeadline(item.due_at) }}</small>
        </div>
        <span class="pill" :class="{ 'active-pill': !item.closed }">{{ item.closed ? '已截止' : '进行中' }}</span>
        <ChevronRight :size="16" />
      </button>
    </section>
    <p v-else-if="!busy && !error" class="empty">暂无已发布的作业。</p>
  </div>
</template>

<style scoped>
.assignment-form { max-width: 48rem; }
.assignment-options { display: grid; gap: 9px; border: 1px solid var(--line); border-radius: 8px; padding: 12px; }
.option-row { display: flex; align-items: center; gap: 8px; }
.option-row input { width: auto; }
.option-row small { margin-left: auto; }
.assignment-actions, .assignment-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.assignment-actions { justify-content: flex-end; }
.assignment-row, .assignment-row:hover { background: #fff; }
.assignment-row > div { flex: 1; min-width: 140px; }
.assignment-meta { display: grid; gap: 10px; justify-items: stretch; }
.assign-progress-bar { display: grid; gap: 6px; padding: 12px 14px; border-radius: 9px; background: #f4f9f7; border: 1px solid #d5e8e1; font-size: 13px; }
.bar-track { height: 7px; border-radius: 999px; background: #dceae4; overflow: hidden; }
.bar-fill { height: 100%; background: var(--teal); border-radius: 999px; transition: width .3s ease; }
.assignment-table { overflow-x: auto; margin-top: 8px; }
.assignment-table table { border-collapse: collapse; width: 100%; text-align: left; }
.assignment-table th, .assignment-table td { padding: 10px 8px; border-bottom: 1px solid var(--line); white-space: nowrap; }
</style>
