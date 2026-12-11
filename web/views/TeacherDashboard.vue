<script setup>
import { computed, ref } from 'vue'
import {
  BookOpen, CheckCircle2, ChevronRight, CodeXml, FileText, History,
  Plus, Search, Trash2, Users,
} from 'lucide-vue-next'
import AnalyticsCharts from '../components/AnalyticsCharts.vue'

const props = defineProps({
  mode: { type: String, required: true }, // 'overview' | 'materials'
  exercises: { type: Array, default: () => [] },
  lessons: { type: Array, default: () => [] },
  records: { type: Array, default: () => [] },
  assignments: { type: Array, default: () => [] },
  analytics: { type: Object, default: null },
  busy: { type: String, default: '' },
})

const emit = defineEmits(['edit', 'delete'])
const keyword = ref('')
const overviewTab = ref('analytics') // 'analytics' | 'bank'

const fallbackAnalytics = computed(() => {
  const statusMap = new Map()
  const exMap = new Map()
  const dayMap = new Map()
  const studentNames = new Set()
  let acceptedTotal = 0

  for (const ex of props.exercises) {
    exMap.set(ex.id, {
      id: ex.id,
      title: ex.title,
      topic: ex.topic,
      submissions: 0,
      accepted_count: 0,
    })
  }

  for (const row of props.records) {
    if (row.student) studentNames.add(row.student)
    const status = row.result?.status || 'wrong_answer'
    const label = row.result?.label || status
    if (status === 'accepted') acceptedTotal++
    const prev = statusMap.get(status) || { status, label, count: 0 }
    prev.count++
    statusMap.set(status, prev)

    const ex = exMap.get(row.exercise_id)
    if (ex) {
      ex.submissions++
      if (status === 'accepted') ex.accepted_count++
    }

    if (row.created) {
      const d = new Date(row.created * 1000)
      const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
      const day = dayMap.get(key) || { date: key, total: 0, accepted: 0 }
      day.total++
      if (status === 'accepted') day.accepted++
      dayMap.set(key, day)
    }
  }

  const hintCounts = new Map()
  for (const row of props.records) {
    for (const h of row.hints || []) {
      hintCounts.set(h.level, (hintCounts.get(h.level) || 0) + 1)
    }
  }
  const hintLevels = hintCounts.size
    ? [1, 2, 3].map(level => ({ level, count: hintCounts.get(level) || 0 }))
    : []

  return {
    summary: {
      students: studentNames.size,
      exercises: props.exercises.length,
      lessons: props.lessons.length,
      assignments: props.assignments.length,
      submissions: props.records.length,
      accept_rate: props.records.length ? acceptedTotal / props.records.length : 0,
    },
    status_breakdown: Array.from(statusMap.values()),
    exercise_stats: Array.from(exMap.values()).map(ex => ({
      ...ex,
      pass_rate: ex.submissions ? ex.accepted_count / ex.submissions : 0,
    })),
    hint_levels: hintLevels,
    daily_submissions: Array.from(dayMap.values()).sort((a, b) => a.date.localeCompare(b.date)).slice(-7),
  }
})

const chartData = computed(() => props.analytics || fallbackAnalytics.value)
const summary = computed(() => chartData.value.summary || fallbackAnalytics.value.summary)

const filteredExercises = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return props.exercises
  return props.exercises.filter(item => [item.title, item.topic, item.difficulty].some(v => (v || '').toLowerCase().includes(q)))
})

const filteredLessons = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  if (!q) return props.lessons
  return props.lessons.filter(item => [item.title, item.section, item.topic, item.content].some(v => (v || '').toLowerCase().includes(q)))
})
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>{{ mode === 'materials' ? '课件资料' : '教学工作台' }}</h1>
        <p>{{ mode === 'materials' ? '维护课程答疑检索使用的讲义段落与知识点，支持新增、修改与删除。' : '查看班级学情分析看板，并维护编程题库、公开与隐藏测试用例。' }}</p>
      </div>
      <div v-if="mode === 'overview'" class="segmented" role="tablist" aria-label="工作台视图切换">
        <button type="button" role="tab" :aria-selected="overviewTab === 'analytics'" :class="{ active: overviewTab === 'analytics' }" @click="overviewTab = 'analytics'">学情看板</button>
        <button type="button" role="tab" :aria-selected="overviewTab === 'bank'" :class="{ active: overviewTab === 'bank' }" @click="overviewTab = 'bank'">题库管理（{{ exercises.length }}）</button>
      </div>
    </div>

    <template v-if="mode === 'overview'">
      <div class="teacher-stats teacher-stats-6">
        <div class="panel stat"><Users :size="20" /><div><strong>{{ summary.students }}</strong><span>活跃学生</span></div></div>
        <div class="panel stat"><CodeXml :size="20" /><div><strong>{{ summary.exercises }}</strong><span>编程题目</span></div></div>
        <div class="panel stat"><BookOpen :size="20" /><div><strong>{{ summary.lessons }}</strong><span>讲义段落</span></div></div>
        <div class="panel stat"><FileText :size="20" /><div><strong>{{ summary.assignments }}</strong><span>课程作业</span></div></div>
        <div class="panel stat"><History :size="20" /><div><strong>{{ summary.submissions }}</strong><span>累计提交</span></div></div>
        <div class="panel stat"><CheckCircle2 :size="20" /><div><strong>{{ Math.round((summary.accept_rate || 0) * 100) }}%</strong><span>整体通过率</span></div></div>
      </div>

      <AnalyticsCharts v-if="overviewTab === 'analytics'" :data="chartData" :live="Boolean(analytics)" />

      <section v-else class="panel teacher-list">
        <div class="panel-head">
          <CodeXml :size="18" />
          <h2>题库管理</h2>
          <button class="button primary btn-sm" @click="emit('edit', 'exercises', null)">
            <Plus :size="16" /> 添加题目
          </button>
        </div>
        <div class="sidebar-search-wrap">
          <label class="search compact-search">
            <Search :size="15" />
            <input v-model="keyword" placeholder="搜索题目标题、知识点或难度" aria-label="搜索题目" />
          </label>
        </div>
        <div v-for="item in filteredExercises" :key="item.id" class="resource record-wrap">
          <button class="record-main" @click="emit('edit', 'exercises', item)">
            <div>
              <strong>{{ item.title }}</strong>
              <small>{{ item.topic }} · {{ item.difficulty }} · {{ item.cases.length }} 个测试用例</small>
            </div>
            <ChevronRight :size="16" class="muted" />
          </button>
          <button
            type="button"
            class="icon-action danger-hover"
            :disabled="!!busy"
            title="删除题目"
            :aria-label="'删除题目 ' + item.title"
            @click="emit('delete', { kind: 'exercises', item })"
          >
            <Trash2 :size="15" />
          </button>
        </div>
        <p v-if="!filteredExercises.length" class="empty">没有匹配的题目。</p>
      </section>
    </template>

    <section v-else class="panel teacher-list">
      <div class="panel-head">
        <BookOpen :size="18" />
        <h2>讲义列表</h2>
        <button class="button primary btn-sm" @click="emit('edit', 'lessons', null)">
          <Plus :size="16" /> 添加讲义
        </button>
      </div>
      <div class="sidebar-search-wrap">
        <label class="search compact-search">
          <Search :size="15" />
          <input v-model="keyword" placeholder="搜索章节、资料名或知识点" aria-label="搜索讲义" />
        </label>
      </div>
      <div v-for="item in filteredLessons" :key="item.id" class="resource record-wrap">
        <button class="record-main" @click="emit('edit', 'lessons', item)">
          <div>
            <strong>{{ item.section }}</strong>
            <small>{{ item.title }} · {{ item.topic }}</small>
          </div>
          <ChevronRight :size="16" class="muted" />
        </button>
        <button
          type="button"
          class="icon-action danger-hover"
          :disabled="!!busy"
          title="删除讲义"
          :aria-label="'删除讲义 ' + item.section"
          @click="emit('delete', { kind: 'lessons', item })"
        >
          <Trash2 :size="15" />
        </button>
      </div>
      <p v-if="!filteredLessons.length" class="empty">没有匹配的讲义。</p>
    </section>
  </div>
</template>
