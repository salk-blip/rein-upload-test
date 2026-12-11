<script setup>
import { ref } from 'vue'
import { ArrowRight, Braces, CircleAlert, CodeXml, GraduationCap, Lightbulb } from 'lucide-vue-next'

defineProps({
  busy: { type: String, default: '' },
  error: { type: String, default: '' },
  demoEnabled: { type: Boolean, default: false },
})

const emit = defineEmits(['login'])
const credentials = ref({ username: '', password: '' })

function submitForm() {
  emit('login', { ...credentials.value })
}

function quickDemo(role) {
  emit('login', { username: role, password: 'demo1234' })
}
</script>

<template>
  <main class="login">
    <section class="login-showcase">
      <div class="login-brand">
        <span class="brand-icon"><Braces :size="23" /></span>
        <strong>程答</strong>
        <span class="brand-divider"></span>
        <span>程序设计课程平台</span>
      </div>
      <div class="login-contents">
        <div class="kicker"><GraduationCap :size="17" /> Python 程序设计学习空间</div>
        <h1>读懂代码，<br />解决下一步。</h1>
        <p>结合课程讲义溯源答疑与自动化代码评测。提交失败时，从一条可验证的调试提示开始独立排查。</p>
        <div class="preview-code">
          <div class="preview-top">
            <span></span><span></span><span></span>
            <small>practice.py</small>
          </div>
          <div class="preview-body">
            <div><span class="preview-ln">1</span><span class="code-purple">for</span> i <span class="code-purple">in</span> <span class="code-blue">range</span>(<span class="code-blue">len</span>(nums)):</div>
            <div><span class="preview-ln">2</span>&nbsp;&nbsp;&nbsp;&nbsp;<span class="code-purple">if</span> nums[i] &gt; <span class="code-green">0</span>:</div>
            <div><span class="preview-ln">3</span>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;count += <span class="code-green">1</span></div>
          </div>
          <div class="preview-bottom">
            <Lightbulb :size="16" />
            <span>一级提示：把唯一正数放在最后一位，核对循环访问的下标。</span>
          </div>
        </div>
      </div>
      <div class="login-foot">讲义溯源答疑 <span></span> 自动代码评测 <span></span> 三级递进调试 <span></span> 限时课程作业</div>
    </section>

    <section class="login-main">
      <div class="login-form">
        <div class="login-mobile"><Braces :size="23" /> 程答</div>
        <h2>登录课程平台</h2>
        <p class="muted">使用学生或教师账号进入工作台。</p>
        <form @submit.prevent="submitForm">
          <label>
            用户名
            <input v-model.trim="credentials.username" required maxlength="40" autocomplete="username" placeholder="输入用户名" />
          </label>
          <label>
            密码
            <input v-model="credentials.password" required maxlength="128" type="password" autocomplete="current-password" placeholder="输入密码" />
          </label>
          <button class="button primary wide" :disabled="!!busy">
            登录 <ArrowRight :size="17" />
          </button>
        </form>
        <div v-if="error" class="feedback error" role="alert"><CircleAlert :size="17" />{{ error }}</div>
        <template v-if="demoEnabled">
          <div class="login-separator"><span></span> 本地演示体验 <span></span></div>
          <div class="demo-buttons">
            <button type="button" class="button secondary" :disabled="!!busy" @click="quickDemo('student')">
              <CodeXml :size="17" /> 学生体验
            </button>
            <button type="button" class="button secondary" :disabled="!!busy" @click="quickDemo('teacher')">
              <GraduationCap :size="17" /> 教师体验
            </button>
          </div>
        </template>
      </div>
    </section>
  </main>
</template>
