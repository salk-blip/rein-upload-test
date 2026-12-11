<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  BookOpen, Braces, CheckCircle2, ChevronRight, CircleAlert, CodeXml,
  FileText, History, LayoutGrid, Lightbulb, LoaderCircle, LogOut,
  MessageCircle, Plus, Users, X,
} from 'lucide-vue-next'

import { createApiClient, HINT_LABELS, SOURCE_NAMES } from './api/client'
import CodeDiffModal from './components/CodeDiffModal.vue'
import ConfirmModal from './components/ConfirmModal.vue'
import LessonDrawer from './components/LessonDrawer.vue'
import LoginView from './views/LoginView.vue'
import StudentOverview from './views/StudentOverview.vue'
import PracticeView from './views/PracticeView.vue'
import WorkbenchView from './views/WorkbenchView.vue'
import AskView from './views/AskView.vue'
import HistoryView from './views/HistoryView.vue'
import TeacherDashboard from './views/TeacherDashboard.vue'
import UserManageView from './views/UserManageView.vue'
import Assignments from './views/Assignments.vue'

const token = ref(sessionStorage.getItem('course-token') || '')
const user = ref(null)
const config = ref({})
const loading = ref(true)
const busy = ref('')
const error = ref('')
const notice = ref('')

const exercises = ref([])
const lessons = ref([])
const assignments = ref([])
const records = ref([])
const solvedIds = ref([])
const analytics = ref(null)

const qaSessions = ref([])
const activeSessionId = ref(null)
const qaMessages = ref([])
const qaSessionsSupported = ref(true)

const page = ref('overview')
const active = ref(null)
const activeAssignment = ref(null)
const selectedAssignmentId = ref(null)
const code = ref('')
const submission = ref(null)
const hints = ref([])
const hintFeedback = ref({})

const drawerOpen = ref(false)
const drawerTopic = ref('')
const drawerLesson = ref(null)
const diffPair = ref(null)
const pendingConfirm = ref(null)
const form = ref(null)
const formType = ref('')
const recordDetail = ref(null)
const modal = ref(null)
let previousFocus = null

const studentNav = [
  { id: 'overview', text: '学习概览', icon: LayoutGrid },
  { id: 'practice', text: '编程练习', icon: CodeXml },
  { id: 'assignments', text: '课程作业', icon: FileText },
  { id: 'ask', text: '课程答疑', icon: MessageCircle },
  { id: 'history', text: '提交记录', icon: History },
]
const teacherNav = [
  { id: 'overview', text: '教学工作台', icon: LayoutGrid },
  { id: 'assignments', text: '课程作业', icon: FileText },
  { id: 'materials', text: '课件资料', icon: BookOpen },
  { id: 'history', text: '学生提交', icon: History },
  { id: 'users', text: '账号管理', icon: Users },
]

const teacher = computed(() => user.value?.role === 'teacher')
const nav = computed(() => (teacher.value ? teacherNav : studentNav))
const hasModal = computed(() => Boolean(recordDetail.value || form.value))
const relatedRecords = computed(() => {
  if (!active.value) return []
  return records.value.filter(row => {
    if (row.exercise_id !== active.value.id) return false
    if (activeAssignment.value) return row.assignment_id === activeAssignment.value.id
    return !row.assignment_id
  })
})

const api = createApiClient({
  getToken: () => token.value,
  onUnauthorized: () => resetSession(),
})

async function run(operation, callback) {
  if (busy.value) return
  busy.value = operation
  error.value = ''
  notice.value = ''
  try {
    await callback()
  } catch (err) {
    error.value = err.message || '操作失败，请重试。'
  } finally {
    busy.value = ''
  }
}

function resetSession() {
  token.value = ''
  sessionStorage.removeItem('course-token')
  user.value = null
  records.value = []
  solvedIds.value = []
  exercises.value = []
  lessons.value = []
  assignments.value = []
  analytics.value = null
  qaSessions.value = []
  activeSessionId.value = null
  qaMessages.value = []
  qaSessionsSupported.value = true
  hints.value = []
  hintFeedback.value = {}
  submission.value = null
  active.value = null
  activeAssignment.value = null
  selectedAssignmentId.value = null
  drawerOpen.value = false
  drawerLesson.value = null
  diffPair.value = null
  pendingConfirm.value = null
  recordDetail.value = null
  form.value = null
}

async function loadQaSessions() {
  try {
    qaSessions.value = await api('/qa/sessions')
    qaSessionsSupported.value = true
  } catch (err) {
    if (err.status === 404 || err.status === 405) {
      qaSessionsSupported.value = false
      qaSessions.value = []
    }
  }
}

async function loadAnalytics() {
  if (!teacher.value) {
    analytics.value = null
    return
  }
  try {
    analytics.value = await api('/teacher/analytics')
  } catch (err) {
    if (err.status === 404 || err.status === 405) {
      analytics.value = null
    }
  }
}

async function fetchData() {
  const [problems, resources, history, assignmentList, completed] = await Promise.all([
    api('/exercises'),
    api('/lessons'),
    api(teacher.value ? '/teacher/submissions' : '/submissions'),
    api('/assignments').catch(() => []),
    teacher.value ? null : api('/progress'),
  ])
  exercises.value = problems
  lessons.value = resources
  records.value = history
  assignments.value = assignmentList || []
  solvedIds.value = completed?.solved || []
  await Promise.all([loadAnalytics(), teacher.value ? null : loadQaSessions()])
}

function signIn(credentials) {
  return run('login', async () => {
    const data = await api('/login', 'POST', credentials)
    token.value = data.token
    sessionStorage.setItem('course-token', data.token)
    user.value = data.user
    navigate('overview')
    await fetchData()
  })
}

function signOut() {
  return run('logout', async () => {
    await api('/logout', 'POST')
    resetSession()
  })
}

function navigate(target) {
  page.value = target
  error.value = ''
  notice.value = ''
  form.value = null
  recordDetail.value = null
  window.scrollTo(0, 0)
}

function openAssignmentFromOverview(id) {
  selectedAssignmentId.value = id
  navigate('assignments')
}

function start(item, assignment = null) {
  if (!item) return
  active.value = item
  activeAssignment.value = assignment
  if (assignment) selectedAssignmentId.value = assignment.id
  code.value = item.starter || ''
  submission.value = null
  hints.value = []
  hintFeedback.value = {}
  navigate('editor')
}

function submit() {
  return run('submit', async () => {
    const body = { exercise_id: active.value.id, code: code.value }
    if (activeAssignment.value) body.assignment_id = activeAssignment.value.id
    submission.value = await api('/submissions', 'POST', body)
    hints.value = []
    hintFeedback.value = {}
    if (submission.value.result.status === 'accepted') {
      solvedIds.value = [...new Set([...solvedIds.value, active.value.id])]
    }
    records.value = await api('/submissions')
  })
}

function revealHint() {
  return run('hint', async () => {
    const level = hints.value.length + 1
    const hint = await api(`/submissions/${submission.value.id}/hints/${level}`, 'POST')
    hints.value = [...hints.value, hint]
  })
}

async function handleHintFeedback({ level, helpful }) {
  hintFeedback.value = { ...hintFeedback.value, [level]: helpful }
  if (!submission.value?.id) return
  try {
    await api(`/submissions/${submission.value.id}/hints/${level}/feedback`, 'POST', { helpful })
  } catch (err) {
    if (err.status !== 404 && err.status !== 405) {
      error.value = err.message
    }
  }
}

function startNewQaSession() {
  activeSessionId.value = null
  qaMessages.value = []
}

function selectQaSession(id) {
  return run('qa-load', async () => {
    const detail = await api(`/qa/sessions/${id}`)
    activeSessionId.value = detail.id
    qaMessages.value = detail.messages || []
  })
}

function askQuestion(text) {
  return run('ask', async () => {
    const payload = { question: text }
    if (activeSessionId.value) payload.session_id = activeSessionId.value
    const userMsg = { role: 'user', content: text, created: Date.now() / 1000 }
    qaMessages.value = [...qaMessages.value, userMsg]
    try {
      const answer = await api('/ask', 'POST', payload)
      if (answer.session_id) activeSessionId.value = answer.session_id
      qaMessages.value = [
        ...qaMessages.value,
        {
          id: answer.message_id,
          role: 'assistant',
          content: answer.text,
          source: answer.source,
          citations: answer.citations || [],
          created: Date.now() / 1000,
        },
      ]
      if (qaSessionsSupported.value) await loadQaSessions()
    } catch (err) {
      qaMessages.value = qaMessages.value.slice(0, -1)
      throw err
    }
  })
}

function requestDeleteQaSession(item) {
  pendingConfirm.value = {
    title: '删除答疑会话',
    message: `确定要删除对话「${item.title}」吗？删除后该会话的历史记录将无法恢复。`,
    confirmText: '确认删除',
    action: async () => {
      await api(`/qa/sessions/${item.id}`, 'DELETE')
      if (activeSessionId.value === item.id) startNewQaSession()
      await loadQaSessions()
      notice.value = '已删除历史会话。'
    },
  }
}

function requestDeleteTeacherItem({ kind, item }) {
  const isLesson = kind === 'lessons'
  pendingConfirm.value = {
    title: isLesson ? '删除课程讲义' : '删除编程题目',
    message: isLesson
      ? `确定要删除讲义「${item.section}」吗？删除后答疑检索将不再引用该片段。`
      : `确定要从题库中删除「${item.title}」吗？已发布课程作业中的题目快照会保持不变。`,
    confirmText: '确认删除',
    action: async () => {
      try {
        await api(`/teacher/${kind}/${item.id}`, 'DELETE')
      } catch (err) {
        if (err.status === 404 || err.status === 405) {
          throw new Error('后端删除接口尚未部署（待阶段 2 同步后即可使用）。')
        }
        throw err
      }
      await fetchData()
      notice.value = isLesson ? '已删除讲义。' : '已删除题目。'
    },
  }
}

function executeConfirm() {
  const current = pendingConfirm.value
  if (!current) return
  return run('confirm', async () => {
    try {
      await current.action()
    } finally {
      pendingConfirm.value = null
    }
  })
}

function openSubmission(row) {
  return run('open', async () => {
    if (teacher.value) {
      recordDetail.value = row
      return
    }
    const data = await api('/submissions/' + row.id)
    const assignment = data.assignment_id ? await api('/assignments/' + data.assignment_id) : null
    const problem = (assignment?.problems || exercises.value).find(item => item.id === row.exercise_id)
    if (!problem) throw new Error('题目已无法打开。')
    start(problem, assignment)
    code.value = data.code
    submission.value = data
    hints.value = data.hints || []
    const fb = {}
    for (const h of hints.value) {
      if (typeof h.helpful === 'boolean') fb[h.level] = h.helpful
    }
    hintFeedback.value = fb
  })
}

async function resolveSubmission(item) {
  if (item.code !== undefined) return item
  return api('/submissions/' + item.id)
}

function compareVersions(payload) {
  return run('compare', async () => {
    let before = payload.before
    if (!before && payload.beforeId) {
      before = await api('/submissions/' + payload.beforeId)
    } else if (before) {
      before = await resolveSubmission(before)
    }
    const after = await resolveSubmission(payload.after)
    diffPair.value = { before, after }
  })
}

function openLessonDrawer(topicOrLesson) {
  if (topicOrLesson && typeof topicOrLesson === 'object') {
    drawerLesson.value = topicOrLesson
    drawerTopic.value = topicOrLesson.topic || ''
  } else {
    drawerLesson.value = null
    drawerTopic.value = typeof topicOrLesson === 'string' ? topicOrLesson : ''
  }
  drawerOpen.value = true
}

function editForm(kind, item) {
  formType.value = kind
  if (item) {
    form.value = JSON.parse(JSON.stringify(item))
    return
  }
  form.value = kind === 'lessons'
    ? { title: '', section: '', topic: '', content: '' }
    : {
        title: '',
        topic: '',
        difficulty: '入门',
        statement: '',
        input_spec: '',
        output_spec: '',
        starter: '',
        cases: [
          { input: '', expected: '', public: true },
          { input: '', expected: '', public: false },
        ],
        hints: ['', '', ''],
      }
}

function saveForm() {
  return run('save', async () => {
    const item = form.value
    await api('/teacher/' + formType.value + (item.id ? '/' + item.id : ''), item.id ? 'PUT' : 'POST', item)
    form.value = null
    await fetchData()
    notice.value = '已保存。'
  })
}

function closeModal() {
  recordDetail.value = null
  form.value = null
}

function keepModalFocus(event) {
  const controls = Array.from(
    modal.value.querySelectorAll('button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled])'),
  )
  if (event.shiftKey && document.activeElement === controls[0]) {
    event.preventDefault()
    controls.at(-1)?.focus()
  } else if (!event.shiftKey && document.activeElement === controls.at(-1)) {
    event.preventDefault()
    controls[0]?.focus()
  }
}

watch(hasModal, async visible => {
  if (visible) {
    previousFocus = document.activeElement
    await nextTick()
    modal.value?.querySelector('button')?.focus()
  } else if (previousFocus?.isConnected) {
    previousFocus.focus()
  }
})

onMounted(async () => {
  try {
    config.value = await api('/status')
    if (token.value) {
      user.value = await api('/me')
      await fetchData()
    }
  } catch (err) {
    if (err.message !== '登录已失效，请重新登录。') error.value = err.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading" class="center-screen">
    <LoaderCircle class="spin" :size="25" />
    <span>正在加载课程平台</span>
  </div>

  <LoginView
    v-else-if="!user"
    :busy="busy"
    :error="error"
    :demo-enabled="Boolean(config.demo_accounts)"
    @login="signIn"
  />

  <div v-else class="shell">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand-icon"><Braces :size="21" /></span>
        <div>
          <strong>程答</strong>
          <small>编程课程辅导平台</small>
        </div>
      </div>
      <div class="nav-caption">{{ teacher ? '教学管理' : '学习空间' }}</div>
      <nav aria-label="主导航">
        <button
          v-for="item in nav"
          :key="item.id"
          :aria-label="item.text"
          :title="item.text"
          :class="{ selected: page === item.id || (page === 'editor' && item.id === (activeAssignment ? 'assignments' : 'practice')) }"
          @click="navigate(item.id)"
        >
          <component :is="item.icon" :size="18" />
          <span>{{ item.text }}</span>
        </button>
      </nav>
      <div class="side-bottom">
        <div class="profile">
          <span class="avatar">{{ user.name.slice(-1) }}</span>
          <span>
            <strong>{{ user.name }}</strong>
            <small>{{ teacher ? '教师账号' : '学生账号' }}</small>
          </span>
        </div>
        <button class="icon-button" :disabled="!!busy" aria-label="退出登录" title="退出登录" @click="signOut">
          <LogOut :size="18" />
        </button>
      </div>
    </aside>

    <main class="workspace">
      <header class="topbar">
        <div class="breadcrumb">
          <span>Python 程序设计基础</span>
          <ChevronRight :size="14" />
          <strong>{{ page === 'editor' ? (active?.title || '题目详情') : nav.find(item => item.id === page)?.text }}</strong>
        </div>
        <div class="topbar-status">
          <span class="status-badge">
            <i class="dot" :class="{ live: config.model_enabled }"></i>
            {{ config.model_enabled ? '大模型已接入' : '离线回退模式' }}
          </span>
          <span class="status-badge subtle">
            {{ config.judge === 'judge0' ? 'Judge0 评测' : 'AST 本地评测' }}
          </span>
        </div>
      </header>

      <div class="content">
        <div v-if="error" class="feedback error" role="alert"><CircleAlert :size="17" />{{ error }}</div>
        <div v-if="notice" class="feedback success" role="status"><CheckCircle2 :size="17" />{{ notice }}</div>

        <StudentOverview
          v-if="page === 'overview' && !teacher"
          :exercises="exercises"
          :solved-ids="solvedIds"
          :assignments="assignments"
          :records="records"
          @start="start"
          @navigate="navigate"
          @open-assignment="openAssignmentFromOverview"
          @open-submission="openSubmission"
        />

        <PracticeView
          v-else-if="page === 'practice'"
          :exercises="exercises"
          :solved-ids="solvedIds"
          @start="start"
        />

        <Assignments
          v-else-if="page === 'assignments'"
          :request="api"
          :token="token"
          :teacher="teacher"
          :exercises="exercises"
          :selected-id="selectedAssignmentId"
          @select="selectedAssignmentId = $event"
          @exercise="start"
          @submission="openSubmission"
        />

        <WorkbenchView
          v-else-if="page === 'editor' && active"
          :exercise="active"
          :assignment="activeAssignment"
          :code="code"
          :submission="submission"
          :hints="hints"
          :feedback-map="hintFeedback"
          :related-records="relatedRecords"
          :judge-mode="config.judge || 'offline'"
          :busy="busy"
          @update:code="code = $event"
          @back="navigate(activeAssignment ? 'assignments' : 'practice')"
          @submit="submit"
          @reveal-hint="revealHint"
          @hint-feedback="handleHintFeedback"
          @open-lessons="openLessonDrawer"
          @open-submission="openSubmission"
          @compare-previous="compareVersions"
        />

        <AskView
          v-else-if="page === 'ask'"
          :lessons="lessons"
          :sessions="qaSessions"
          :active-session-id="activeSessionId"
          :messages="qaMessages"
          :sessions-supported="qaSessionsSupported"
          :busy="busy"
          @ask="askQuestion"
          @open-lesson="openLessonDrawer"
          @new-session="startNewQaSession"
          @select-session="selectQaSession"
          @delete-session="requestDeleteQaSession"
        />

        <TeacherDashboard
          v-else-if="teacher && (page === 'overview' || page === 'materials')"
          :mode="page"
          :exercises="exercises"
          :lessons="lessons"
          :records="records"
          :assignments="assignments"
          :analytics="analytics"
          :busy="busy"
          @edit="editForm"
          @delete="requestDeleteTeacherItem"
        />

        <UserManageView
          v-else-if="teacher && page === 'users'"
          :request="api"
        />

        <HistoryView
          v-else-if="page === 'history'"
          :records="records"
          :exercises="exercises"
          :teacher="teacher"
          :busy="busy"
          @open="openSubmission"
          @navigate="navigate"
          @compare="compareVersions"
        />
      </div>
    </main>
  </div>

  <LessonDrawer
    v-if="drawerOpen"
    :lessons="lessons"
    :initial-topic="drawerTopic"
    :initial-lesson="drawerLesson"
    @close="drawerOpen = false"
  />

  <CodeDiffModal
    v-if="diffPair"
    :before="diffPair.before"
    :after="diffPair.after"
    @close="diffPair = null"
  />

  <ConfirmModal
    v-if="pendingConfirm"
    :title="pendingConfirm.title"
    :message="pendingConfirm.message"
    :confirm-text="pendingConfirm.confirmText"
    :busy="busy === 'confirm'"
    @confirm="executeConfirm"
    @cancel="pendingConfirm = null"
  />

  <div v-if="hasModal" class="overlay" @click.self="closeModal" @keydown.esc="closeModal" @keydown.tab="keepModalFocus">
    <section ref="modal" class="dialog" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <div class="panel-head">
        <h2 id="dialog-title">
          {{ recordDetail?.title || (form?.id ? '编辑' : '添加') + (formType === 'lessons' ? '讲义' : '题目') }}
        </h2>
        <button class="icon-button" aria-label="关闭" @click="closeModal"><X :size="21" /></button>
      </div>

      <div v-if="recordDetail" class="panel-body">
        <div class="split">
          <p><strong>{{ recordDetail.student }}</strong> · {{ recordDetail.result.passed }} / {{ recordDetail.result.total }} 用例通过</p>
          <span class="result-tag" :class="{ accepted: recordDetail.result.status === 'accepted' }">{{ recordDetail.result.label }}</span>
        </div>
        <pre class="teacher-code">{{ recordDetail.code }}</pre>
        <div v-if="recordDetail.hints?.length" class="teacher-hints">
          <h3><Lightbulb :size="15" /> 该次提交已查看的调试提示</h3>
          <div v-for="h in recordDetail.hints" :key="h.level" class="hint-card" :class="'level-' + h.level">
            <div class="split">
              <strong>第 {{ h.level }} 级 · {{ HINT_LABELS[h.level - 1] }}</strong>
              <span class="source-pill" :class="h.source">{{ SOURCE_NAMES[h.source] || h.source }}</span>
            </div>
            <p class="preserve hint-text">{{ h.text }}</p>
          </div>
        </div>
      </div>

      <form v-else-if="form" class="panel-body teacher-form" @submit.prevent="saveForm">
        <div v-if="error" class="feedback error" role="alert"><CircleAlert :size="17" />{{ error }}</div>
        <div class="field-grid">
          <label>{{ formType === 'lessons' ? '资料名称' : '题目标题' }}<input v-model.trim="form.title" maxlength="100" required /></label>
          <label>知识点<input v-model.trim="form.topic" maxlength="24" required /></label>
        </div>
        <template v-if="formType === 'lessons'">
          <label>章节或小节<input v-model.trim="form.section" maxlength="100" required /></label>
          <label>讲义正文<textarea v-model.trim="form.content" minlength="10" maxlength="6000" rows="7" required></textarea></label>
        </template>
        <template v-else>
          <label>难度<select v-model="form.difficulty"><option>入门</option><option>基础</option><option>进阶</option></select></label>
          <label>题目说明<textarea v-model.trim="form.statement" maxlength="2000" rows="3" required></textarea></label>
          <div class="field-grid">
            <label>输入说明<textarea v-model.trim="form.input_spec" maxlength="500" rows="2" required></textarea></label>
            <label>输出说明<textarea v-model.trim="form.output_spec" maxlength="500" rows="2" required></textarea></label>
          </div>
          <label>初始代码<textarea v-model="form.starter" maxlength="8000" rows="4" class="mono"></textarea></label>
          <div class="split">
            <h3>测试用例</h3>
            <button type="button" class="text-button" :disabled="form.cases.length >= 8" @click="form.cases.push({ input: '', expected: '', public: false })">
              <Plus :size="16" /> 添加用例
            </button>
          </div>
          <div v-for="(test, index) in form.cases" :key="index" class="case-fields">
            <div class="field-grid">
              <label>输入 {{ index + 1 }}<textarea v-model="test.input" maxlength="500" rows="2"></textarea></label>
              <label>预期输出 {{ index + 1 }}<textarea v-model="test.expected" maxlength="500" rows="2"></textarea></label>
            </div>
            <div class="split">
              <label class="inline"><input v-model="test.public" type="checkbox" /> 公开样例</label>
              <button type="button" class="text-button" :disabled="form.cases.length <= 2" @click="form.cases.splice(index, 1)">移除</button>
            </div>
          </div>
          <label v-for="(name, index) in HINT_LABELS" :key="name">
            离线提示 · 第 {{ index + 1 }} 级（{{ name }}）
            <input v-model.trim="form.hints[index]" maxlength="500" required />
          </label>
        </template>
        <button class="button primary" :disabled="!!busy">保存</button>
      </form>
    </section>
  </div>
</template>
