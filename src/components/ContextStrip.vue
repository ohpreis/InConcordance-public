<script setup>
import { computed } from 'vue'

const props = defineProps({
  project: {
    type: Object,
    default: null
  },
  library: {
    type: Object,
    default: null
  },
  llmLabel: {
    type: String,
    default: null
  },
  showLibrary: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['open-project', 'open-library', 'open-llm'])

const segments = computed(() => {
  const items = []
  items.push({
    id: 'project',
    label: props.project?.title || 'No project',
    title: props.project ? 'Open projects' : 'Choose a project',
    disabled: false
  })
  if (props.showLibrary) {
    items.push({
      id: 'library',
      label: props.library?.title || 'No library',
      title: props.library ? 'Change library run' : 'Choose a library run',
      disabled: !props.project
    })
  }
  items.push({
    id: 'llm',
    label: props.llmLabel ? `LLM: ${props.llmLabel}` : 'LLM not set',
    title: 'AI connection settings',
    disabled: false
  })
  return items
})

function handleClick(segment) {
  if (segment.id === 'project') emit('open-project')
  if (segment.id === 'library') emit('open-library')
  if (segment.id === 'llm') emit('open-llm')
}
</script>

<template>
  <nav class="context-strip" aria-label="Current workspace context">
    <template v-for="(segment, index) in segments" :key="segment.id">
      <span v-if="index > 0" class="context-strip-sep" aria-hidden="true">·</span>
      <button
        class="context-strip-segment"
        type="button"
        :title="segment.title"
        :disabled="segment.disabled"
        @click="handleClick(segment)"
      >
        {{ segment.label }}
      </button>
    </template>
  </nav>
</template>
