<script setup>
import { computed, ref } from 'vue'
import {
  ArrowLeft, BookOpen, Check, CheckCircle2, CircleAlert, Copy, FileText,
  GitCompareArrows, History, LoaderCircle, Play, RotateCcw, Terminal,
} from 'lucide-vue-next'
import CodeEditor from '../components/CodeEditor.vue'
import HintLadder from '../components/HintLadder.vue'
import { extractErrorLine, formatTime, summarizeCases } from '../api/client'

const props = defineProps({
  exercise: { type: Object, required: true },
  assignment: { type: Object, default: null },
  code: { type: String, default: '' },
  submission: { type: Object, default: null },
  hints: { type: Array, default: () => [] },
  feedbackMap: { type: Object, default: () => ({}) },
  relatedRecords: { type: Array, default: () => [] },
  judgeMode: { type: String, default: 'offline' },
  busy: { type: String, default: '' },
})

const emit = defineEmits([
  'update:code', 'back', 'submit', 'reveal-hint', 'hint-feedback',
  'open-lessons', 'open-submission', 'compare-previous',
])

const copiedSample = ref(-1)

const canHint = computed(() => (
  Boolean(props.submission) && !['accepted', 'service_error', 'unsupported'].includes(props.submission.result.status)
))

const errorLine = computed(() => {
  if (!props.submission || props.code !== props.submission.code) return null
  if (props.submission.result.status === 'accepted') return null
  return extractErrorLine(props.submission.result)
})

const caseSummary = computed(() => summarizeCases(props.submission?.result))

const previousRecord = computed(() => {
  if (!props.relatedRecords.length) return null
  if (!props.submission) return props.relatedRecords[0]
  return props.relatedRecords.find(item => item.id !== props.submission.id) || null
})

function compareWithStarter() {
  emit('compare-previous', {
    before: { id: '初始代码', label: '初始代码', code: props.exercise.starter || '' },
    after: {
      id: props.submission?.id || '当前编辑',
      label: props.submission ? `提交 #${props.submission.id}` : '当前编辑代码',
      code: props.code,
      result: props.submission?.result,
      created: props.submission?.created,
    },
  })
}

async function copySample(input, index) {
  try {
    await navigator.clipboard.writeText(input || '')
    copiedSample.value = index
    setTimeout(() => { copiedSample.value = -1 }, 1400)
  } catch {
    copiedSample.value = -1
  }
}

function splitLines(text) {
  return (text || '').replace(/\r\n/g, '\n').split('\n')
}
</script>

<template>
  <div>
    <div class="workbench-top">
      <button class="text-button back" @click="emit('back')">
        <ArrowLeft :size="16" /> {{ assignment ? '返回作业' : '返回题库' }}
      </button>
      <div class="workbench-tools">
        <button type="button" class="button secondary btn-sm" @click="emit('open-lessons', exercise.topic)">
          <BookOpen :size="15" /> 查相关讲义
        </button>
        <button
          v-if="previousRecord"
          type="button"
          class="button secondary btn-sm"
          @click="emit('compare-previous', { beforeId: previousRecord.id, after: submission || { label: '当前编辑代码', code } })"
        >
          <GitCompareArrows :size="15" /> 对比上次提交
        </button>
        <button
          v-else-if="exercise.starter && code !== exercise.starter"
          type="button"
          class="button secondary btn-sm"
          @click="compareWithStarter"
        >
          <GitCompareArrows :size="15" /> 对比初始代码
        </button>
      </div>
    </div>

    <div class="page-heading split">
      <div>
        <h1>{{ exercise.title }}</h1>
        <p>{{ assignment ? assignment.title + ' · ' : '' }}{{ exercise.topic }} · {{ exercise.difficulty }}</p>
        <p v-if="assignment?.closed" class="warn-text">本次作业已截止，提交记录与提示仍可查看。</p>
      </div>
      <span class="pill">{{ judgeMode === 'judge0' ? 'Judge0 独立判题' : '离线子集评测' }}</span>
    </div>

    <div class="editor-grid">
      <div class="problem-stack">
        <section class="panel problem">
          <div class="panel-head"><FileText :size="18" /><h2>题目说明</h2></div>
          <div class="panel-body">
            <p class="preserve">{{ exercise.statement }}</p>
            <h3>输入说明</h3>
            <p class="preserve">{{ exercise.input_spec }}</p>
            <h3>输出说明</h3>
            <p class="preserve">{{ exercise.output_spec }}</p>
            <h3>公开样例</h3>
            <div v-for="(item, index) in exercise.cases" :key="index" class="sample-card">
              <div class="split sample-head">
                <small>样例 {{ index + 1 }}</small>
                <button type="button" class="text-button copy-mini" @click="copySample(item.input, index)">
                  <Check v-if="copiedSample === index" :size="13" />
                  <Copy v-else :size="13" />
                  {{ copiedSample === index ? '已复制输入' : '复制输入' }}
                </button>
              </div>
              <div class="sample">
                <div>
                  <small>输入</small>
                  <pre>{{ item.input || '（空行）' }}</pre>
                </div>
                <div>
                  <small>预期输出</small>
                  <pre>{{ item.expected || '（空输出）' }}</pre>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section v-if="relatedRecords.length" class="panel">
          <div class="panel-head">
            <History :size="18" />
            <h2>本题提交版本</h2>
            <span class="pill">{{ relatedRecords.length }} 次</span>
          </div>
          <div class="version-list">
            <button
              v-for="row in relatedRecords.slice(0, 6)"
              :key="row.id"
              class="resource version-row"
              :class="{ current: submission?.id === row.id }"
              @click="emit('open-submission', row)"
            >
              <div>
                <strong>提交 #{{ row.id }}</strong>
                <small>{{ formatTime(row.created) }}</small>
              </div>
              <span class="result-tag" :class="{ accepted: row.result.status === 'accepted' }">{{ row.result.label }}</span>
            </button>
          </div>
        </section>
      </div>

      <div class="editor-stack">
        <section class="panel code-panel">
          <div class="panel-head">
            <Terminal :size="18" />
            <h2>代码编辑器</h2>
            <span v-if="errorLine" class="error-line-pill">关注第 {{ errorLine }} 行</span>
            <span class="pill">Python 3</span>
          </div>
          <CodeEditor
            :model-value="code"
            :error-line="errorLine"
            :readonly="Boolean(assignment?.closed)"
            @update:model-value="emit('update:code', $event)"
            @submit="!busy && code.trim() && !assignment?.closed && emit('submit')"
          />
          <div class="panel-actions">
            <div class="action-left">
              <button class="button secondary" :disabled="!!busy || assignment?.closed" @click="emit('update:code', exercise.starter || '')">
                <RotateCcw :size="15" /> 恢复初始代码
              </button>
              <small class="muted shortcut-tip">快捷键 Ctrl + Enter 提交</small>
            </div>
            <button class="button primary" :disabled="!!busy || !code.trim() || assignment?.closed" @click="emit('submit')">
              <LoaderCircle v-if="busy === 'submit'" :size="16" class="spin" />
              <Play v-else :size="16" />
              {{ busy === 'submit' ? '正在评测' : '提交评测' }}
            </button>
          </div>
        </section>

        <section v-if="submission" class="panel" aria-live="polite">
          <div class="panel-head">
            <component :is="submission.result.status === 'accepted' ? CheckCircle2 : CircleAlert" :size="18" />
            <h2>评测结果</h2>
            <span class="result-tag" :class="{ accepted: submission.result.status === 'accepted' }">{{ submission.result.label }}</span>
          </div>
          <div class="panel-body">
            <div class="judge-summary">
              <div class="judge-metric">
                <strong>{{ submission.result.passed }} / {{ submission.result.total }}</strong>
                <small>总计通过用例</small>
              </div>
              <div class="judge-metric">
                <strong>{{ caseSummary.publicPassed }} / {{ caseSummary.publicTotal }}</strong>
                <small>公开样例通过</small>
              </div>
              <div class="judge-metric">
                <strong>{{ caseSummary.hiddenPassed }} / {{ caseSummary.hiddenTotal }}</strong>
                <small>隐藏用例通过</small>
              </div>
            </div>

            <p v-if="code !== submission.code" class="muted edit-note">编辑器中的代码已修改，下方结果对应提交 #{{ submission.id }}。</p>

            <div
              v-if="caseSummary.publicPassed === caseSummary.publicTotal && submission.result.status !== 'accepted' && caseSummary.hiddenTotal > 0"
              class="hidden-hint-box"
            >
              公开样例已全部通过，但仍有 {{ caseSummary.hiddenTotal - caseSummary.hiddenPassed }} 个隐藏边界用例未通过。可借助下方分级提示排查空输入、极值或重复元素等边界场景。
            </div>

            <div v-for="(item, index) in submission.result.public" :key="index" class="test-result" :class="item.status === 'accepted' ? 'pass' : 'fail'">
              <div class="split">
                <strong>公开样例 {{ index + 1 }}</strong>
                <span :class="item.status === 'accepted' ? 'ok' : 'fail-text'">{{ item.status === 'accepted' ? '通过' : '未通过' }}</span>
              </div>
              <div v-if="item.status !== 'accepted'" class="sample-diff">
                <div class="sample-diff-row">
                  <small>输入</small>
                  <pre>{{ item.input || '（空行）' }}</pre>
                </div>
                <div v-if="item.message" class="sample-error-msg preserve">{{ item.message }}</div>
                <div v-else class="diff-cols">
                  <div>
                    <small>预期输出</small>
                    <pre class="expect-box"><template v-for="(ln, i) in splitLines(item.expected || '（空输出）')" :key="i"><span :class="{ mismatch: ln !== splitLines(item.actual || '（空输出）')[i] }">{{ ln }}</span>{{ i < splitLines(item.expected || '（空输出）').length - 1 ? '\n' : '' }}</template></pre>
                  </div>
                  <div>
                    <small>实际输出</small>
                    <pre class="actual-box"><template v-for="(ln, i) in splitLines(item.actual || '（空输出）')" :key="i"><span :class="{ mismatch: ln !== splitLines(item.expected || '（空输出）')[i] }">{{ ln }}</span>{{ i < splitLines(item.actual || '（空输出）').length - 1 ? '\n' : '' }}</template></pre>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <HintLadder
          v-if="canHint"
          :hints="hints"
          :busy="busy === 'hint'"
          :feedback-map="feedbackMap"
          @reveal="emit('reveal-hint')"
          @feedback="emit('hint-feedback', $event)"
        />
      </div>
    </div>
  </div>
</template>
