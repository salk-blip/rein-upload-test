<script setup>
import { computed } from 'vue'
import { BarChart3, CheckCircle2, Lightbulb, PieChart, TrendingUp } from 'lucide-vue-next'
import { HINT_LABELS } from '../api/client'

const props = defineProps({
  data: { type: Object, required: true },
  live: { type: Boolean, default: false },
})

const STATUS_COLORS = {
  accepted: '#0d8a72',
  wrong_answer: '#d98a1c',
  syntax_error: '#cf4459',
  runtime_error: '#b4537c',
  time_limit: '#6c63b5',
  unsupported: '#7c91a6',
  service_error: '#97a7b8',
}

const totalStatus = computed(() => (
  (props.data.status_breakdown || []).reduce((acc, item) => acc + (item.count || 0), 0)
))

const donutSegments = computed(() => {
  const total = totalStatus.value
  if (!total) return []
  const circumference = 2 * Math.PI * 52
  let offset = 0
  return (props.data.status_breakdown || [])
    .filter(item => item.count > 0)
    .map(item => {
      const ratio = item.count / total
      const length = ratio * circumference
      const seg = {
        ...item,
        ratio,
        pct: Math.round(ratio * 100),
        color: STATUS_COLORS[item.status] || '#60778d',
        dashArray: `${length.toFixed(2)} ${(circumference - length).toFixed(2)}`,
        dashOffset: (-offset).toFixed(2),
      }
      offset += length
      return seg
    })
})

const topExercises = computed(() => (
  [...(props.data.exercise_stats || [])]
    .sort((a, b) => (b.submissions || 0) - (a.submissions || 0))
    .slice(0, 8)
))

const maxHintCount = computed(() => (
  Math.max(1, ...(props.data.hint_levels || []).map(item => item.count || 0))
))

const dailySeries = computed(() => (props.data.daily_submissions || []).slice(-7))
const maxDaily = computed(() => Math.max(1, ...dailySeries.value.map(item => item.total || 0)))

function shortDate(dateStr) {
  if (!dateStr) return ''
  return dateStr.length >= 10 ? dateStr.slice(5) : dateStr
}
</script>

<template>
  <section class="analytics-grid" aria-label="教学学情可视化分析">
    <!-- Status Breakdown Donut -->
    <article class="panel chart-card">
      <div class="panel-head">
        <PieChart :size="18" />
        <h2>评测结果分布</h2>
        <span class="pill" :class="{ 'active-pill': live }">{{ live ? '实时统计' : '近期提交汇总' }}</span>
      </div>
      <div class="panel-body">
        <div v-if="!totalStatus" class="chart-empty muted">暂无提交数据，学生提交代码后自动生成分布图。</div>
        <div v-else class="donut-layout">
          <div class="donut-wrap">
            <svg viewBox="0 0 140 140" class="donut-svg" role="img" aria-label="评测结果环形图">
              <circle cx="70" cy="70" r="52" fill="none" stroke="#e9eff5" stroke-width="18" />
              <circle
                v-for="seg in donutSegments"
                :key="seg.status"
                cx="70"
                cy="70"
                r="52"
                fill="none"
                :stroke="seg.color"
                stroke-width="18"
                :stroke-dasharray="seg.dashArray"
                :stroke-dashoffset="seg.dashOffset"
                transform="rotate(-90 70 70)"
              />
            </svg>
            <div class="donut-center">
              <strong>{{ Math.round((data.summary?.accept_rate || 0) * 100) }}%</strong>
              <small>总通过率</small>
            </div>
          </div>
          <ul class="donut-legend">
            <li v-for="seg in donutSegments" :key="seg.status">
              <span class="legend-dot" :style="{ background: seg.color }"></span>
              <span class="legend-label">{{ seg.label }}</span>
              <strong class="legend-val">{{ seg.count }}</strong>
              <small class="muted">{{ seg.pct }}%</small>
            </li>
          </ul>
        </div>
      </div>
    </article>

    <!-- 7-Day Submission Trend -->
    <article class="panel chart-card">
      <div class="panel-head">
        <TrendingUp :size="18" />
        <h2>近 7 日提交趋势</h2>
        <span class="pill">提交 / 通过</span>
      </div>
      <div class="panel-body">
        <div v-if="!dailySeries.length" class="chart-empty muted">暂无近期每日趋势记录。</div>
        <div v-else class="trend-chart">
          <div class="trend-bars">
            <div v-for="day in dailySeries" :key="day.date" class="trend-col">
              <div class="trend-nums">
                <strong>{{ day.total }}</strong>
              </div>
              <div class="trend-track" :title="`${day.date}：总提交 ${day.total} 次，通过 ${day.accepted} 次`">
                <div class="trend-total" :style="{ height: Math.max(4, Math.round((day.total / maxDaily) * 100)) + '%' }">
                  <div
                    class="trend-accepted"
                    :style="{ height: day.total ? Math.round((day.accepted / day.total) * 100) + '%' : '0%' }"
                  ></div>
                </div>
              </div>
              <small class="muted">{{ shortDate(day.date) }}</small>
            </div>
          </div>
          <div class="trend-legend">
            <span><i class="swatch total"></i> 总提交</span>
            <span><i class="swatch ok"></i> 评测通过</span>
          </div>
        </div>
      </div>
    </article>

    <!-- Per-Exercise Pass Rate Bars -->
    <article class="panel chart-card">
      <div class="panel-head">
        <BarChart3 :size="18" />
        <h2>各题提交与通过率</h2>
        <span class="pill">按活跃度排序</span>
      </div>
      <div class="panel-body">
        <div v-if="!topExercises.length" class="chart-empty muted">暂无题目统计数据。</div>
        <div v-else class="hbar-list">
          <div v-for="ex in topExercises" :key="ex.id" class="hbar-row">
            <div class="split hbar-head">
              <span class="hbar-title"><strong>{{ ex.title }}</strong> <small class="muted">{{ ex.topic }}</small></span>
              <span class="hbar-meta">
                <strong>{{ Math.round((ex.pass_rate || 0) * 100) }}%</strong>
                <small class="muted">· {{ ex.submissions || 0 }} 次提交</small>
              </span>
            </div>
            <div class="bar-track">
              <div
                class="bar-fill"
                :class="{ warn: (ex.pass_rate || 0) < 0.5 && (ex.submissions || 0) > 0 }"
                :style="{ width: Math.round((ex.pass_rate || 0) * 100) + '%' }"
              ></div>
            </div>
          </div>
        </div>
      </div>
    </article>

    <!-- Progressive Hint Level Distribution -->
    <article class="panel chart-card">
      <div class="panel-head">
        <Lightbulb :size="18" />
        <h2>三级调试提示求助分布</h2>
        <span class="pill">分层辅导</span>
      </div>
      <div class="panel-body">
        <div v-if="!(data.hint_levels || []).length" class="chart-empty muted">
          待后端学情接口接入或学生解锁调试提示后，展示 L1→L3 求助漏斗与有帮助率。
        </div>
        <div v-else class="hint-funnel">
          <div v-for="item in data.hint_levels" :key="item.level" class="funnel-row">
            <div class="split">
              <span class="funnel-label">
                <span class="hint-level-tag">L{{ item.level }}</span>
                <strong>{{ HINT_LABELS[item.level - 1] || ('第 ' + item.level + ' 级') }}</strong>
              </span>
              <span class="funnel-meta">
                <strong>{{ item.count }} 次</strong>
                <small v-if="typeof item.helpful_rate === 'number' && (item.rating_count === undefined || item.rating_count > 0)" class="ok">
                  <CheckCircle2 :size="12" /> 有帮助 {{ Math.round(item.helpful_rate * 100) }}%
                </small>
                <small v-else-if="item.rating_count === 0" class="muted">暂无评价</small>
              </span>
            </div>
            <div class="bar-track amber-track">
              <div
                class="bar-fill"
                :class="'funnel-l' + item.level"
                :style="{ width: Math.round(((item.count || 0) / maxHintCount) * 100) + '%' }"
              ></div>
            </div>
          </div>
        </div>
      </div>
    </article>
  </section>
</template>
