<script setup>
import { computed } from 'vue'
import {
  ArrowRight, Braces, CheckCircle2, ChevronRight, Clock3, CodeXml,
  FileText, History, MessageCircle,
} from 'lucide-vue-next'
import { formatDeadline, formatTime } from '../api/client'

const props = defineProps({
  exercises: { type: Array, default: () => [] },
  solvedIds: { type: Array, default: () => [] },
  assignments: { type: Array, default: () => [] },
  records: { type: Array, default: () => [] },
})

const emit = defineEmits(['start', 'navigate', 'open-assignment', 'open-submission'])

const solved = computed(() => new Set(props.solvedIds))
const progress = computed(() => (props.exercises.length ? Math.round((solved.value.size / props.exercises.length) * 100) : 0))
const nextExercise = computed(() => props.exercises.find(item => !solved.value.has(item.id)) || props.exercises[0])
const activeAssignments = computed(() => props.assignments.filter(item => !item.closed).slice(0, 3))
const recentRecords = computed(() => props.records.slice(0, 4))
</script>

<template>
  <div>
    <div class="page-heading">
      <h1>学习概览</h1>
      <p>查看题库通过进度、近期课程作业与最近提交，随时继续调试练习。</p>
    </div>

    <section class="hero">
      <div>
        <div class="kicker"><CodeXml :size="17" /> Python 程序设计基础</div>
        <h2>{{ solved.size === exercises.length && exercises.length ? '已完成全部基础练习' : '继续你的编程练习' }}</h2>
        <p v-if="nextExercise">推荐下一题 · {{ nextExercise.title }}（{{ nextExercise.topic }} · {{ nextExercise.difficulty }}）</p>
        <div class="hero-actions">
          <button class="button primary" :disabled="!nextExercise" @click="emit('start', nextExercise)">
            开始练习 <ArrowRight :size="17" />
          </button>
          <button class="button secondary" @click="emit('navigate', 'ask')">
            <MessageCircle :size="16" /> 课程答疑
          </button>
        </div>
      </div>
      <div class="progress-box">
        <div class="ring" :style="{ '--value': progress + '%' }">
          <span>{{ progress }}<small>%</small></span>
        </div>
        <div>
          <strong>题库通过进度</strong>
          <small>已通过 {{ solved.size }} / {{ exercises.length }} 道题</small>
        </div>
      </div>
    </section>

    <div v-if="activeAssignments.length" class="overview-block">
      <div class="section-head">
        <h2>进行中的课程作业</h2>
        <button class="text-button" @click="emit('navigate', 'assignments')">全部作业 <ArrowRight :size="15" /></button>
      </div>
      <section class="panel">
        <button
          v-for="item in activeAssignments"
          :key="item.id"
          class="resource"
          @click="emit('open-assignment', item.id)"
        >
          <div class="resource-lead">
            <span class="mini-icon"><FileText :size="16" /></span>
            <div>
              <strong>{{ item.title }}</strong>
              <small>{{ item.problem_count }} 道题 · 截止 {{ formatDeadline(item.due_at) }}</small>
            </div>
          </div>
          <span class="pill active-pill">进行中</span>
          <ChevronRight :size="16" />
        </button>
      </section>
    </div>

    <div class="section-head">
      <h2>课程练习</h2>
      <button class="text-button" @click="emit('navigate', 'practice')">全部题目（{{ exercises.length }}） <ArrowRight :size="15" /></button>
    </div>
    <section class="exercise-grid">
      <button v-for="item in exercises.slice(0, 4)" :key="item.id" class="exercise-card" @click="emit('start', item)">
        <div class="exercise-icon"><Braces :size="22" /></div>
        <span class="difficulty" :class="{ advanced: item.difficulty === '进阶', basic: item.difficulty === '基础' }">{{ item.difficulty }}</span>
        <strong>{{ item.title }}</strong>
        <div class="exercise-meta">
          <span>{{ item.topic }}</span>
          <span v-if="solved.has(item.id)" class="ok"><CheckCircle2 :size="14" /> 已通过</span>
          <ChevronRight v-else :size="16" />
        </div>
      </button>
    </section>

    <div v-if="recentRecords.length" class="overview-block">
      <div class="section-head">
        <h2>最近提交</h2>
        <button class="text-button" @click="emit('navigate', 'history')">全部记录 <ArrowRight :size="15" /></button>
      </div>
      <section class="panel">
        <button
          v-for="row in recentRecords"
          :key="row.id"
          class="resource record"
          @click="emit('open-submission', row)"
        >
          <div class="resource-lead">
            <span class="mini-icon"><History :size="16" /></span>
            <div>
              <strong>{{ row.title }}</strong>
              <small>{{ row.assignment_id ? '课程作业' : '自由练习' }} · {{ formatTime(row.created) }} · #{{ row.id }}</small>
            </div>
          </div>
          <span class="result-tag" :class="{ accepted: row.result.status === 'accepted' }">{{ row.result.label }}</span>
          <ChevronRight :size="16" />
        </button>
      </section>
    </div>

    <section class="ask-banner">
      <span class="exercise-icon"><MessageCircle :size="22" /></span>
      <div>
        <h2>课程答疑中心</h2>
        <p>遇到语法概念或调试疑问，可结合本课程讲义提问并一键核对原文出处。</p>
      </div>
      <button class="button secondary" @click="emit('navigate', 'ask')">去提问 <ArrowRight :size="16" /></button>
    </section>
  </div>
</template>
