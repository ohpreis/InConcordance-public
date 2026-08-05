<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { CloudDownload, Loader2, Play } from 'lucide-vue-next'
import { api } from '../api/client'
import { useLibraryJobPoll } from '../composables/useLibraryJobPoll'
import { libraryMaxResults, libraryUsesSampleData } from '../utils/libraryRun'
import LibraryResearchProgress from './LibraryResearchProgress.vue'

const props = defineProps({
  project: {
    type: Object,
    required: true
  },
  existingLibrary: {
    type: Object,
    default: null
  },
  rerunLibraryId: {
    type: String,
    default: null
  },
  embedded: {
    type: Boolean,
    default: false
  },
  initialPrompt: {
    type: String,
    default: ''
  },
  initialTitle: {
    type: String,
    default: ''
  },
  initialSearchPlan: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['created', 'cancel', 'prompt-consumed'])
const error = ref('')
const searchPlan = ref(null)
const { jobProgress, jobStep, activeLibraryId, running, watchLibrary } = useLibraryJobPoll()

function emptyForm() {
  return {
    title: '',
    prompt: '',
    max_results: 25,
    live_fetch: true,
    use_sample_data: false
  }
}

const form = reactive(emptyForm())

const progressMeta = computed(() => ({
  libraryTitle: form.title.trim() || props.existingLibrary?.title || '',
  maxResults: Number(form.max_results) || 25,
  useSampleData: form.use_sample_data
}))

function applyExistingLibrary(library) {
  if (!library) {
    Object.assign(form, emptyForm())
    return
  }
  form.title = library.title || ''
  form.prompt = library.prompt || ''
  form.max_results = libraryMaxResults(library)
  form.live_fetch = library.mode === 'live'
  form.use_sample_data = libraryUsesSampleData(library)
}

watch(
  () => props.existingLibrary,
  (library) => applyExistingLibrary(library),
  { immediate: true }
)

watch(
  () => props.initialSearchPlan,
  (plan) => {
    if (!plan || props.existingLibrary) return
    searchPlan.value = plan
  },
  { immediate: true }
)

watch(
  () => props.initialPrompt,
  (prompt) => {
    if (!prompt?.trim() || props.existingLibrary) return
    form.prompt = prompt.trim()
    emit('prompt-consumed')
  },
  { immediate: true }
)

watch(
  () => props.initialTitle,
  (title) => {
    if (!title?.trim() || props.existingLibrary) return
    form.title = title.trim()
  },
  { immediate: true }
)

function formatError(err) {
  try {
    const parsed = JSON.parse(err.message)
    if (Array.isArray(parsed)) {
      return parsed.map((item) => item.msg || item).join(' ')
    }
  } catch {
    // not JSON
  }
  return err.message
}

async function runResearch() {
  error.value = ''

  const payload = {
    title: form.title.trim() || null,
    prompt: form.prompt.trim(),
    max_results: Number(form.max_results),
    live_fetch: !form.use_sample_data,
    search_plan: searchPlan.value || null
  }

  try {
    const started = props.rerunLibraryId
      ? await api.rerunLibrary(props.rerunLibraryId, payload)
      : await api.createLibrary(props.project.id, payload)
    const libraryId = props.rerunLibraryId || started.library_id

    await watchLibrary(libraryId, {
      initialJob: started.job,
      onComplete: async (completedLibraryId) => {
        const overview = await api.getOverview(completedLibraryId)
        emit('created', overview)
      },
      onFailed: (err) => {
        error.value = formatError(err)
      }
    })
  } catch (err) {
    error.value = formatError(err)
  }
}
</script>

<template>
  <section class="panel library-builder" :class="{ embedded: embedded, 'is-running': running }">
    <div class="panel-heading">
      <div>
        <p class="eyebrow">{{ embedded ? (rerunLibraryId ? 'Rerun' : 'New run') : 'Step 2' }}</p>
        <h2>{{ embedded ? (rerunLibraryId ? 'Rerun library research' : 'Run new library research') : 'Create a Library' }}</h2>
        <p v-if="!embedded">{{ project.title }}</p>
      </div>
      <CloudDownload :size="28" />
    </div>

    <form class="form-grid single" @submit.prevent="runResearch">
      <label>
        <span>Library Title</span>
        <input
          v-model="form.title"
          :disabled="running"
          placeholder="e.g. Nov 15 - Dec 5, 1871 (optional — generated from prompt if blank)"
        />
      </label>

      <label>
        <span>Research Prompt</span>
        <textarea
          v-model="form.prompt"
          rows="4"
          required
          :disabled="running"
          placeholder="e.g. Chester A. Arthur, Charles Guiteau, James A. Garfield · 1881-07-02 – 1881-09-20"
        />
      </label>
      <p v-if="searchPlan?.query_terms?.length" class="muted-note callout">
        Using search terms from Explore:
        <strong>{{ searchPlan.query_terms.join(', ') }}</strong>
      </p>

      <div class="inline-controls">
        <label>
          <span>Data Source</span>
          <select disabled>
            <option>Library of Congress / Chronicling America</option>
          </select>
        </label>
        <label>
          <span>Max Results</span>
          <input v-model="form.max_results" type="number" min="1" max="250" :disabled="running" />
        </label>
      </div>

      <label class="toggle-row">
        <input v-model="form.use_sample_data" type="checkbox" :disabled="running" />
        <span>
          <strong>Use offline sample data instead of LOC</strong>
          <small>
            Leave unchecked to search Chronicling America from your prompt (default). Sample mode
            inserts demo Chester A. Arthur articles for quick UI testing without network access.
          </small>
        </span>
      </label>

      <p v-if="rerunLibraryId && !running" class="live-hint callout">
        Edit the prompt, title, or max results below, then click <strong>Rerun Research</strong>.
        Updated settings replace the previous run.
      </p>

      <p v-if="!form.use_sample_data && !running" class="live-hint callout warning">
        This run will call the Library of Congress API and may take several minutes for
        {{ form.max_results }} results (~3s between requests). You can leave this view open; progress
        updates automatically.
      </p>

      <div class="action-row">
        <button
          v-if="rerunLibraryId && !running"
          class="button secondary"
          type="button"
          @click="emit('cancel')"
        >
          Cancel
        </button>
        <button class="button primary" type="submit" :disabled="running">
          <Loader2 v-if="running" class="spinner" :size="16" />
          <Play v-else :size="16" />
          {{ running ? 'Research in progress…' : rerunLibraryId ? 'Rerun Research' : 'Run Research' }}
        </button>
      </div>
    </form>

    <LibraryResearchProgress
      :running="running"
      :job-progress="jobProgress"
      :job-step="jobStep"
      :library-title="progressMeta.libraryTitle"
      :library-id="activeLibraryId"
      :max-results="progressMeta.maxResults"
      :use-sample-data="progressMeta.useSampleData"
    />

    <p v-if="error" class="form-error">{{ error }}</p>
  </section>
</template>
