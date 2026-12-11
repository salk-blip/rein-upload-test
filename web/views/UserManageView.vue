<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  CheckCircle2, CircleAlert, KeyRound, Plus, Search, ShieldCheck,
  UserCheck, UserX, Users, X,
} from 'lucide-vue-next'

const props = defineProps({
  request: { type: Function, required: true },
})

const users = ref([])
const loading = ref(true)
const unsupported = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const keyword = ref('')
const roleFilter = ref('all')

const createOpen = ref(false)
const createForm = ref({ username: '', name: '', role: 'student', password: '' })
const resetTarget = ref(null)
const resetPassword = ref('')

const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  return users.value.filter(u => {
    if (roleFilter.value !== 'all' && u.role !== roleFilter.value) return false
    if (!q) return true
    return [u.username, u.name].some(v => (v || '').toLowerCase().includes(q))
  })
})

const stats = computed(() => {
  const total = users.value.length
  const students = users.value.filter(u => u.role === 'student').length
  const active = users.value.filter(u => u.active !== false).length
  return { total, students, teachers: total - students, active }
})

async function loadUsers() {
  loading.value = true
  error.value = ''
  try {
    users.value = await props.request('/teacher/users')
    unsupported.value = false
  } catch (err) {
    if (err.status === 404 || err.status === 405) {
      unsupported.value = true
    } else {
      error.value = err.message
    }
  } finally {
    loading.value = false
  }
}

async function createUser() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await props.request('/teacher/users', 'POST', { ...createForm.value })
    createOpen.value = false
    createForm.value = { username: '', name: '', role: 'student', password: '' }
    notice.value = '已创建新账号。'
    await loadUsers()
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function toggleActive(user) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    const next = user.active === false
    await props.request(`/teacher/users/${user.id}`, 'PATCH', { active: next })
    notice.value = next ? `已启用账号 ${user.username}。` : `已停用账号 ${user.username}。`
    await loadUsers()
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

async function submitResetPassword() {
  if (busy.value || !resetTarget.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await props.request(`/teacher/users/${resetTarget.value.id}`, 'PATCH', { password: resetPassword.value })
    notice.value = `已重置 ${resetTarget.value.name}（${resetTarget.value.username}）的登录密码。`
    resetTarget.value = null
    resetPassword.value = ''
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

onMounted(loadUsers)
</script>

<template>
  <div>
    <div class="page-heading split">
      <div>
        <h1>账号管理</h1>
        <p>创建学生与教师账号、管理账号启用状态并重置登录密码，替代命令行逐一维护。</p>
      </div>
      <button v-if="!unsupported" class="button primary" :disabled="busy" @click="createOpen = true">
        <Plus :size="16" /> 新建账号
      </button>
    </div>

    <div v-if="error" class="feedback error" role="alert"><CircleAlert :size="17" />{{ error }}</div>
    <div v-if="notice" class="feedback success" role="status"><CheckCircle2 :size="17" />{{ notice }}</div>

    <section v-if="unsupported" class="panel">
      <div class="panel-body empty">
        <ShieldCheck :size="28" class="muted" />
        <p><strong>账号管理接口尚未部署</strong></p>
        <p class="muted">前端页面已按阶段 2 契约完成对接（<code>GET/POST /api/teacher/users</code>、<code>PATCH /api/teacher/users/{id}</code>），待后端阶段 2 同步后即可直接启用。</p>
      </div>
    </section>

    <template v-else>
      <div class="teacher-stats teacher-stats-4">
        <div class="panel stat"><Users :size="20" /><div><strong>{{ stats.total }}</strong><span>总账号数</span></div></div>
        <div class="panel stat"><UserCheck :size="20" /><div><strong>{{ stats.students }}</strong><span>学生账号</span></div></div>
        <div class="panel stat"><ShieldCheck :size="20" /><div><strong>{{ stats.teachers }}</strong><span>教师账号</span></div></div>
        <div class="panel stat"><CheckCircle2 :size="20" /><div><strong>{{ stats.active }}</strong><span>启用中</span></div></div>
      </div>

      <div class="filter-bar">
        <label class="search">
          <Search :size="17" />
          <input v-model="keyword" placeholder="搜索用户名或姓名" aria-label="搜索账号" />
        </label>
        <div class="segmented" role="group" aria-label="按角色筛选">
          <button type="button" :class="{ active: roleFilter === 'all' }" @click="roleFilter = 'all'">全部角色</button>
          <button type="button" :class="{ active: roleFilter === 'student' }" @click="roleFilter = 'student'">学生</button>
          <button type="button" :class="{ active: roleFilter === 'teacher' }" @click="roleFilter = 'teacher'">教师</button>
        </div>
      </div>

      <section class="panel">
        <div class="panel-head">
          <Users :size="18" />
          <h2>课程用户列表</h2>
          <span class="pill">{{ filtered.length }} 人</span>
        </div>
        <div v-if="loading" class="empty">正在加载用户列表…</div>
        <div v-else-if="!filtered.length" class="empty">没有匹配的账号记录。</div>
        <div v-else class="user-table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>姓名 / 用户名</th>
                <th>角色</th>
                <th>提交数</th>
                <th>状态</th>
                <th class="right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="u in filtered" :key="u.id">
                <td><strong>{{ u.name }}</strong> <small class="muted mono">{{ u.username }}</small></td>
                <td><span class="pill">{{ u.role === 'teacher' ? '教师' : '学生' }}</span></td>
                <td class="mono">{{ u.submissions ?? 0 }}</td>
                <td>
                  <span class="pill" :class="u.active === false ? 'danger-pill' : 'active-pill'">
                    {{ u.active === false ? '已停用' : '正常' }}
                  </span>
                </td>
                <td class="right table-actions">
                  <button
                    type="button"
                    class="button secondary btn-sm"
                    :disabled="busy"
                    @click="resetTarget = u; resetPassword = ''"
                  >
                    <KeyRound :size="14" /> 重置密码
                  </button>
                  <button
                    type="button"
                    class="button secondary btn-sm"
                    :disabled="busy"
                    @click="toggleActive(u)"
                  >
                    <component :is="u.active === false ? UserCheck : UserX" :size="14" />
                    {{ u.active === false ? '启用' : '停用' }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <!-- Create User Modal -->
    <div v-if="createOpen" class="overlay" @click.self="createOpen = false" @keydown.esc="createOpen = false">
      <section class="dialog dialog-sm" role="dialog" aria-modal="true" aria-labelledby="create-user-title">
        <div class="panel-head">
          <Plus :size="18" />
          <h2 id="create-user-title">新建课程账号</h2>
          <button class="icon-button" aria-label="关闭" @click="createOpen = false"><X :size="19" /></button>
        </div>
        <form class="panel-body teacher-form" @submit.prevent="createUser">
          <label>用户名（登录凭证）<input v-model.trim="createForm.username" maxlength="40" required placeholder="例如：2023001 或 zhangsan" /></label>
          <label>显示姓名<input v-model.trim="createForm.name" maxlength="40" required placeholder="例如：张三" /></label>
          <label>
            角色
            <select v-model="createForm.role">
              <option value="student">学生</option>
              <option value="teacher">教师</option>
            </select>
          </label>
          <label>初始密码<input v-model="createForm.password" type="password" minlength="8" maxlength="128" required placeholder="至少 8 位字符" /></label>
          <div class="confirm-actions">
            <button type="button" class="button secondary" :disabled="busy" @click="createOpen = false">取消</button>
            <button class="button primary" :disabled="busy">{{ busy ? '创建中…' : '确认创建' }}</button>
          </div>
        </form>
      </section>
    </div>

    <!-- Reset Password Modal -->
    <div v-if="resetTarget" class="overlay" @click.self="resetTarget = null" @keydown.esc="resetTarget = null">
      <section class="dialog dialog-sm" role="dialog" aria-modal="true" aria-labelledby="reset-pwd-title">
        <div class="panel-head">
          <KeyRound :size="18" />
          <h2 id="reset-pwd-title">重置登录密码</h2>
          <button class="icon-button" aria-label="关闭" @click="resetTarget = null"><X :size="19" /></button>
        </div>
        <form class="panel-body teacher-form" @submit.prevent="submitResetPassword">
          <p class="muted">正在为 <strong>{{ resetTarget.name }}</strong>（<code>{{ resetTarget.username }}</code>）设置新密码。</p>
          <label>新密码<input v-model="resetPassword" type="password" minlength="8" maxlength="128" required placeholder="输入至少 8 位新密码" /></label>
          <div class="confirm-actions">
            <button type="button" class="button secondary" :disabled="busy" @click="resetTarget = null">取消</button>
            <button class="button primary" :disabled="busy">{{ busy ? '保存中…' : '保存新密码' }}</button>
          </div>
        </form>
      </section>
    </div>
  </div>
</template>
