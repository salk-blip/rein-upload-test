<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import {
  BookOpen, ChevronRight, MessageCircle, MessageSquareText, Plus,
  Search, Send, Sparkles, Trash2,
} from 'lucide-vue-next'
import { formatTime, SOURCE_NAMES } from '../api/client'

const props = defineProps({
  lessons: { type: Array, default: () => [] },
  sessions: { type: Array, default: () => [] },
  activeSessionId: { type: Number, default: null },
  messages: { type: Array, default: () => [] },
  sessionsSupported: { type: Boolean, default: true },
  busy: { type: String, default: '' },
})

const emit = defineEmits(['ask', 'open-lesson', 'new-session', 'select-session', 'delete-session'])

const question = ref('')
const lessonFilter = ref('')
const chatStream = ref(null)

const prompts = [
  'range(n) 为什么不包含 n？',
  'input().split() 有什么作用？',
  'break 和 continue 有什么区别？',
  '字典的 get(key, 0) 怎么统计词频？',
]

const filteredLessons = computed(() => {
  const q = lessonFilter.value.trim().toLowerCase()
  if (!q) return props.lessons
  return props.lessons.filter(item => [item.title, item.section, item.topic, item.content].some(v => (v || '').toLowerCase().includes(q)))
})

function send(prefill) {
  const text = (prefill || question.value).trim()
  if (text.length < 2) return
  emit('ask', text)
  if (!prefill) question.value = ''
}

watch(() => props.messages.length, async () => {
  await nextTick()
  if (chatStream.value) {
    chatStream.value.scrollTop = chatStream.value.scrollHeight
  }
})
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>课程答疑</h1>
        <p>围绕课程讲义进行多轮追问，系统检索相关章节并强制校验引用出处。</p>
      </div>
      <button class="button primary btn-sm" :disabled="!!busy" @click="emit('new-session')">
        <Plus :size="15" /> 新建对话
      </button>
    </div>

    <div class="ask-workbench">
      <!-- Left: Persisted Session History -->
      <aside class="panel qa-sessions">
        <div class="panel-head">
          <MessageSquareText :size="17" />
          <h2>历史对话</h2>
          <span v-if="sessions.length" class="pill">{{ sessions.length }}</span>
        </div>
        <div v-if="!sessionsSupported" class="panel-body qa-session-note">
          <small class="muted">当前为本地会话模式；后端答疑持久化接口就绪后自动同步历史记录。</small>
        </div>
        <div v-else-if="!sessions.length" class="empty compact-empty">
          <small>暂无历史会话，提问后自动保存。</small>
        </div>
        <div v-else class="session-list">
          <div
            v-for="item in sessions"
            :key="item.id"
            class="session-row"
            :class="{ active: activeSessionId === item.id }"
          >
            <button type="button" class="session-select" @click="emit('select-session', item.id)">
              <strong>{{ item.title }}</strong>
              <small>{{ item.message_count || 0 }} 条消息 · {{ formatTime(item.updated) }}</small>
            </button>
            <button
              type="button"
              class="icon-action danger-hover"
              title="删除会话"
              :aria-label="'删除会话 ' + item.title"
              @click="emit('delete-session', item)"
            >
              <Trash2 :size="14" />
            </button>
          </div>
        </div>
      </aside>

      <!-- Center: Multi-turn Chat Area -->
      <section class="panel qa-main">
        <div class="panel-head">
          <MessageCircle :size="18" />
          <h2>{{ activeSessionId ? '当前多轮答疑' : '新对话 · 课程助教' }}</h2>
          <span class="pill">讲义引用校验</span>
        </div>

        <div ref="chatStream" class="chat-stream">
          <div v-if="!messages.length" class="chat-welcome">
            <div class="suggest-title"><Sparkles :size="15" /> 可以直接点选常见问题，或输入你的疑问</div>
            <div class="suggest-chips">
              <button v-for="item in prompts" :key="item" class="chip" :disabled="!!busy" @click="send(item)">
                {{ item }}
              </button>
            </div>
          </div>

          <template v-for="(msg, index) in messages" :key="msg.id || index">
            <div v-if="msg.role === 'user'" class="chat-turn user">
              <div class="user-bubble preserve">{{ msg.content }}</div>
            </div>
            <article v-else class="chat-turn assistant">
              <div class="assistant-card">
                <div class="split answer-head">
                  <strong class="assistant-label">程答助教</strong>
                  <span v-if="msg.source" class="source-pill" :class="msg.source">
                    {{ SOURCE_NAMES[msg.source] || msg.source }}
                  </span>
                </div>
                <p class="preserve answer-body">{{ msg.content }}</p>
                <div v-if="msg.citations?.length" class="citations">
                  <button
                    v-for="citation in msg.citations"
                    :key="citation.id"
                    class="citation-card"
                    @click="emit('open-lesson', citation)"
                  >
                    <BookOpen :size="14" />
                    <span>{{ citation.section }}</span>
                    <small>{{ citation.topic }}</small>
                    <ChevronRight :size="14" />
                  </button>
                </div>
                <div v-else-if="msg.source === 'no_evidence' && lessons.length" class="no-evidence-tip">
                  <small class="muted">可浏览右侧课程讲义目录，或换用更具体的语法关键词继续追问。</small>
                </div>
              </div>
            </article>
          </template>
        </div>

        <form class="chat-composer" @submit.prevent="send()">
          <label class="sr-only" for="question">课程问题</label>
          <textarea
            id="question"
            v-model="question"
            maxlength="500"
            rows="2"
            :placeholder="messages.length ? '继续追问上下文相关问题…（Ctrl + Enter 发送）' : '例如：列表为空时，怎样检查循环边界？（Ctrl + Enter 发送）'"
            @keydown.ctrl.enter="send()"
            @keydown.meta.enter="send()"
          ></textarea>
          <div class="split wide">
            <small class="muted">{{ messages.length ? '支持围绕当前对话继续追问' : '按 Ctrl + Enter 快速发送' }}</small>
            <button class="button primary btn-sm" :disabled="!!busy || question.trim().length < 2">
              <Send :size="15" /> {{ busy === 'ask' ? '检索回答中…' : '发送问题' }}
            </button>
          </div>
        </form>
      </section>

      <!-- Right: Course Lessons Sidebar -->
      <section class="panel resources qa-lessons">
        <div class="panel-head">
          <BookOpen :size="18" />
          <h2>课程讲义</h2>
          <span class="pill">{{ lessons.length }} 节</span>
        </div>
        <div class="sidebar-search-wrap">
          <label class="search compact-search">
            <Search :size="15" />
            <input v-model="lessonFilter" placeholder="筛选章节或知识点" aria-label="筛选课程讲义" />
          </label>
        </div>
        <div class="qa-lesson-scroll">
          <button v-for="lesson in filteredLessons" :key="lesson.id" class="resource" @click="emit('open-lesson', lesson)">
            <div>
              <strong>{{ lesson.section }}</strong>
              <small>{{ lesson.title }} · {{ lesson.topic }}</small>
            </div>
            <ChevronRight :size="16" />
          </button>
          <p v-if="!filteredLessons.length" class="empty">没有匹配的讲义段落。</p>
        </div>
      </section>
    </div>
  </div>
</template>
