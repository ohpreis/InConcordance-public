<script setup>
import { ref } from 'vue'
import { Check, Copy, ExternalLink, Bookmark, Trash2 } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  item: {
    type: Object,
    required: true
  }
})

const emit = defineEmits(['updated', 'deleted'])

const copied = ref(false)
const saving = ref(false)
const deleting = ref(false)

async function copyWithCitations() {
  const text = props.item.copy_text || props.item.answer_text
  await navigator.clipboard.writeText(text)
  copied.value = true
  window.setTimeout(() => {
    copied.value = false
  }, 1600)
}

async function saveMeta() {
  saving.value = true
  try {
    const updated = await api.updateSavedAnswer(props.item.id, {
      note: props.item.note,
      tags: props.item.tagsText
        .split(',')
        .map((tag) => tag.trim())
        .filter(Boolean)
    })
    emit('updated', {
      ...updated,
      tagsText: (updated.tags || []).join(', ')
    })
  } finally {
    saving.value = false
  }
}

async function remove() {
  if (!window.confirm('Remove this saved answer from your notebook?')) return
  deleting.value = true
  try {
    await api.deleteSavedAnswer(props.item.id)
    emit('deleted', props.item.id)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <article class="saved-answer card-inset">
    <div class="saved-answer-header">
      <div>
        <p class="saved-answer-label"><Bookmark :size="14" /> Saved Ask answer</p>
        <h4 class="saved-answer-question">{{ item.question }}</h4>
      </div>
      <div class="saved-answer-actions">
        <button class="button secondary small" type="button" @click="copyWithCitations">
          <Check v-if="copied" :size="14" />
          <Copy v-else :size="14" />
          {{ copied ? 'Copied' : 'Copy' }}
        </button>
        <button
          class="icon-button"
          type="button"
          title="Delete saved answer"
          :disabled="deleting"
          @click="remove"
        >
          <Trash2 :size="15" />
        </button>
      </div>
    </div>

    <p class="answer-text">{{ item.answer_text }}</p>

    <p v-if="item.citation_notice" class="answer-citation-notice">{{ item.citation_notice }}</p>

    <ol v-if="item.sources?.length" class="answer-source-list compact">
      <li v-for="source in item.sources" :key="`${source.ref}-${source.article_id}`" class="answer-source-item">
        <div class="answer-source-header">
          <strong>[{{ source.ref }}]</strong>
          <a :href="source.source_url" target="_blank" rel="noreferrer">
            {{ source.newspaper }} · {{ source.published_date }}
            <ExternalLink :size="13" />
          </a>
        </div>
        <p class="answer-source-footnote">{{ source.chicago_footnote }}</p>
      </li>
    </ol>

    <div class="pin-meta-form">
      <label class="quote-edit-field">
        <span>Tags (comma-separated)</span>
        <input v-model="item.tagsText" type="text" placeholder="e.g. mood, assassination, synthesis" />
      </label>
      <label class="quote-edit-field">
        <span>Research note</span>
        <textarea v-model="item.note" rows="2" placeholder="How you plan to use this answer…" />
      </label>
      <button class="button secondary small" type="button" :disabled="saving" @click="saveMeta">
        {{ saving ? 'Saving…' : 'Save note' }}
      </button>
    </div>
  </article>
</template>
