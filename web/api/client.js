export const HINT_LABELS = ['检查方向', '代码定位', '原因与思路']

export const HINT_DESCRIPTIONS = [
  '明确排查方向与一个可执行的小步骤',
  '定位相关代码行并说明核查依据',
  '分析可能原因与改进思路（不直接给完整代码）',
]

export const SOURCE_NAMES = {
  llm: '大模型生成',
  lecture: '讲义原文',
  offline: '离线预设提示',
  service_fallback: '模型暂不可用 · 本地回退',
  no_evidence: '讲义证据不足',
}

export const STATUS_META = {
  accepted: { label: '评测通过', tone: 'ok' },
  wrong_answer: { label: '答案错误', tone: 'warn' },
  syntax_error: { label: '语法错误', tone: 'err' },
  runtime_error: { label: '运行错误', tone: 'err' },
  time_limit: { label: '超过限制', tone: 'warn' },
  unsupported: { label: '语法暂不支持', tone: 'muted' },
  service_error: { label: '服务暂不可用', tone: 'muted' },
}

export function createApiClient({ getToken, onUnauthorized }) {
  return async function api(path, method = 'GET', body) {
    const token = getToken()
    const response = await fetch('/api' + path, {
      method,
      headers: {
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
    if (response.status === 204) return null
    let data = null
    try {
      data = await response.json()
    } catch {
      data = null
    }
    if (!response.ok) {
      if (response.status === 401 && path !== '/login') onUnauthorized?.()
      const details = Array.isArray(data?.detail)
        ? data.detail.map(item => item.msg).join('；')
        : data?.detail
      const err = new Error(details || '请求失败，请稍后再试。')
      err.status = response.status
      throw err
    }
    return data
  }
}

export function formatTime(value) {
  if (!value) return ''
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value * 1000))
}

export function formatDeadline(value) {
  if (!value) return ''
  return new Intl.DateTimeFormat('zh-CN', {
    dateStyle: 'medium',
    timeStyle: 'short',
    hour12: false,
  }).format(new Date(value * 1000))
}

export function extractErrorLine(result) {
  if (!result) return null
  if (typeof result.error_line === 'number' && result.error_line > 0) return result.error_line
  const candidates = [
    result.failure?.message,
    ...(result.public || []).map(item => item.message),
  ].filter(Boolean)
  for (const msg of candidates) {
    const zh = msg.match(/第\s*(\d+)\s*行/)
    if (zh) return Number(zh[1])
    const en = msg.match(/line\s+(\d+)/i)
    if (en) return Number(en[1])
  }
  return null
}

export function summarizeCases(result) {
  if (!result) return { publicPassed: 0, publicTotal: 0, hiddenPassed: 0, hiddenTotal: 0 }
  const pubList = result.public || []
  const publicTotal = typeof result.public_total === 'number' ? result.public_total : pubList.length
  const publicPassed = typeof result.public_passed === 'number'
    ? result.public_passed
    : pubList.filter(item => item.status === 'accepted').length
  const total = typeof result.total === 'number' ? result.total : publicTotal
  const passed = typeof result.passed === 'number' ? result.passed : publicPassed
  const hiddenTotal = typeof result.hidden_total === 'number'
    ? result.hidden_total
    : Math.max(0, total - publicTotal)
  const hiddenPassed = typeof result.hidden_passed === 'number'
    ? result.hidden_passed
    : Math.max(0, Math.min(hiddenTotal, passed - publicPassed))
  return { publicPassed, publicTotal, hiddenPassed, hiddenTotal }
}

export function computeLineDiff(beforeText = '', afterText = '') {
  const a = beforeText.replace(/\r\n/g, '\n').split('\n')
  const b = afterText.replace(/\r\n/g, '\n').split('\n')
  const m = a.length
  const n = b.length
  const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1))
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1])
    }
  }
  const rows = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      rows.push({ type: 'same', oldLine: i + 1, newLine: j + 1, text: a[i] })
      i++
      j++
    } else if (dp[i + 1][j] >= dp[i][j + 1]) {
      rows.push({ type: 'del', oldLine: i + 1, newLine: null, text: a[i] })
      i++
    } else {
      rows.push({ type: 'add', oldLine: null, newLine: j + 1, text: b[j] })
      j++
    }
  }
  while (i < m) {
    rows.push({ type: 'del', oldLine: i + 1, newLine: null, text: a[i] })
    i++
  }
  while (j < n) {
    rows.push({ type: 'add', oldLine: null, newLine: j + 1, text: b[j] })
    j++
  }
  return rows
}
