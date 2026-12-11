<script setup>
import { computed, ref } from 'vue'
import { Braces, CheckCircle2, ChevronRight, Search } from 'lucide-vue-next'

const props = defineProps({
  exercises: { type: Array, default: () => [] },
  solvedIds: { type: Array, default: () => [] },
})

const emit = defineEmits(['start'])

const keyword = ref('')
const topicFilter = ref('全部')
const statusFilter = ref('all')

const solved = computed(() => new Set(props.solvedIds))
const topics = computed(() => ['全部', ...new Set(props.exercises.map(item => item.topic).filter(Boolean))])

const matching = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return props.exercises.filter(item => {
    if (topicFilter.value !== '全部' && item.topic !== topicFilter.value) return false
    if (statusFilter.value === 'solved' && !solved.value.has(item.id)) return false
    if (statusFilter.value === 'unsolved' && solved.value.has(item.id)) return false
    if (!term) return true
    return [item.title, item.topic, item.difficulty, item.statement].some(v => (v || '').toLowerCase().includes(term))
  })
})
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>编程练习</h1>
        <p>选择题目编写 Python 代码，结合公开评测反馈与分层提示逐步排查问题。</p>
      </div>
      <span class="pill">已通过 {{ solved.size }} / {{ exercises.length }}</span>
    </div>

    <div class="filter-bar">
      <label class="search">
        <Search :size="18" />
        <input v-model="keyword" placeholder="搜索题目名称、知识点或题干关键词" aria-label="搜索题目" />
      </label>
      <div class="segmented" role="group" aria-label="按通过状态筛选">
        <button type="button" :class="{ active: statusFilter === 'all' }" @click="statusFilter = 'all'">全部</button>
        <button type="button" :class="{ active: statusFilter === 'unsolved' }" @click="statusFilter = 'unsolved'">待通过</button>
        <button type="button" :class="{ active: statusFilter === 'solved' }" @click="statusFilter = 'solved'">已通过</button>
      </div>
    </div>

    <div v-if="topics.length > 2" class="topic-bar">
      <button
        v-for="topic in topics"
        :key="topic"
        type="button"
        class="filter-chip"
        :class="{ active: topicFilter === topic }"
        @click="topicFilter = topic"
      >
        {{ topic }}
      </button>
    </div>

    <section class="exercise-grid">
      <button v-for="item in matching" :key="item.id" class="exercise-card" @click="emit('start', item)">
        <div class="exercise-icon"><Braces :size="22" /></div>
        <span class="difficulty" :class="{ advanced: item.difficulty === '进阶', basic: item.difficulty === '基础' }">{{ item.difficulty }}</span>
        <strong>{{ item.title }}</strong>
        <p class="exercise-desc">{{ item.statement }}</p>
        <div class="exercise-meta">
          <span>{{ item.topic }}</span>
          <span v-if="solved.has(item.id)" class="ok"><CheckCircle2 :size="14" /> 已通过</span>
          <ChevronRight v-else :size="16" />
        </div>
      </button>
    </section>

    <p v-if="!matching.length" class="empty">没有符合当前筛选条件的题目。</p>
  </div>
</template>
