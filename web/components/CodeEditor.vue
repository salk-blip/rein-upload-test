<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { EditorState, StateEffect, StateField } from '@codemirror/state'
import {
  Decoration, EditorView, drawSelection, highlightActiveLine, highlightActiveLineGutter,
  keymap, lineNumbers, placeholder as cmPlaceholder,
} from '@codemirror/view'
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands'
import { HighlightStyle, bracketMatching, indentUnit, syntaxHighlighting } from '@codemirror/language'
import { python } from '@codemirror/lang-python'
import { tags } from '@lezer/highlight'
import { Check, Copy } from 'lucide-vue-next'

const props = defineProps({
  modelValue: { type: String, default: '' },
  errorLine: { type: Number, default: null },
  readonly: { type: Boolean, default: false },
  placeholder: { type: String, default: '# 在此编写 Python 3 代码，按 Ctrl + Enter 快速提交评测' },
  minHeight: { type: Number, default: 280 },
})

const emit = defineEmits(['update:modelValue', 'submit'])
const host = ref(null)
const copied = ref(false)
let view = null
let suppressEmit = false

const setErrorLineEffect = StateEffect.define()
const errorLineField = StateField.define({
  create() {
    return Decoration.none
  },
  update(decorations, tr) {
    decorations = decorations.map(tr.changes)
    for (const effect of tr.effects) {
      if (effect.is(setErrorLineEffect)) {
        const lineNum = effect.value
        if (!lineNum || lineNum < 1 || lineNum > tr.state.doc.lines) {
          return Decoration.none
        }
        const line = tr.state.doc.line(lineNum)
        return Decoration.set([Decoration.line({ class: 'cm-error-line' }).range(line.from)])
      }
    }
    return decorations
  },
  provide: field => EditorView.decorations.from(field),
})

const navyHighlight = HighlightStyle.define([
  { tag: [tags.keyword, tags.controlKeyword, tags.operatorKeyword], color: '#d7b7ff', fontWeight: '600' },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName)], color: '#8ad4ff' },
  { tag: [tags.string, tags.special(tags.string)], color: '#8ee5c6' },
  { tag: [tags.number, tags.bool, tags.null], color: '#ffcb8b' },
  { tag: tags.comment, color: '#7892a8', fontStyle: 'italic' },
  { tag: [tags.operator, tags.punctuation], color: '#b4c9dc' },
  { tag: [tags.variableName, tags.propertyName], color: '#e6f0f8' },
  { tag: tags.definition(tags.variableName), color: '#a8e3ff' },
])

function buildTheme() {
  return EditorView.theme({
    '&': {
      backgroundColor: '#132437',
      color: '#e6f0f8',
      fontFamily: 'var(--mono)',
      fontSize: '14px',
      minHeight: `${props.minHeight}px`,
    },
    '.cm-scroller': {
      minHeight: `${props.minHeight}px`,
      maxHeight: '520px',
      overflow: 'auto',
      lineHeight: '1.7',
      fontFamily: 'var(--mono)',
    },
    '.cm-content': {
      padding: '14px 76px 14px 8px',
      caretColor: '#76e8ca',
    },
    '.cm-gutters': {
      backgroundColor: '#0f1e2e',
      color: '#6b859c',
      borderRight: '1px solid #243b52',
      userSelect: 'none',
    },
    '.cm-lineNumbers .cm-gutterElement': {
      padding: '0 10px 0 12px',
      minWidth: '38px',
    },
    '.cm-activeLine': {
      backgroundColor: '#1b314988',
    },
    '.cm-activeLineGutter': {
      backgroundColor: '#1b3149',
      color: '#b6d3e8',
    },
    '.cm-error-line': {
      backgroundColor: '#9f2c3f44',
      boxShadow: 'inset 3px 0 0 #ff6f85',
    },
    '&.cm-focused .cm-selectionBackground, ::selection': {
      backgroundColor: '#256b67aa',
    },
    '.cm-cursor': {
      borderLeftColor: '#76e8ca',
      borderLeftWidth: '2px',
    },
    '.cm-matchingBracket': {
      backgroundColor: '#235a58',
      color: '#e9fff8',
      outline: '1px solid #48a795',
    },
    '.cm-placeholder': {
      color: '#6b849b',
    },
  }, { dark: true })
}

function applyErrorLine(lineNum) {
  if (!view) return
  view.dispatch({ effects: setErrorLineEffect.of(lineNum || null) })
}

async function copyCode() {
  try {
    await navigator.clipboard.writeText(props.modelValue || '')
    copied.value = true
    setTimeout(() => { copied.value = false }, 1500)
  } catch {
    copied.value = false
  }
}

onMounted(() => {
  const extensions = [
    lineNumbers(),
    highlightActiveLineGutter(),
    highlightActiveLine(),
    drawSelection(),
    history(),
    bracketMatching(),
    indentUnit.of('    '),
    python(),
    syntaxHighlighting(navyHighlight),
    buildTheme(),
    errorLineField,
    cmPlaceholder(props.placeholder),
    EditorState.readOnly.of(props.readonly),
    EditorView.editable.of(!props.readonly),
    keymap.of([
      {
        key: 'Mod-Enter',
        run: () => {
          if (!props.readonly) emit('submit')
          return true
        },
      },
      indentWithTab,
      ...defaultKeymap,
      ...historyKeymap,
    ]),
    EditorView.updateListener.of(update => {
      if (update.docChanged && !suppressEmit) {
        const text = update.state.doc.toString()
        emit('update:modelValue', text.slice(0, 8000))
      }
    }),
  ]

  view = new EditorView({
    state: EditorState.create({ doc: props.modelValue || '', extensions }),
    parent: host.value,
  })
  if (props.errorLine) applyErrorLine(props.errorLine)
})

watch(() => props.modelValue, next => {
  if (!view) return
  const current = view.state.doc.toString()
  if (next === current) return
  suppressEmit = true
  view.dispatch({ changes: { from: 0, to: current.length, insert: next || '' } })
  suppressEmit = false
  if (props.errorLine) applyErrorLine(props.errorLine)
})

watch(() => props.errorLine, next => applyErrorLine(next))

onBeforeUnmount(() => {
  view?.destroy()
  view = null
})
</script>

<template>
  <div class="cm-shell" :class="{ readonly }">
    <div ref="host" class="cm-mount" aria-label="Python 代码编辑器"></div>
    <button
      type="button"
      class="cm-copy"
      :title="copied ? '已复制代码' : '复制代码'"
      :aria-label="copied ? '已复制代码' : '复制代码'"
      @click="copyCode"
    >
      <Check v-if="copied" :size="14" />
      <Copy v-else :size="14" />
      <span>{{ copied ? '已复制' : '复制' }}</span>
    </button>
  </div>
</template>
