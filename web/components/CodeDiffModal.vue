<script setup>
import { computed } from 'vue'
import { GitCompareArrows, X } from 'lucide-vue-next'
import { computeLineDiff, formatTime } from '../api/client'

const props = defineProps({
  before: { type: Object, required: true },
  after: { type: Object, required: true },
})

const emit = defineEmits(['close'])

const diffRows = computed(() => computeLineDiff(props.before.code, props.after.code))
const stats = computed(() => {
  let added = 0
  let removed = 0
  for (const row of diffRows.value) {
    if (row.type === 'add') added++
    else if (row.type === 'del') removed++
  }
  return { added, removed }
})
</script>

<template>
  <div class="overlay" @click.self="emit('close')" @keydown.esc="emit('close')">
    <section class="dialog dialog-wide" role="dialog" aria-modal="true" aria-labelledby="diff-title">
      <div class="panel-head">
        <GitCompareArrows :size="18" />
        <h2 id="diff-title">代码版本对比</h2>
        <span class="diff-stat add">+{{ stats.added }} 行</span>
        <span class="diff-stat del">-{{ stats.removed }} 行</span>
        <button class="icon-button" aria-label="关闭" @click="emit('close')"><X :size="20" /></button>
      </div>
      <div class="panel-body">
        <div class="diff-meta">
          <div class="diff-badge">
            <small>对比基准</small>
            <strong>{{ before.label || ('提交 #' + before.id) }}</strong>
            <span>{{ before.result?.label || '' }} {{ before.created ? '· ' + formatTime(before.created) : '' }}</span>
          </div>
          <div class="diff-badge current">
            <small>当前版本</small>
            <strong>{{ after.label || ('提交 #' + after.id) }}</strong>
            <span>{{ after.result?.label || '' }} {{ after.created ? '· ' + formatTime(after.created) : '' }}</span>
          </div>
        </div>
        <div v-if="!stats.added && !stats.removed" class="empty">两份代码内容完全一致。</div>
        <div v-else class="diff-view mono">
          <div v-for="(row, index) in diffRows" :key="index" class="diff-line" :class="row.type">
            <span class="diff-ln">{{ row.oldLine ?? '' }}</span>
            <span class="diff-ln">{{ row.newLine ?? '' }}</span>
            <span class="diff-sign">{{ row.type === 'add' ? '+' : row.type === 'del' ? '-' : ' ' }}</span>
            <span class="diff-text">{{ row.text || ' ' }}</span>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
