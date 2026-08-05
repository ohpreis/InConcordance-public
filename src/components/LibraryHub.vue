<script setup>
import { computed, onMounted, ref } from 'vue'
import { ArrowLeft, BookOpen, FolderOpen, Loader2, Plus, RefreshCw, Trash2 } from 'lucide-vue-next'
import { api } from '../api/client'
import { useLibraryJobPoll } from '../composables/useLibraryJobPoll'
import { libraryCanRerun, libraryIsEmptyComplete, libraryMaxResults, libraryUsesSampleData } from '../utils/libraryRun'
import LibraryCreate from './LibraryCreate.vue'
import LibraryResearchProgress from './LibraryResearchProgress.vue'
import LibrarySummaryBlock from './LibrarySummaryBlock.vue'

const props = defineProps({
  project: {
    type: Object,
    required: true
  },
  createKey: {
    type: Number,
    default: 0
  },
  initialEditRerun: {
    type: Object,
    default: null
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

const emit = defineEmits(['created', 'open', 'back', 'deleted', 'edit-rerun-cleared', 'prompt-consumed'])
const libraries = ref([])
const loading = ref(true)
const error = ref('')
const showCreateForm = ref(false)
const deletingId = ref(null)
const rerunningId = ref(null)
const rerunLibraryTarget = ref(null)
const progressMeta = ref(null)

const {
  jobProgress,
  jobStep,
  activeLibraryId,
  running,
  watchLibrary,
  resumeWatching
} = useLibraryJobPoll()

const activeProgressMeta = computed(() => {
  if (progressMeta.value) {
    return progressMeta.value
  }
  const library = libraries.value.find((item) => item.id === activeLibraryId.value)
  if (!library) {
    return null
  }
  return {
    libraryTitle: library.title,
    maxResults: libraryMaxResults(library),
    useSampleData: libraryUsesSampleData(library)
  }
})

async function loadLibraries() {
  loading.value = true
  error.value = ''
  try {
    libraries.value = await api.listLibraries(props.project.id)
    if (!libraries.value.length) {
      showCreateForm.value = true
    }
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

async function attachJobWatcher(library) {
  progressMeta.value = {
    libraryTitle: library.title,
    maxResults: libraryMaxResults(library),
    useSampleData: libraryUsesSampleData(library)
  }
  activeLibraryId.value = library.id
  rerunningId.value = library.id

  await resumeWatching(library.id, {
    onComplete: async (libraryId) => {
      const overview = await api.getOverview(libraryId)
      progressMeta.value = null
      rerunningId.value = null
      await loadLibraries()
      emit('created', overview)
    },
    onFailed: (err) => {
      error.value = err.message
      progressMeta.value = null
      rerunningId.value = null
      loadLibraries()
    }
  })
}

onMounted(async () => {
  await loadLibraries()
  if (props.initialEditRerun?.id) {
    await openEditRerunForm(props.initialEditRerun)
    emit('edit-rerun-cleared')
  } else if (props.initialPrompt?.trim()) {
    showCreateForm.value = true
  }
  const inProgress = libraries.value.find((library) => library.status === 'running')
  if (inProgress) {
    try {
      await attachJobWatcher(inProgress)
    } catch (err) {
      error.value = err.message
    }
  }
})

function openLibrary(library) {
  if (library.status === 'running') return
  emit('open', library)
}

function handleCreated(overview) {
  closeCreateForm()
  progressMeta.value = null
  rerunningId.value = null
  emit('created', overview)
  loadLibraries()
}

function toggleCreateForm() {
  if (showCreateForm.value) {
    closeCreateForm()
    return
  }
  rerunLibraryTarget.value = null
  showCreateForm.value = true
}

async function cancelRun(library, event) {
  event?.stopPropagation()
  if (!window.confirm(`Cancel "${library.title || 'this run'}"?`)) return

  deletingId.value = library.id
  error.value = ''
  try {
    await api.cancelLibrary(library.id)
    await loadLibraries()
  } catch (err) {
    error.value = err.message
  } finally {
    deletingId.value = null
  }
}

function formatDate(value) {
  if (!value) return ''
  return value.slice(0, 10)
}

function statusLabel(library) {
  if (library.status === 'running') return 'In progress'
  if (library.status === 'failed' && library.summary?.startsWith('Interrupted')) {
    return 'Interrupted'
  }
  if (libraryIsEmptyComplete(library)) {
    return 'No results'
  }
  return library.status
}

function isInterrupted(library) {
  return library.status === 'failed' && library.summary?.startsWith('Interrupted')
}

function canRerun(library) {
  return libraryCanRerun(library)
}

function rerunConfirmMessage(library) {
  const label = library.title || 'this library run'
  const maxResults = libraryMaxResults(library)
  if (libraryIsEmptyComplete(library)) {
    return `Rerun "${label}" with a broader prompt? It will fetch up to ${maxResults} articles and replace this empty run.`
  }
  return `Rerun "${label}" with your current LLM settings? It will fetch up to ${maxResults} articles. Any partial results from the failed run will be cleared.`
}

function openRerunForm(library, event) {
  event?.stopPropagation()
  openEditRerunForm(library)
}

async function openEditRerunForm(library) {
  if (!library?.id) return

  let target = libraries.value.find((item) => item.id === library.id) || library
  if (!target.prompt) {
    error.value = ''
    try {
      const overview = await api.getOverview(library.id)
      target = { ...target, ...overview.library }
    } catch (err) {
      error.value = err.message
      return
    }
  }

  rerunLibraryTarget.value = target
  showCreateForm.value = true
}

function closeCreateForm() {
  showCreateForm.value = false
  rerunLibraryTarget.value = null
}

async function quickRerun(library, event) {
  event?.stopPropagation()
  const maxResults = libraryMaxResults(library)
  if (!window.confirm(rerunConfirmMessage(library))) {
    return
  }

  error.value = ''
  progressMeta.value = {
    libraryTitle: library.title,
    maxResults,
    useSampleData: libraryUsesSampleData(library)
  }
  rerunningId.value = library.id

  try {
    const started = await api.rerunLibrary(library.id, { max_results: maxResults })
    await watchLibrary(library.id, {
      initialJob: started.job,
      onComplete: async (libraryId) => {
        const overview = await api.getOverview(libraryId)
        progressMeta.value = null
        rerunningId.value = null
        await loadLibraries()
        emit('created', overview)
      },
      onFailed: (err) => {
        error.value = err.message
        progressMeta.value = null
        rerunningId.value = null
        loadLibraries()
      }
    })
  } catch (err) {
    error.value = err.message
    progressMeta.value = null
    rerunningId.value = null
    await loadLibraries()
  }
}

async function deleteLibrary(library, event) {
  event?.stopPropagation()
  const label = library.title || 'this library run'
  if (!window.confirm(`Delete "${label}"? This removes its articles, quotes, and files. This cannot be undone.`)) {
    return
  }

  deletingId.value = library.id
  error.value = ''
  try {
    await api.deleteLibrary(library.id)
    libraries.value = libraries.value.filter((item) => item.id !== library.id)
    emit('deleted', library.id)
    if (!libraries.value.length) {
      showCreateForm.value = true
    }
  } catch (err) {
    error.value = err.message
  } finally {
    deletingId.value = null
  }
}
</script>

<template>
  <section class="split-stage library-hub" :class="{ 'has-form': showCreateForm }">
    <div v-if="showCreateForm" class="library-form-panel">
      <LibraryCreate
        :key="`${project.id}-${createKey}-${rerunLibraryTarget?.id || 'new'}`"
        :project="project"
        :existing-library="rerunLibraryTarget"
        :rerun-library-id="rerunLibraryTarget?.id || null"
        :initial-prompt="initialPrompt"
        :initial-title="initialTitle"
        :initial-search-plan="initialSearchPlan"
        embedded
        @created="handleCreated"
        @cancel="closeCreateForm"
        @prompt-consumed="emit('prompt-consumed')"
      />
    </div>

    <section class="panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">Step 3</p>
          <h2>Libraries</h2>
          <p>{{ project.title }}</p>
        </div>
        <BookOpen :size="28" />
      </div>

      <div class="hub-toolbar">
        <button class="button secondary" type="button" @click="emit('back')">
          <ArrowLeft :size="16" />
          All projects
        </button>
        <button
          class="button primary"
          type="button"
          :disabled="running"
          @click="toggleCreateForm"
        >
          <Plus :size="16" />
          {{ showCreateForm ? 'Hide new library form' : 'New library run' }}
        </button>
      </div>

      <LibraryResearchProgress
        v-if="running && activeProgressMeta"
        :running="running"
        :job-progress="jobProgress"
        :job-step="jobStep"
        :library-title="activeProgressMeta.libraryTitle"
        :library-id="activeLibraryId"
        :max-results="activeProgressMeta.maxResults"
        :use-sample-data="activeProgressMeta.useSampleData"
      />

      <p v-if="loading" class="muted-note">Loading libraries...</p>
      <p v-else-if="error" class="form-error">{{ error }}</p>

      <div v-else-if="!libraries.length" class="empty-state">
        <p>No library runs yet. Create one below to search Chronicling America.</p>
      </div>

      <div
        v-for="library in libraries"
        :key="library.id"
        class="library-row-wrap"
        :class="{ 'is-empty': libraryIsEmptyComplete(library) }"
      >
        <button
          class="project-row library-row"
          :class="{ 'is-running': library.status === 'running' || rerunningId === library.id }"
          type="button"
          :disabled="library.status === 'running' || rerunningId === library.id"
          :title="
            library.status === 'running' || rerunningId === library.id
              ? 'Research in progress'
              : undefined
          "
          @click="openLibrary(library)"
        >
          <span>
            <strong>{{ library.title }}</strong>
            <small>
              {{ library.mode === 'live' ? 'Live LOC' : 'Sample' }}
              ·
              <span v-if="library.status === 'running' || rerunningId === library.id" class="status-running">
                <Loader2 class="spinner" :size="12" />
                {{ rerunningId === library.id ? 'Rerunning' : statusLabel(library) }}
              </span>
              <span v-else-if="isInterrupted(library)" class="status-interrupted">
                {{ statusLabel(library) }}
              </span>
              <span v-else-if="libraryIsEmptyComplete(library)" class="status-no-results">
                {{ statusLabel(library) }}
              </span>
              <span v-else-if="canRerun(library)" class="status-interrupted">
                {{ statusLabel(library) }}
              </span>
              <template v-else>{{ statusLabel(library) }}</template>
              <template v-if="library.created_at"> · {{ formatDate(library.created_at) }}</template>
            </small>
            <small v-if="library.summary || library.summary_display" class="library-summary">
              <LibrarySummaryBlock :library="library" compact />
            </small>
          </span>
          <FolderOpen :size="18" />
        </button>
        <div class="library-row-actions">
          <template v-if="canRerun(library)">
            <button
              class="button primary small library-action"
              type="button"
              title="Edit prompt and settings, then rerun"
              :disabled="running || deletingId === library.id"
              @click="openRerunForm(library, $event)"
            >
              Edit & rerun
            </button>
            <button
              class="button secondary small library-action"
              type="button"
              title="Rerun with current prompt and LLM"
              :disabled="running || deletingId === library.id"
              @click="quickRerun(library, $event)"
            >
              <Loader2 v-if="rerunningId === library.id" class="spinner" :size="14" />
              <RefreshCw v-else :size="14" />
              Quick rerun
            </button>
          </template>
          <button
            v-if="library.status === 'running'"
            class="button secondary small library-action"
            type="button"
            title="Cancel stuck run"
            :disabled="deletingId === library.id"
            @click="cancelRun(library, $event)"
          >
            Cancel
          </button>
          <button
            class="icon-button library-delete"
            type="button"
            :title="`Delete ${library.title}`"
            :disabled="deletingId === library.id || running"
            @click="deleteLibrary(library, $event)"
          >
            <Trash2 :size="16" />
          </button>
        </div>
      </div>
    </section>
  </section>
</template>
