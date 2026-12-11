<script setup>
import { AlertTriangle, X } from 'lucide-vue-next'

defineProps({
  title: { type: String, default: '确认操作' },
  message: { type: String, required: true },
  confirmText: { type: String, default: '确认删除' },
  danger: { type: Boolean, default: true },
  busy: { type: Boolean, default: false },
})

const emit = defineEmits(['confirm', 'cancel'])
</script>

<template>
  <div class="overlay" @click.self="emit('cancel')" @keydown.esc="emit('cancel')">
    <section class="dialog dialog-sm" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title">
      <div class="panel-head">
        <AlertTriangle :size="18" :class="{ 'danger-icon': danger }" />
        <h2 id="confirm-title">{{ title }}</h2>
        <button class="icon-button" aria-label="关闭" @click="emit('cancel')"><X :size="19" /></button>
      </div>
      <div class="panel-body confirm-body">
        <p class="preserve">{{ message }}</p>
        <div class="confirm-actions">
          <button type="button" class="button secondary" :disabled="busy" @click="emit('cancel')">取消</button>
          <button type="button" class="button" :class="danger ? 'danger' : 'primary'" :disabled="busy" @click="emit('confirm')">
            {{ busy ? '处理中…' : confirmText }}
          </button>
        </div>
      </div>
    </section>
  </div>
</template>
