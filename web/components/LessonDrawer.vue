<script setup>
import { computed, ref, watch } from 'vue'
import { BookOpen, Search, X } from 'lucide-vue-next'

const props = defineProps({
  lessons: { type: Array, default: () => [] },
  initialTopic: { type: String, default: '' },
  initialLesson: { type: Object, default: null },
})

const emit = defineEmits(['close'])
const keyword = ref('')
const selected = ref(props.initialLesson || null)

watch(() => props.initialLesson, val => {
  selected.value = val || null
})

const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  const items = props.lessons.filter(item => {
    if (!q) return true
    return [item.title, item.section, item.topic, item.content].some(v => (v || '').toLowerCase().includes(q))
  })
  if (!props.initialTopic || q) return items
  return [...items].sort((a, b) => Number(b.topic === props.initialTopic) - Number(a.topic === props.initialTopic))
})
</script>

<template>
  <div class="drawer-overlay" @click.self="emit('close')" @keydown.esc="emit('close')">
    <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
      <div class="panel-head">
        <BookOpen :size="18" />
        <h2 id="drawer-title">{{ selected ? selected.section : '课程讲义速查' }}</h2>
        <button class="icon-button" aria-label="关闭" @click="emit('close')"><X :size="20" /></button>
      </div>

      <div v-if="selected" class="panel-body drawer-body">
        <div class="split drawer-meta">
          <span class="pill">{{ selected.topic }}</span>
          <small class="muted">{{ selected.title }}</small>
        </div>
        <p class="preserve lesson-content">{{ selected.content }}</p>
        <button v-if="lessons.length > 1" class="text-button" @click="selected = null">查看全部讲义段落</button>
      </div>

      <div v-else class="panel-body drawer-body">
        <label class="search drawer-search">
          <Search :size="16" />
          <input v-model="keyword" placeholder="搜索知识点、章节或关键字" aria-label="搜索讲义" />
        </label>
        <p v-if="initialTopic && !keyword" class="muted drawer-tip">已优先置顶「{{ initialTopic }}」相关讲义。</p>
        <div class="drawer-list">
          <button
            v-for="item in filtered"
            :key="item.id"
            class="drawer-item"
            :class="{ highlight: initialTopic && item.topic === initialTopic }"
            @click="selected = item"
          >
            <div class="split">
              <strong>{{ item.section }}</strong>
              <span class="pill">{{ item.topic }}</span>
            </div>
            <small class="muted">{{ item.title }}</small>
            <p class="drawer-excerpt">{{ item.content }}</p>
          </button>
          <p v-if="!filtered.length" class="empty">没有匹配的讲义内容。</p>
        </div>
      </div>
    </aside>
  </div>
</template>
