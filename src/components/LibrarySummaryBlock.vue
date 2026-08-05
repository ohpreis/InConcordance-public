<script setup>
import { computed } from 'vue'

const props = defineProps({
  library: {
    type: Object,
    required: true
  },
  compact: {
    type: Boolean,
    default: false
  }
})

const display = computed(() => props.library.summary_display || {})
const showStructured = computed(
  () => display.value.variant === 'structured' && (display.value.facts?.length || display.value.meta)
)
</script>

<template>
  <div class="library-summary-block" :class="{ compact }">
    <template v-if="showStructured">
      <p v-if="display.facts?.length" class="library-summary-facts">
        <span v-for="(fact, index) in display.facts" :key="fact">
          <span v-if="index > 0" class="library-summary-sep">·</span>
          {{ fact }}
        </span>
      </p>
      <p v-if="display.meta" class="library-summary-meta">{{ display.meta }}</p>
      <p v-if="display.prompt" class="library-summary-prompt">{{ display.prompt }}</p>
      <p v-for="(note, index) in display.notes || []" :key="index" class="library-summary-note">
        {{ note }}
      </p>
      <p v-if="display.fallback_text" class="library-summary-fallback">{{ display.fallback_text }}</p>
      <p v-if="display.warning" class="library-summary-warning">{{ display.warning }}</p>
    </template>
    <p v-else class="library-summary-fallback">{{ display.fallback_text || library.summary }}</p>
  </div>
</template>
