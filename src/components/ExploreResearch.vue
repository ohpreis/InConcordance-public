<script setup>
import { onMounted, ref } from 'vue'
import { Check, Copy, FolderPlus, Lightbulb, RefreshCw, Search, Send, Trash2 } from 'lucide-vue-next'
import { api } from '../api/client'
import { clearExploreSession, getExploreSession, saveExploreSession } from '../session'

const emit = defineEmits(['use-prompt', 'go-projects'])

const question = ref('')
const answer = ref(null)
const asking = ref(false)
const regenerating = ref(false)
const error = ref('')
const copiedAnswer = ref(false)
const copiedPrompt = ref(false)
const restoredSession = ref(false)

const examples = [
  'I want newspaper articles from when Garfield was shot in July 1881 through Arthur\'s assumption of the presidency. What dates and search terms should I use?',
  'Can you find newspapers dated December 1871 relating to Chester A. Arthur becoming Collector of the Port of New York? What dates should I actually search?',
  'Before I search Chronicling America: what events surrounded Arthur\'s customs-house appointment in 1871?'
]

function persistSession() {
  if (!question.value.trim() && !answer.value) return
  saveExploreSession({
    question: question.value.trim(),
    answer: answer.value,
    savedAt: new Date().toISOString()
  })
}

function restoreSession() {
  const session = getExploreSession()
  if (!session?.question && !session?.answer) return
  question.value = session.question || ''
  answer.value = session.answer || null
  restoredSession.value = Boolean(session.answer)
}

onMounted(() => {
  restoreSession()
})

async function ask() {
  if (!question.value.trim() || asking.value) return
  asking.value = true
  error.value = ''
  answer.value = null
  restoredSession.value = false
  try {
    answer.value = await api.exploreResearch({ question: question.value.trim() })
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
  clearExploreSession()
}

function useExample(text) {
  question.value = text
}

async function copyText(text, which) {
  if (!text) return
  await navigator.clipboard.writeText(text)
  if (which === 'answer') {
    copiedAnswer.value = true
    window.setTimeout(() => {
      copiedAnswer.value = false
    }, 1600)
    return
  }
  copiedPrompt.value = true
  window.setTimeout(() => {
    copiedPrompt.value = false
  }, 1600)
}

function useLibraryPrompt() {
  if (!answer.value?.library_prompt) return
  emit('use-prompt', {
    prompt: answer.value.library_prompt,
    title: answer.value.suggested_title || '',
    searchPlan: answer.value.search_plan || null
  })
}

async function regeneratePrompt() {
  if (!answer.value?.answer || regenerating.value) return
  regenerating.value = true
  error.value = ''
  try {
    const result = await api.exploreLibraryPrompt({
      question: question.value.trim(),
      exploration: answer.value.answer
    })
    answer.value = {
      ...answer.value,
      library_prompt: result.library_prompt,
      suggested_title: result.suggested_title,
      search_preview: result.search_preview,
      search_plan: result.search_plan
    }
    persistSession()
  } catch (err) {
    error.value = err.message
  } finally {
    regenerating.value = false
  }
}
</script>

<template>
  <section class="panel explore-panel">
    <div class="panel-heading">
      <div>
        <p class="eyebrow">Step 1 · Explore</p>
        <h2>Research before the archive</h2>
        <p>
          Ask your configured LLM about dates, people, newspapers, and misconceptions — then use
          the distilled <strong>search terms</strong> below for your Chronicling America library run.
        </p>
      </div>
      <Lightbulb :size="28" />
    </div>

    <p v-if="restoredSession" class="callout explore-disclaimer">
      Restored your last explore session. Clear it when you start a new research topic.
    </p>

    <p class="callout warning explore-disclaimer">
      The exploratory notes are for reading and planning. The <strong>library search prompt</strong>
      is short search terms plus dates — the format that actually works in Chronicling America.
    </p>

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
          rows="5"
          placeholder="e.g. What dates and search terms should I use for Garfield's shooting and Arthur becoming president?"
        />
      </label>
      <div class="explore-form-actions">
        <button class="button primary" type="submit" :disabled="asking || !question.trim()">
          <Send :size="16" />
          {{ asking ? 'Exploring…' : 'Explore' }}
        </button>
        <button
          v-if="question.trim() || answer"
          class="button secondary"
          type="button"
          :disabled="asking"
          @click="clearResearch"
        >
          <Trash2 :size="16" />
          Clear research
        </button>
      </div>
    </form>

    <p v-if="error" class="form-error">{{ error }}</p>

    <div v-if="answer?.library_prompt" class="explore-library-prompt card-inset">
      <div class="explore-library-prompt-heading">
        <Search :size="18" />
        <div>
          <h3>Library search prompt</h3>
          <p v-if="answer.suggested_title" class="muted-note">
            Suggested run title: <strong>{{ answer.suggested_title }}</strong>
          </p>
        </div>
      </div>
      <p class="explore-library-prompt-text">{{ answer.library_prompt }}</p>
      <div v-if="answer.search_preview" class="explore-search-preview">
        <p class="muted-note">
          Chronicling America will search:
          <strong>{{ answer.search_preview.query_terms.join(', ') }}</strong>
          · {{ answer.search_preview.date_start }} – {{ answer.search_preview.date_end }}
        </p>
        <a
          class="button secondary small explore-loc-link"
          :href="answer.search_preview.loc_url"
          target="_blank"
          rel="noopener noreferrer"
        >
          Preview on loc.gov ↗
        </a>
      </div>
      <div class="explore-answer-actions">
        <button
          class="button primary small"
          type="button"
          @click="useLibraryPrompt"
        >
          <FolderPlus :size="14" />
          Use in library run
        </button>
        <button
          class="button secondary small"
          type="button"
          @click="copyText(answer.library_prompt, 'prompt')"
        >
          <Check v-if="copiedPrompt" :size="14" />
          <Copy v-else :size="14" />
          {{ copiedPrompt ? 'Copied' : 'Copy prompt' }}
        </button>
        <button
          class="button secondary small"
          type="button"
          :disabled="regenerating"
          @click="regeneratePrompt"
        >
          <RefreshCw :size="14" />
          {{ regenerating ? 'Refining…' : 'Regenerate prompt' }}
        </button>
      </div>
    </div>

    <div v-else-if="answer?.mode === 'llm'" class="explore-library-prompt card-inset">
      <p class="muted-note">
        Could not generate a library prompt automatically.
        <button class="link-button" type="button" :disabled="regenerating" @click="regeneratePrompt">
          Try again
        </button>
      </p>
    </div>

    <div v-if="answer" class="answer-box explore-answer">
      <p v-if="answer.citation_notice" class="answer-mode-note">
        {{ answer.citation_notice }}
      </p>
      <p class="explore-notes-label">Exploratory notes</p>
      <div class="explore-answer-text">{{ answer.answer }}</div>
      <div class="explore-answer-actions">
        <button class="button secondary small" type="button" @click="copyText(answer.answer, 'answer')">
          <Check v-if="copiedAnswer" :size="14" />
          <Copy v-else :size="14" />
          {{ copiedAnswer ? 'Copied' : 'Copy notes' }}
        </button>
        <button class="button secondary small" type="button" @click="emit('go-projects')">
          <FolderPlus :size="14" />
          Open projects
        </button>
      </div>
    </div>
  </section>
</template>
