<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Check, Copy } from 'lucide-vue-next'
import {
  articleFromQuote,
  buildCitationText,
  CITATION_COPY_OPTIONS
} from '../citations'

const props = defineProps({
  article: {
    type: Object,
    default: null
  },
  quote: {
    type: Object,
    default: null
  },
  variant: {
    type: String,
    default: 'quote',
    validator: (value) => value === 'quote' || value === 'article'
  },
  menuKey: {
    type: String,
    required: true
  }
})

const menuOpen = ref(false)
const copiedOption = ref('')
const copyError = ref('')
const root = ref(null)

const resolvedArticle = computed(() => {
  if (props.article) return props.article
  if (props.quote) return articleFromQuote(props.quote)
  return null
})

const options = computed(() => CITATION_COPY_OPTIONS[props.variant] || [])

function closeMenu() {
  menuOpen.value = false
}

function toggleMenu() {
  menuOpen.value = !menuOpen.value
  copyError.value = ''
}

async function copyOption(optionId) {
  copyError.value = ''
  if (!resolvedArticle.value) {
    copyError.value = 'Missing source metadata'
    return
  }

  try {
    const text = buildCitationText(optionId, resolvedArticle.value, props.quote)
    await navigator.clipboard.writeText(text)
    copiedOption.value = optionId
    closeMenu()
    window.setTimeout(() => {
      if (copiedOption.value === optionId) {
        copiedOption.value = ''
      }
    }, 1600)
  } catch (err) {
    copyError.value = err.message || 'Could not copy to clipboard'
  }
}

function handleDocumentClick(event) {
  if (!menuOpen.value || !root.value) return
  if (!root.value.contains(event.target)) {
    closeMenu()
  }
}

onMounted(() => {
  document.addEventListener('click', handleDocumentClick)
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handleDocumentClick)
})
</script>

<template>
  <div
    ref="root"
    class="citation-copy"
    :class="{ 'is-open': menuOpen, 'has-copied': copiedOption }"
  >
    <button
      class="icon-button citation-copy-trigger"
      type="button"
      :title="copiedOption ? 'Copied' : 'Copy citation'"
      :aria-expanded="menuOpen"
      aria-haspopup="menu"
      @click.stop="toggleMenu"
    >
      <Check v-if="copiedOption" :size="16" />
      <Copy v-else :size="16" />
    </button>

    <div v-if="menuOpen" class="citation-copy-panel" role="menu">
      <p class="citation-copy-heading">Copy as</p>
      <button
        v-for="option in options"
        :key="`${menuKey}-${option.id}`"
        class="citation-copy-option"
        type="button"
        role="menuitem"
        @click.stop="copyOption(option.id)"
      >
        {{ option.label }}
      </button>
      <p v-if="copyError" class="citation-copy-error">{{ copyError }}</p>
    </div>
  </div>
</template>
