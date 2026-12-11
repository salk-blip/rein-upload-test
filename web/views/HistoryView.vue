<script setup>
import { computed, ref } from 'vue'
import { ArrowRight, ChevronRight, Clock3, GitCompareArrows, History } from 'lucide-vue-next'
import { formatTime } from '../api/client'

const props = defineProps({
  records: { type: Array, default: () => [] },
  exercises: { type: Array, default: () => [] },
  teacher: { type: Boolean, default: false },
  busy: { type: String, default: '' },
})

const emit = defineEmits(['open', 'navigate', 'compare'])

const scopeFilter = ref('all')
const statusFilter = ref('all')
const exerciseFilter = ref('all')
const compareFirst = ref(null)

const filtered = computed(() => props.records.filter(row => {
  if (scopeFilter.value === 'assignment' && !row.assignment_id) return false
  if (scopeFilter.value === 'practice' && row.assignment_id) return false
  if (statusFilter.value === 'accepted' && row.result.status !== 'accepted') return false
  if (statusFilter.value === 'failed' && row.result.status === 'accepted') return false
  if (exerciseFilter.value !== 'all' && String(row.exercise_id) !== String(exerciseFilter.value)) return false
  return true
}))

function pickCompare(row, event) {
  event.stopPropagation()
  if (!compareFirst.value) {
    compareFirst.value = row
    return
  }
  if (compareFirst.value.id === row.id) {
    compareFirst.value = null
    return
  }
  const older = compareFirst.value.id < row.id ? compareFirst.value : row
  const newer = compareFirst.value.id < row.id ? row : compareFirst.value
  compareFirst.value = null
  emit('compare', { before: older, after: newer })
}
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>{{ teacher ? '学生提交' : '提交记录' }}</h1>
        <p>{{ teacher ? '按题目、来源与评测状态筛选学生提交，查看代码与已解锁的调试提示。' : '回看历史代码版本、对应评测结果与已获取提示，支持同题版本对比。' }}</p>
      </div>
      <span class="pill">共 {{ filtered.length }} 条</span>
    </div>

    <div class="filter-bar history-filters">
      <div class="segmented" role="group" aria-label="按来源筛选">
        <button type="button" :class="{ active: scopeFilter === 'all' }" @click="scopeFilter = 'all'">全部来源</button>
        <button type="button" :class="{ active: scopeFilter === 'assignment' }" @click="scopeFilter = 'assignment'">课程作业</button>
        <button type="button" :class="{ active: scopeFilter === 'practice' }" @click="scopeFilter = 'practice'">自由练习</button>
      </div>
      <div class="segmented" role="group" aria-label="按评测状态筛选">
        <button type="button" :class="{ active: statusFilter === 'all' }" @click="statusFilter = 'all'">全部状态</button>
        <button type="button" :class="{ active: statusFilter === 'accepted' }" @click="statusFilter = 'accepted'">已通过</button>
        <button type="button" :class="{ active: statusFilter === 'failed' }" @click="statusFilter = 'failed'">未通过</button>
      </div>
      <select v-if="exercises.length" v-model="exerciseFilter" class="filter-select" aria-label="按题目筛选">
        <option value="all">全部题目</option>
        <option v-for="ex in exercises" :key="ex.id" :value="String(ex.id)">{{ ex.title }}</option>
      </select>
    </div>

    <div v-if="compareFirst" class="compare-banner">
      <span><GitCompareArrows :size="15" /> 已选基准：<strong>{{ compareFirst.title }} #{{ compareFirst.id }}</strong>，请点击另一条同题提交完成对比</span>
      <button type="button" class="text-button" @click="compareFirst = null">取消对比</button>
    </div>

    <section class="panel">
      <div class="panel-head">
        <History :size="18" />
        <h2>近期提交</h2>
      </div>
      <div v-if="!filtered.length" class="empty">
        <Clock3 :size="25" />
        <p>{{ records.length ? '当前筛选条件下没有提交记录' : '暂无提交记录' }}</p>
        <button v-if="!teacher && !records.length" class="text-button" @click="emit('navigate', 'practice')">
          前往练习 <ArrowRight :size="15" />
        </button>
      </div>
      <div v-for="row in filtered" :key="row.id" class="resource record-wrap">
        <button class="record-main" :disabled="!!busy" @click="emit('open', row)">
          <div>
            <strong>{{ row.title }}</strong>
            <small>
              {{ row.student ? row.student + ' · ' : '' }}
              {{ row.assignment_title ? row.assignment_title : (row.assignment_id ? '课程作业' : '自由练习') }} ·
              {{ formatTime(row.created) }} · #{{ row.id }}
              <template v-if="row.hints?.length"> · 已用 {{ row.hints.length }} 级提示</template>
            </small>
          </div>
          <span class="result-tag" :class="{ accepted: row.result.status === 'accepted' }">{{ row.result.label }}</span>
        </button>
        <button
          v-if="!compareFirst || compareFirst.exercise_id === row.exercise_id"
          type="button"
          class="compare-btn"
          :class="{ selected: compareFirst?.id === row.id }"
          :title="compareFirst ? '与此版本对比' : '选为版本对比基准'"
          @click="pickCompare(row, $event)"
        >
          <GitCompareArrows :size="15" />
        </button>
        <ChevronRight :size="16" class="muted" />
      </div>
    </section>
  </div>
</template>
