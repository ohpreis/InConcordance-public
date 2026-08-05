<script setup>
import { computed, ref, watch } from 'vue'
import { Download, MessageSquare, NotebookPen } from 'lucide-vue-next'
import { api } from '../api/client'
import QuoteCard from './QuoteCard.vue'
import SavedAnswerCard from './SavedAnswerCard.vue'
import ReviewWorkflowGuide from './ReviewWorkflowGuide.vue'

const props = defineProps({
  libraryId: {
    type: String,
    required: true
  },
  projectFolder: {
    type: String,
    default: ''
  },
  verifiedCount: {
    type: Number,
    default: 0
  }
})

const emit = defineEmits(['quote-updated', 'open-article', 'verify-in-source'])

const pins = ref([])
const savedAnswers = ref([])
const loading = ref(false)
const savingPinId = ref('')
const exportVerifiedOnly = ref(true)
const exportPinsOnly = ref(false)
const exporting = ref(false)
const exportMessage = ref('')
const exportError = ref('')

const pinCount = computed(() => pins.value.length)
const savedAnswerCount = computed(() => savedAnswers.value.length)
const notebookCount = computed(() => pinCount.value + savedAnswerCount.value)

async function loadPins() {
  const rows = await api.listPins(props.libraryId)
  pins.value = rows.map((pin) => ({
    ...pin,
    tagsText: (pin.tags || []).join(', ')
  }))
}

async function loadSavedAnswers() {
  const rows = await api.listSavedAnswers(props.libraryId)
  savedAnswers.value = rows.map((item) => ({
    ...item,
    tagsText: (item.tags || []).join(', ')
  }))
}

async function loadNotebook() {
  loading.value = true
  try {
    await Promise.all([loadPins(), loadSavedAnswers()])
  } finally {
    loading.value = false
  }
}

watch(
  () => props.libraryId,
  () => {
    loadNotebook()
  },
  { immediate: true }
)

function handleQuoteUpdated(updated) {
  emit('quote-updated', updated)
  if (updated.pinned) {
    const index = pins.value.findIndex((pin) => pin.quote_id === updated.id)
    if (index >= 0) {
      pins.value[index] = {
        ...pins.value[index],
        quote: updated,
        note: updated.pin_note ?? pins.value[index].note,
        tags: updated.pin_tags ?? pins.value[index].tags
      }
    } else {
      loadPins()
    }
  } else {
    pins.value = pins.value.filter((pin) => pin.quote_id !== updated.id)
  }
}

function handleSavedAnswerUpdated(updated) {
  const index = savedAnswers.value.findIndex((item) => item.id === updated.id)
  if (index >= 0) {
    savedAnswers.value[index] = updated
  }
}

function handleSavedAnswerDeleted(answerId) {
  savedAnswers.value = savedAnswers.value.filter((item) => item.id !== answerId)
}

async function savePinMeta(pin) {
  savingPinId.value = pin.id
  try {
    const updated = await api.updatePin(pin.id, {
      note: pin.note,
      tags: pin.tagsText
        .split(',')
        .map((tag) => tag.trim())
        .filter(Boolean)
    })
    const index = pins.value.findIndex((item) => item.id === pin.id)
    if (index >= 0) {
      pins.value[index] = {
        ...updated,
        tagsText: (updated.tags || []).join(', ')
      }
    }
    emit('quote-updated', updated.quote)
  } finally {
    savingPinId.value = ''
  }
}

async function exportResearch() {
  exporting.value = true
  exportMessage.value = ''
  exportError.value = ''
  try {
    const result = await api.exportLibrary(props.libraryId, {
      verified_only: exportVerifiedOnly.value,
      pins_only: exportPinsOnly.value
    })
    exportMessage.value = `Exported ${result.quote_count} quote(s) and ${result.saved_answer_count} saved answer(s) to ${result.markdown_path}`
  } catch (err) {
    exportError.value = err.message
  } finally {
    exporting.value = false
  }
}

function scrollToExport() {
  document.getElementById('notebook-export-block')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

defineExpose({
  loadPins,
  loadSavedAnswers,
  loadNotebook,
  scrollToExport,
  pinCount,
  savedAnswerCount,
  notebookCount
})
</script>

<template>
  <section class="notebook-panel">
    <ReviewWorkflowGuide
      :verified-count="verifiedCount"
      :notebook-count="notebookCount"
      @go-notebook="() => {}"
      @go-export="scrollToExport"
    />

    <div id="notebook-export-block" class="notebook-export card-inset">
      <div class="notebook-section-heading">
        <Download :size="18" />
        <h3>Export research packet</h3>
      </div>
      <p class="muted-note">
        Writes Markdown and JSON to
        <code>{{ projectFolder ? `${projectFolder}/exports/` : 'project/exports/' }}</code>
        including pinned quotes and saved Ask answers.
      </p>
      <div class="export-options">
        <label class="export-option">
          <input v-model="exportVerifiedOnly" type="checkbox" />
          Verified quotes only
        </label>
        <label class="export-option">
          <input v-model="exportPinsOnly" type="checkbox" />
          Pinned quotes only
        </label>
      </div>
      <button class="button primary" type="button" :disabled="exporting" @click="exportResearch">
        <Download :size="16" />
        {{ exporting ? 'Exporting…' : 'Export citations' }}
      </button>
      <p v-if="exportMessage" class="callout success">{{ exportMessage }}</p>
      <p v-if="exportError" class="quote-error">{{ exportError }}</p>
      <p v-if="!exportMessage && !notebookCount" class="muted-note notebook-empty-hint">
        Pin verified quotes from <strong>Insights</strong> or save answers from <strong>Ask AI</strong>
        before exporting.
      </p>
    </div>

    <div class="notebook-pins">
      <div class="notebook-section-heading">
        <MessageSquare :size="18" />
        <h3>Saved Ask answers ({{ savedAnswerCount }})</h3>
      </div>
      <p class="muted-note">
        Save synthesized answers from the Ask AI tab to collect them here with notes and tags.
      </p>

      <p v-if="loading" class="muted-note">Loading notebook…</p>
      <div v-else-if="!savedAnswers.length" class="notebook-empty card-inset">
        <p><strong>No saved Ask answers yet.</strong></p>
        <p class="muted-note">
          Open the <strong>Ask AI</strong> tab, run a grounded question, then click
          <strong>Save to Notebook</strong>.
        </p>
      </div>

      <SavedAnswerCard
        v-for="item in savedAnswers"
        :key="item.id"
        :item="item"
        @updated="handleSavedAnswerUpdated"
        @deleted="handleSavedAnswerDeleted"
      />
    </div>

    <div class="notebook-pins">
      <div class="notebook-section-heading">
        <NotebookPen :size="18" />
        <h3>Pinned passages ({{ pinCount }})</h3>
      </div>
      <p class="muted-note">
        Pin quotes from the Insights tab to collect passages, notes, and tags for export.
      </p>

      <div v-if="!loading && !pins.length" class="notebook-empty card-inset">
        <p><strong>No pinned quotes yet.</strong></p>
        <p class="muted-note">
          On <strong>Insights</strong>, verify a passage against the scan, then pin it from the quote
          card. Pinned quotes appear here with notes and tags for export.
        </p>
      </div>

      <article v-for="pin in pins" :key="pin.id" class="notebook-pin card-inset">
        <QuoteCard
          :quote="pin.quote"
          compact
          @updated="handleQuoteUpdated"
          @open-article="emit('open-article', $event)"
          @verify-in-source="emit('verify-in-source', $event)"
        />
        <div class="pin-meta-form">
          <label class="quote-edit-field">
            <span>Tags (comma-separated)</span>
            <input
              v-model="pin.tagsText"
              type="text"
              placeholder="e.g. funeral, grief, proclamation"
            />
          </label>
          <label class="quote-edit-field">
            <span>Research note</span>
            <textarea v-model="pin.note" rows="3" placeholder="Why this quote matters…" />
          </label>
          <button
            class="button secondary small"
            type="button"
            :disabled="savingPinId === pin.id"
            @click="savePinMeta(pin)"
          >
            {{ savingPinId === pin.id ? 'Saving…' : 'Save note' }}
          </button>
        </div>
      </article>
    </div>
  </section>
</template>
