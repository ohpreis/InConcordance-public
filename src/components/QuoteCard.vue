<script setup>
import { computed, ref } from 'vue'
import { Check, Eye, FileText, Pin, Pencil, RotateCcw, X } from 'lucide-vue-next'
import { api } from '../api/client'
import { verificationStatusLabel } from '../ocrHighlight'
import CitationCopyMenu from './CitationCopyMenu.vue'

const props = defineProps({
  quote: {
    type: Object,
    required: true
  },
  article: {
    type: Object,
    default: null
  },
  compact: {
    type: Boolean,
    default: false
  },
  active: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['updated', 'verify-in-source', 'open-article'])

const editing = ref(false)
const saving = ref(false)
const editQuote = ref('')
const editSpeaker = ref('')
const error = ref('')

const status = computed(() => props.quote.verification_status || 'suggested')
const statusLabel = computed(() => verificationStatusLabel(status.value))
const resolvedArticle = computed(() => props.article || props.quote)

function quoteMethodLabel(quote) {
  const method = quote.extraction_method || 'verbatim'
  if (method === 'reconstructed') return 'Reconstructed from OCR'
  if (method === 'curated') return 'Curated sample'
  if (method === 'verbatim') return 'Verbatim in OCR'
  return method
}

function startEdit() {
  editing.value = true
  editQuote.value = props.quote.quote
  editSpeaker.value = props.quote.speaker
  error.value = ''
}

function cancelEdit() {
  editing.value = false
  error.value = ''
}

async function saveEdit() {
  saving.value = true
  error.value = ''
  try {
    const updated = await api.updateQuote(props.quote.id, {
      quote: editQuote.value.trim(),
      speaker: editSpeaker.value.trim()
    })
    editing.value = false
    emit('updated', updated)
  } catch (err) {
    error.value = err.message
  } finally {
    saving.value = false
  }
}

async function setStatus(nextStatus) {
  saving.value = true
  error.value = ''
  try {
    const updated = await api.updateQuote(props.quote.id, {
      verification_status: nextStatus
    })
    emit('updated', updated)
  } catch (err) {
    error.value = err.message
  } finally {
    saving.value = false
  }
}

async function togglePin() {
  saving.value = true
  error.value = ''
  try {
    if (props.quote.pinned && props.quote.pin_id) {
      await api.deletePin(props.quote.pin_id)
      emit('updated', {
        ...props.quote,
        pinned: false,
        pin_id: null,
        pin_note: '',
        pin_tags: []
      })
      return
    }
    const pin = await api.createPin(props.quote.library_id, { quote_id: props.quote.id })
    emit('updated', pin.quote)
  } catch (err) {
    error.value = err.message
  } finally {
    saving.value = false
  }
}

function viewInSource() {
  emit('verify-in-source', props.quote)
}

function openArticle() {
  emit('open-article', props.quote)
}
</script>

<template>
  <article
    class="quote-card"
    :class="[
      status,
      {
        reconstructed: quote.extraction_method === 'reconstructed',
        compact,
        active,
        pinned: quote.pinned
      }
    ]"
  >
    <div class="quote-card-body">
      <div class="quote-card-badges">
        <span class="quote-badge">{{ quoteMethodLabel(quote) }}</span>
        <span class="quote-badge verification-badge" :class="status">{{ statusLabel }}</span>
      </div>

      <template v-if="editing">
        <label class="quote-edit-field">
          <span>Quote text</span>
          <textarea v-model="editQuote" rows="4" />
        </label>
        <label class="quote-edit-field">
          <span>Speaker</span>
          <input v-model="editSpeaker" type="text" />
        </label>
        <div class="quote-actions">
          <button class="button primary small" type="button" :disabled="saving" @click="saveEdit">
            Save edit
          </button>
          <button class="button secondary small" type="button" :disabled="saving" @click="cancelEdit">
            Cancel
          </button>
        </div>
      </template>

      <template v-else>
        <p class="quote-text">“{{ quote.quote }}”</p>
        <small class="quote-meta">
          {{ quote.speaker }}
          <template v-if="quote.newspaper"> · {{ quote.newspaper }}</template>
          <template v-if="quote.published_date"> · {{ quote.published_date }}</template>
        </small>
        <button
          v-if="!compact && quote.article_id"
          class="quote-article-link"
          type="button"
          @click="openArticle"
        >
          <FileText :size="13" />
          {{ quote.article_title || 'View article' }}
        </button>
        <small v-if="quote.is_edited && quote.original_quote" class="quote-provenance">
          Original suggestion: “{{ quote.original_quote }}”
        </small>
        <small v-if="quote.verification_note" class="quote-verify">{{ quote.verification_note }}</small>
      </template>

      <p v-if="error" class="quote-error">{{ error }}</p>

      <div v-if="!editing" class="quote-actions">
        <button
          class="button secondary small"
          type="button"
          :disabled="saving"
          :title="quote.pinned ? 'Remove from notebook' : 'Pin to research notebook'"
          @click="togglePin"
        >
          <Pin :size="14" />
          {{ quote.pinned ? 'Unpin' : 'Pin' }}
        </button>
        <button
          v-if="status !== 'verified'"
          class="button secondary small"
          type="button"
          :disabled="saving"
          title="Mark as verified against the source"
          @click="setStatus('verified')"
        >
          <Check :size="14" />
          Verify
        </button>
        <button
          v-if="status === 'verified' || status === 'edited'"
          class="button secondary small"
          type="button"
          :disabled="saving"
          title="Reset to suggested"
          @click="setStatus('suggested')"
        >
          <RotateCcw :size="14" />
          Undo
        </button>
        <button
          class="button secondary small"
          type="button"
          :disabled="saving"
          @click="startEdit"
        >
          <Pencil :size="14" />
          Edit
        </button>
        <button
          class="button secondary small"
          type="button"
          :disabled="saving"
          title="Open article OCR and highlight this passage"
          @click="viewInSource"
        >
          <Eye :size="14" />
          {{ compact ? 'OCR' : 'View in OCR' }}
        </button>
        <button
          v-if="status !== 'rejected'"
          class="button secondary small"
          type="button"
          :disabled="saving"
          title="Hide this quote from lists and Ask context"
          @click="setStatus('rejected')"
        >
          <X :size="14" />
          Reject
        </button>
        <button
          v-else
          class="button secondary small"
          type="button"
          :disabled="saving"
          @click="setStatus('suggested')"
        >
          <RotateCcw :size="14" />
          Restore
        </button>
      </div>
    </div>

    <CitationCopyMenu
      v-if="!editing"
      :article="resolvedArticle"
      :quote="quote"
      variant="quote"
      :menu-key="quote.id"
    />
  </article>
</template>
