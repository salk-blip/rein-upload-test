<script setup>
import { CheckCircle2, Lightbulb, LoaderCircle, Lock, ThumbsDown, ThumbsUp } from 'lucide-vue-next'
import { HINT_DESCRIPTIONS, HINT_LABELS, SOURCE_NAMES } from '../api/client'

defineProps({
  hints: { type: Array, default: () => [] },
  busy: { type: Boolean, default: false },
  feedbackMap: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['reveal', 'feedback'])
</script>

<template>
  <section class="panel hint-panel">
    <div class="panel-head">
      <Lightbulb :size="18" />
      <h2>分层调试提示</h2>
      <span class="pill">已解锁 {{ hints.length }} / 3 级</span>
    </div>
    <div class="panel-body">
      <div class="hint-stepper" role="list" aria-label="提示解锁进度">
        <div
          v-for="(label, idx) in HINT_LABELS"
          :key="label"
          role="listitem"
          class="step-chip"
          :class="{ done: hints.length > idx, next: hints.length === idx }"
        >
          <CheckCircle2 v-if="hints.length > idx" :size="14" />
          <Lock v-else-if="hints.length < idx" :size="13" />
          <Lightbulb v-else :size="14" />
          <span>L{{ idx + 1 }} {{ label }}</span>
        </div>
      </div>

      <p v-if="!hints.length" class="muted hint-intro">
        系统将结合题目说明、当前代码与公开评测反馈，按“检查方向 → 代码定位 → 原因与思路”逐级引导排查，不会直接给出完整代码。
      </p>

      <div v-for="hint in hints" :key="hint.level" class="hint-card" :class="'level-' + hint.level">
        <div class="split">
          <div class="hint-title">
            <span class="hint-level-tag">第 {{ hint.level }} 级</span>
            <strong>{{ HINT_LABELS[hint.level - 1] }}</strong>
          </div>
          <span class="source-pill" :class="hint.source">{{ SOURCE_NAMES[hint.source] || hint.source }}</span>
        </div>
        <p class="preserve hint-text">{{ hint.text }}</p>
        <div class="hint-foot">
          <small class="muted">{{ HINT_DESCRIPTIONS[hint.level - 1] }}</small>
          <div class="hint-vote" role="group" aria-label="评价提示是否有帮助">
            <button
              type="button"
              class="vote-btn"
              :class="{ active: (feedbackMap[hint.level] ?? hint.helpful) === true }"
              title="有帮助"
              @click="emit('feedback', { level: hint.level, helpful: true })"
            >
              <ThumbsUp :size="13" /> 有帮助
            </button>
            <button
              type="button"
              class="vote-btn"
              :class="{ active: (feedbackMap[hint.level] ?? hint.helpful) === false }"
              title="不够清晰"
              @click="emit('feedback', { level: hint.level, helpful: false })"
            >
              <ThumbsDown :size="13" /> 需改进
            </button>
          </div>
        </div>
      </div>

      <div v-if="hints.length < 3" class="hint-action">
        <button class="button secondary" :disabled="busy" @click="emit('reveal')">
          <LoaderCircle v-if="busy" :size="16" class="spin" />
          <Lightbulb v-else :size="16" />
          {{ hints.length ? `解锁第 ${hints.length + 1} 级 · ${HINT_LABELS[hints.length]}` : '获取一级提示 · 检查方向' }}
        </button>
        <small class="muted">{{ HINT_DESCRIPTIONS[hints.length] }}</small>
      </div>
    </div>
  </section>
</template>
