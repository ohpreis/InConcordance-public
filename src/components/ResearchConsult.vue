<script setup>
import { computed, onMounted, ref } from 'vue'
import { BookMarked, Check, Copy, ExternalLink, Pin, Send, Trash2 } from 'lucide-vue-next'
import { api } from '../api/client'
import {
  clearConsultSession,
  getConsultPins,
  getConsultSession,
  saveConsultPins,
  saveConsultSession
} from '../session'

const question = ref('')
const answer = ref(null)
const asking = ref(false)
const error = ref('')
const copied = ref(false)
const restoredSession = ref(false)
const pinnedConsults = ref([])
const showPinned = ref(true)

const examples = [
  'What was Chester A. Arthur\'s role as Collector of the Port of New York, and why was it politically significant in 1871?',
  'Summarize the constitutional process when a vice president assumes the presidency after an assassination.',
  'What secondary sources would help me understand newspaper coverage of the Garfield assassination in 1881?'
]

function loadPins() {
  pinnedConsults.value = getConsultPins()
}

function persistSession() {
  if (!question.value.trim() && !answer.value) return
  saveConsultSession({
    question: question.value.trim(),
    answer: answer.value,
    savedAt: new Date().toISOString()
  })
}

function restoreSession() {
  const session = getConsultSession()
  if (!session?.question && !session?.answer) return
  question.value = session.question || ''
  answer.value = session.answer || null
  restoredSession.value = Boolean(session.answer?.paragraphs?.length)
}

function answersMatch(left, right) {
  return JSON.stringify(left || null) === JSON.stringify(right || null)
}

const currentPin = computed(() => {
  const trimmed = question.value.trim()
  if (!trimmed || !answer.value?.paragraphs?.length) return null
  return (
    pinnedConsults.value.find(
      (pin) => pin.question === trimmed && answersMatch(pin.answer, answer.value)
    ) || null
  )
})

const isPinned = computed(() => Boolean(currentPin.value))

onMounted(() => {
  loadPins()
  restoreSession()
})

async function ask() {
  if (!question.value.trim() || asking.value) return
  asking.value = true
  error.value = ''
  answer.value = null
  restoredSession.value = false
  try {
    answer.value = await api.consultResearch({ question: question.value.trim() })
    persistSession()
  } catch (err) {
    error.value = err.message
  } finally {
    asking.value = false
  }
}

function clearResearch() {
  question.value = ''
  answer.value = null
  restoredSession.value = false
  error.value = ''
  clearConsultSession()
}

function useExample(text) {
  question.value = text
}

function formatCopyText(targetAnswer = answer.value) {
  if (!targetAnswer?.paragraphs?.length) return ''
  return targetAnswer.paragraphs
    .map((paragraph) => {
      const refs = (paragraph.references || [])
        .map((ref) => {
          if (ref.kind === 'link') return `${ref.label}: ${ref.url}`
          if (ref.url) return `${ref.citation || ref.label} (${ref.url})`
          return ref.citation || ref.label
        })
        .join('\n  - ')
      return refs ? `${paragraph.text}\nReferences:\n  - ${refs}` : paragraph.text
    })
    .join('\n\n')
}

async function copyAnswer() {
  const text = formatCopyText()
  if (!text) return
  await navigator.clipboard.writeText(text)
  copied.value = true
  window.setTimeout(() => {
    copied.value = false
  }, 1600)
}

function togglePin() {
  if (!question.value.trim() || !answer.value?.paragraphs?.length) return

  if (currentPin.value) {
    pinnedConsults.value = pinnedConsults.value.filter((pin) => pin.id !== currentPin.value.id)
  } else {
    pinnedConsults.value = [
      {
        id: crypto.randomUUID(),
        question: question.value.trim(),
        answer: answer.value,
        pinnedAt: new Date().toISOString()
      },
      ...pinnedConsults.value
    ]
  }
  saveConsultPins(pinnedConsults.value)
}

function unpinConsult(pinId) {
  pinnedConsults.value = pinnedConsults.value.filter((pin) => pin.id !== pinId)
  saveConsultPins(pinnedConsults.value)
}

function openPinned(pin) {
  question.value = pin.question
  answer.value = pin.answer
  restoredSession.value = false
  error.value = ''
  persistSession()
}

function formatPinnedDate(value) {
  if (!value) return ''
  return value.slice(0, 10)
}

function previewQuestion(text) {
  const cleaned = (text || '').trim()
  if (cleaned.length <= 120) return cleaned
  return `${cleaned.slice(0, 117)}…`
}
</script>

<template>
  <section class="panel consult-panel">
    <div class="panel-heading">
      <div>
        <p class="eyebrow">Consult</p>
        <h2>Ask your research LLM</h2>
        <p>
          Get short, readable answers with follow-up references — web links and book or chapter
          citations you can verify before you search the archive.
        </p>
      </div>
      <BookMarked :size="28" />
    </div>

    <p v-if="restoredSession" class="callout explore-disclaimer">
      Restored your last consult session. Clear it when you start a new research topic.
    </p>

    <p class="callout warning explore-disclaimer">
      Consult draws on your LLM's general knowledge (and Grok web search when available), not your
      downloaded library. Verify links and citations before publishing.
    </p>

    <div v-if="pinnedConsults.length" class="consult-pinned-section">
      <button
        class="consult-pinned-toggle"
        type="button"
        :aria-expanded="showPinned"
        @click="showPinned = !showPinned"
      >
        <Pin :size="16" />
        Pinned consults ({{ pinnedConsults.length }})
      </button>

      <div v-if="showPinned" class="consult-pinned-list">
        <article v-for="pin in pinnedConsults" :key="pin.id" class="consult-pinned-card card-inset">
          <div class="consult-pinned-card-body">
            <strong>{{ previewQuestion(pin.question) }}</strong>
            <small v-if="pin.pinnedAt" class="muted-note">Pinned {{ formatPinnedDate(pin.pinnedAt) }}</small>
          </div>
          <div class="consult-pinned-card-actions">
            <button class="button secondary small" type="button" @click="openPinned(pin)">
              Open
            </button>
            <button class="button secondary small" type="button" @click="unpinConsult(pin.id)">
              Unpin
            </button>
          </div>
        </article>
      </div>
    </div>

    <div class="explore-examples">
      <p class="muted-note">Try an example:</p>
      <div class="explore-example-list">
        <button
          v-for="item in examples"
          :key="item"
          class="button secondary small explore-example"
          type="button"
          @click="useExample(item)"
        >
          {{ item }}
        </button>
      </div>
    </div>

    <form class="ask-form explore-form" @submit.prevent="ask">
      <label class="explore-question">
        <span>Your research question</span>
        <textarea
          v-model="question"
          rows="4"
          placeholder="e.g. What books and archives should I read about Arthur's customs-house appointment?"
        />
      </label>
      <div class="explore-form-actions">
        <button class="button primary" type="submit" :disabled="asking || !question.trim()">
          <Send :size="16" />
          {{ asking ? 'Consulting…' : 'Consult' }}
        </button>
        <button
          v-if="question.trim() || answer"
          class="button secondary"
          type="button"
          :disabled="asking"
          @click="clearResearch"
        >
          <Trash2 :size="16" />
          Clear
        </button>
      </div>
    </form>

    <p v-if="error" class="form-error">{{ error }}</p>

    <div v-if="answer?.paragraphs?.length" class="consult-answer">
      <p v-if="answer.citation_notice" class="answer-mode-note">{{ answer.citation_notice }}</p>

      <article v-for="(paragraph, index) in answer.paragraphs" :key="index" class="consult-paragraph">
        <p class="consult-paragraph-text">{{ paragraph.text }}</p>
        <ul v-if="paragraph.references?.length" class="consult-references">
          <li v-for="(ref, refIndex) in paragraph.references" :key="refIndex">
            <a
              v-if="ref.kind === 'link'"
              class="consult-ref-link"
              :href="ref.url"
              target="_blank"
              rel="noopener noreferrer"
            >
              <ExternalLink :size="14" />
              {{ ref.label }}
            </a>
            <div v-else class="consult-ref-book">
              <strong>{{ ref.label }}</strong>
              <p v-if="ref.citation" class="consult-ref-citation">{{ ref.citation }}</p>
              <a
                v-if="ref.url"
                class="consult-ref-link secondary"
                :href="ref.url"
                target="_blank"
                rel="noopener noreferrer"
              >
                <ExternalLink :size="14" />
                View source
              </a>
            </div>
          </li>
        </ul>
      </article>

      <div class="explore-answer-actions">
        <button
          class="button secondary small"
          type="button"
          :title="isPinned ? 'Remove from pinned consults' : 'Pin this consult to revisit later'"
          @click="togglePin"
        >
          <Pin :size="14" />
          {{ isPinned ? 'Unpin' : 'Pin' }}
        </button>
        <button class="button secondary small" type="button" @click="copyAnswer">
          <Check v-if="copied" :size="14" />
          <Copy v-else :size="14" />
          {{ copied ? 'Copied' : 'Copy answer' }}
        </button>
      </div>
    </div>
  </section>
</template>
