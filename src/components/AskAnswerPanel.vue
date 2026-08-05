<script setup>
import { ref } from 'vue'
import { Check, Copy, ExternalLink, BookmarkPlus } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  answer: {
    type: Object,
    required: true
  },
  question: {
    type: String,
    required: true
  },
  libraryId: {
    type: String,
    required: true
  }
})

const emit = defineEmits(['saved'])

const copied = ref(false)
const saving = ref(false)
const saveMessage = ref('')
const saveError = ref('')

async function copyWithCitations() {
  const text = props.answer.copy_text || props.answer.answer
  await navigator.clipboard.writeText(text)
  copied.value = true
  window.setTimeout(() => {
    copied.value = false
  }, 1600)
}

async function saveAnswer() {
  saving.value = true
  saveMessage.value = ''
  saveError.value = ''
  try {
    await api.saveAnswer(props.libraryId, {
      question: props.question,
      answer_text: props.answer.answer,
      copy_text: props.answer.copy_text || props.answer.answer,
      sources: props.answer.sources || [],
      mode: props.answer.mode || 'llm',
      citation_notice: props.answer.citation_notice || null
    })
    saveMessage.value = 'Saved to Notebook.'
    emit('saved')
  } catch (err) {
    saveError.value = err.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="answer-box">
    <p v-if="answer.mode === 'fallback'" class="answer-mode-note">
      {{
        answer.citation_notice
          || 'LLM unavailable — showing keyword / pattern fallback with numbered Chicago footnotes below.'
      }}
    </p>
    <p v-else-if="answer.mode === 'llm'" class="answer-mode-note subtle">
      Answer includes inline [n] markers tied to numbered sources below.
    </p>

    <p class="answer-text">{{ answer.answer }}</p>

    <p v-if="answer.citation_notice && answer.mode !== 'fallback'" class="answer-citation-notice">
      {{ answer.citation_notice }}
    </p>

    <div v-if="answer.sources?.length" class="answer-sources">
      <div class="answer-sources-heading">
        <h4>Sources</h4>
        <div class="answer-source-buttons">
          <button class="button secondary small" type="button" :disabled="saving" @click="saveAnswer">
            <BookmarkPlus :size="14" />
            {{ saving ? 'Saving…' : 'Save to Notebook' }}
          </button>
          <button class="button secondary small" type="button" @click="copyWithCitations">
            <Check v-if="copied" :size="14" />
            <Copy v-else :size="14" />
            {{ copied ? 'Copied' : 'Copy with citations' }}
          </button>
        </div>
      </div>

      <ol class="answer-source-list">
        <li v-for="source in answer.sources" :key="`${source.ref}-${source.article_id}`" class="answer-source-item">
          <div class="answer-source-header">
            <strong>[{{ source.ref }}]</strong>
            <a :href="source.source_url" target="_blank" rel="noreferrer">
              {{ source.newspaper }} · {{ source.published_date }}
              <ExternalLink :size="13" />
            </a>
          </div>
          <p v-if="source.title" class="answer-source-title">{{ source.title }}</p>
          <p v-if="source.quote_excerpt" class="answer-source-quote">“{{ source.quote_excerpt }}”</p>
          <p class="answer-source-footnote">{{ source.chicago_footnote }}</p>
          <p v-if="source.verification_warning" class="answer-source-warning">
            {{ source.verification_warning }}
          </p>
        </li>
      </ol>
    </div>

    <div v-else class="answer-sources-heading">
      <button class="button secondary small" type="button" :disabled="saving" @click="saveAnswer">
        <BookmarkPlus :size="14" />
        {{ saving ? 'Saving…' : 'Save to Notebook' }}
      </button>
    </div>

    <p v-if="saveMessage" class="callout success">{{ saveMessage }}</p>
    <p v-if="saveError" class="quote-error">{{ saveError }}</p>
  </div>
</template>
