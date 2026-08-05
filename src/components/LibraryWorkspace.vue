<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  ArrowLeft,
  BookOpen,
  CalendarDays,
  Copy,
  FileText,
  MessageSquare,
  NotebookPen,
  RefreshCw,
  Send,
  Sparkles,
  Tags,
  Trash2,
  UserRound
} from 'lucide-vue-next'
import { api } from '../api/client'
import { useLibraryJobPoll } from '../composables/useLibraryJobPoll'
import { libraryCanRerun, libraryIsEmptyComplete, libraryMaxResults, libraryUsesSampleData } from '../utils/libraryRun'
import ArticleViewer from './ArticleViewer.vue'
import QuoteCard from './QuoteCard.vue'
import ResearchNotebook from './ResearchNotebook.vue'
import AskAnswerPanel from './AskAnswerPanel.vue'
import LibraryResearchProgress from './LibraryResearchProgress.vue'
import LibraryCreate from './LibraryCreate.vue'
import LibrarySummaryBlock from './LibrarySummaryBlock.vue'
import ReviewWorkflowGuide from './ReviewWorkflowGuide.vue'

const props = defineProps({
  project: {
    type: Object,
    required: true
  },
  overview: {
    type: Object,
    required: true
  },
  activeTab: {
    type: String,
    default: 'insights'
  }
})

const emit = defineEmits([
  'new-library',
  'refresh',
  'update:activeTab',
  'back-to-libraries',
  'deleted',
  'switch-library'
])
const deleting = ref(false)
const rerunError = ref('')
const showEditRerunForm = ref(false)
const editRerunLibrary = ref(null)
const projectLibraries = ref([])
const librariesLoading = ref(false)
const { jobProgress, jobStep, activeLibraryId, running, watchLibrary, resumeWatching } =
  useLibraryJobPoll()

function setActiveTab(tab) {
  emit('update:activeTab', tab)
}

const reviewEyebrow = computed(() => (props.activeTab === 'ask' ? 'Step 5' : 'Step 4'))
const selectedArticleId = ref(props.overview.articles?.[0]?.id || null)
const selectedArticle = ref(null)
const articleLoading = ref(false)
const question = ref('')
const answer = ref(null)
const asking = ref(false)
const suggestingQuotes = ref(false)
const quoteMessage = ref('')
const showRejected = ref(false)
const highlightQuote = ref(null)
const localQuotes = ref([])
const notebookRef = ref(null)

watch(
  () => props.overview.quotes,
  (nextQuotes) => {
    localQuotes.value = [...(nextQuotes || [])]
  },
  { immediate: true }
)

const visibleQuotes = computed(() =>
  localQuotes.value.filter((quote) => showRejected.value || quote.verification_status !== 'rejected')
)

const verifiedQuoteCount = computed(
  () => localQuotes.value.filter((quote) => quote.verification_status === 'verified').length
)

const pinCount = computed(() => stats.value.pin_count ?? localQuotes.value.filter((quote) => quote.pinned).length)
const savedAnswerCount = computed(() => stats.value.saved_answer_count ?? 0)
const notebookCount = computed(() => pinCount.value + savedAnswerCount.value)

async function loadProjectLibraries() {
  librariesLoading.value = true
  try {
    projectLibraries.value = await api.listLibraries(props.project.id)
  } finally {
    librariesLoading.value = false
  }
}

onMounted(async () => {
  await loadProjectLibraries()
  if (library.value?.status === 'running') {
    try {
      await resumeWatching(library.value.id, {
        onComplete: () => emit('refresh'),
        onFailed: (err) => {
          rerunError.value = err.message
          emit('refresh')
        }
      })
    } catch (err) {
      rerunError.value = err.message
    }
  }
})

watch(
  () => props.project.id,
  () => {
    loadProjectLibraries()
  }
)

function handleLibraryPickerChange(event) {
  const libraryId = event.target.value
  if (libraryId && libraryId !== library.value.id) {
    emit('switch-library', libraryId)
  }
}

function goToNotebookTab() {
  setActiveTab('notebook')
}

function goToExport() {
  setActiveTab('notebook')
  window.setTimeout(() => {
    notebookRef.value?.scrollToExport?.()
  }, 50)
}

watch(
  () => props.activeTab,
  (tab) => {
    if (tab === 'insights' || tab === 'articles' || tab === 'ask' || tab === 'notebook') {
      if (tab === 'notebook') {
        notebookRef.value?.loadNotebook()
      }
      return
    }
    setActiveTab('insights')
  }
)

const library = computed(() => props.overview.library)
const isFailedLibrary = computed(() => library.value?.status === 'failed')
const isEmptyLibrary = computed(() => libraryIsEmptyComplete(library.value))
const canRerunLibrary = computed(() => libraryCanRerun(library.value))
const isRunningLibrary = computed(() => library.value?.status === 'running' || running.value)
const progressMaxResults = computed(() => libraryMaxResults(library.value))
const isSampleLibrary = computed(() => library.value?.mode === 'sample')
const modeLabel = computed(() => (isSampleLibrary.value ? 'Sample data' : 'Live LOC'))
const stats = computed(() => props.overview.stats)
const articles = computed(() => props.overview.articles || [])
const selectedArticleSummary = computed(() =>
  articles.value.find((article) => article.id === selectedArticleId.value)
)

async function openArticle(articleId) {
  selectedArticleId.value = articleId
  selectedArticle.value = null
  articleLoading.value = true
  try {
    selectedArticle.value = await api.getArticle(articleId)
  } finally {
    articleLoading.value = false
  }
}

async function ask() {
  if (!question.value.trim()) return
  asking.value = true
  answer.value = null
  try {
    answer.value = await api.askLibrary(library.value.id, { question: question.value })
  } finally {
    asking.value = false
  }
}

async function openEditRerunForm() {
  rerunError.value = ''
  let source = library.value
  if (!source?.prompt) {
    try {
      const overview = await api.getOverview(library.value.id)
      source = overview.library
    } catch (err) {
      rerunError.value = err.message
      return
    }
  }
  editRerunLibrary.value = source
  showEditRerunForm.value = true
}

function closeEditRerunForm() {
  showEditRerunForm.value = false
  editRerunLibrary.value = null
}

async function handleEditRerunCreated() {
  closeEditRerunForm()
  emit('refresh')
}

async function rerunRun() {
  const maxResults = progressMaxResults.value
  const label = library.value?.title || 'this library run'
  const confirmMessage = isEmptyLibrary.value
    ? `Rerun "${label}" with a broader prompt? It will fetch up to ${maxResults} articles and replace this empty run.`
    : `Rerun "${label}" with your current LLM settings? It will fetch up to ${maxResults} articles. Any partial results from the failed run will be cleared.`
  if (!window.confirm(confirmMessage)) {
    return
  }

  rerunError.value = ''
  try {
    const started = await api.rerunLibrary(library.value.id, { max_results: maxResults })
    await watchLibrary(library.value.id, {
      initialJob: started.job,
      onComplete: () => emit('refresh'),
      onFailed: (err) => {
        rerunError.value = err.message
        emit('refresh')
      }
    })
  } catch (err) {
    rerunError.value = err.message
    emit('refresh')
  }
}

async function deleteRun() {
  const label = library.value?.title || 'this library run'
  if (!window.confirm(`Delete "${label}"? This removes its articles, quotes, and files. This cannot be undone.`)) {
    return
  }
  deleting.value = true
  try {
    await api.deleteLibrary(library.value.id)
    emit('deleted', library.value.id)
  } catch (err) {
    window.alert(err.message)
  } finally {
    deleting.value = false
  }
}

async function suggestQuotablePassages() {
  suggestingQuotes.value = true
  quoteMessage.value = ''
  try {
    const result = await api.suggestQuotes(library.value.id)
    quoteMessage.value = `Updated ${result.quote_count} quotable passage(s) across ${result.articles_processed} article(s). Verification states were reset.`
    emit('refresh')
  } catch (err) {
    quoteMessage.value = err.message
  } finally {
    suggestingQuotes.value = false
  }
}

function handleQuoteUpdated(updated) {
  const index = localQuotes.value.findIndex((quote) => quote.id === updated.id)
  if (index >= 0) {
    localQuotes.value[index] = updated
  }
  if (selectedArticle.value?.quotes?.length) {
    selectedArticle.value = {
      ...selectedArticle.value,
      quotes: selectedArticle.value.quotes.map((quote) =>
        quote.id === updated.id ? { ...quote, ...updated } : quote
      )
    }
  }
  if (highlightQuote.value?.id === updated.id) {
    highlightQuote.value = updated
  }
}

async function handleOpenArticle(quote) {
  highlightQuote.value = null
  if (quote.article_id) {
    await openArticle(quote.article_id)
  }
}

async function handleVerifyInSource(quote) {
  highlightQuote.value = quote
  if (quote.article_id) {
    await openArticle(quote.article_id)
  }
}

function handleAnswerSaved() {
  notebookRef.value?.loadSavedAnswers()
  emit('refresh')
}

</script>

<template>
  <section class="workspace-grid">
    <div class="panel wide">
      <div class="workspace-header">
        <div>
          <p class="eyebrow">{{ reviewEyebrow }}</p>
          <p class="breadcrumb">Projects / {{ project.title }} / Libraries</p>
          <div v-if="projectLibraries.length > 1" class="library-picker-row">
            <label class="library-picker">
              <span>Library run</span>
              <select
                :value="library.id"
                :disabled="librariesLoading"
                @change="handleLibraryPickerChange"
              >
                <option v-for="item in projectLibraries" :key="item.id" :value="item.id">
                  {{ item.title }} · {{ item.status }}
                </option>
              </select>
            </label>
          </div>
          <h2>{{ library.title }}</h2>
          <p class="mode-badge" :class="{ sample: isSampleLibrary, live: !isSampleLibrary }">
            {{ modeLabel }}
          </p>
          <LibrarySummaryBlock :library="library" />
          <div v-if="canRerunLibrary && !running && !showEditRerunForm" class="callout warning failed-run-banner">
            <p v-if="isFailedLibrary">
              <strong>This run failed.</strong>
              {{ library.summary || 'Research did not complete.' }}
            </p>
            <p v-else-if="isEmptyLibrary">
              <strong>No articles found.</strong>
              {{ library.summary || 'The search may have been too narrow.' }}
              Try broadening dates, names, or terms, then rerun.
            </p>
            <div class="failed-run-actions">
              <button class="button primary" type="button" @click="rerunRun">
                <RefreshCw :size="16" />
                Rerun with current LLM
              </button>
              <button class="button secondary" type="button" @click="openEditRerunForm">
                Edit prompt & rerun
              </button>
            </div>
            <p v-if="rerunError" class="form-error">{{ rerunError }}</p>
          </div>
          <LibraryCreate
            v-if="showEditRerunForm && editRerunLibrary"
            :project="project"
            :existing-library="editRerunLibrary"
            :rerun-library-id="editRerunLibrary.id"
            embedded
            @created="handleEditRerunCreated"
            @cancel="closeEditRerunForm"
          />
          <LibraryResearchProgress
            v-if="isRunningLibrary"
            :running="running || library.status === 'running'"
            :job-progress="jobProgress"
            :job-step="jobStep"
            :library-title="library.title"
            :library-id="activeLibraryId || library.id"
            :max-results="progressMaxResults"
            :use-sample-data="libraryUsesSampleData(library)"
          />
          <p v-if="isSampleLibrary" class="sample-notice">
            This library used offline demo articles (Chester A. Arthur examples), not the Library of
            Congress. Start a <strong>new library run</strong> and leave “Use offline sample data”
            unchecked to fetch real newspapers from LOC.
          </p>
        </div>
        <div class="header-actions">
          <button class="icon-button" type="button" title="Refresh" @click="emit('refresh')">
            <RefreshCw :size="17" />
          </button>
          <button class="button secondary" type="button" @click="emit('back-to-libraries')">
            <ArrowLeft :size="16" />
            Libraries
          </button>
          <button class="button secondary" type="button" @click="emit('new-library')">
            New run
          </button>
          <button
            class="button danger"
            type="button"
            :disabled="deleting"
            title="Delete this library run"
            @click="deleteRun"
          >
            <Trash2 :size="16" />
            {{ deleting ? 'Deleting...' : 'Delete run' }}
          </button>
        </div>
      </div>

      <nav class="tabs" aria-label="Library tabs">
        <button :class="{ active: activeTab === 'insights' }" type="button" @click="setActiveTab('insights')">
          <Sparkles :size="16" /> Insights
        </button>
        <button :class="{ active: activeTab === 'articles' }" type="button" @click="setActiveTab('articles')">
          <FileText :size="16" /> Articles ({{ stats.article_count }})
        </button>
        <button :class="{ active: activeTab === 'notebook' }" type="button" @click="setActiveTab('notebook')">
          <NotebookPen :size="16" /> Notebook ({{ notebookCount }})
        </button>
        <button :class="{ active: activeTab === 'ask' }" type="button" @click="setActiveTab('ask')">
          <MessageSquare :size="16" /> Ask AI
        </button>
      </nav>

      <div v-if="activeTab === 'insights'" class="insight-layout">
        <ReviewWorkflowGuide
          :verified-count="verifiedQuoteCount"
          :notebook-count="notebookCount"
          compact
          @go-notebook="goToNotebookTab"
          @go-export="goToExport"
        />

        <section v-if="library.search_plan?.query_terms?.length" class="insight-plan callout">
          <p>
            <strong>Search focus:</strong>
            {{ library.search_plan.query_terms.join(', ') }}
            <template v-if="library.search_plan.date_start">
              · {{ library.search_plan.date_start }} – {{ library.search_plan.date_end }}
            </template>
          </p>
        </section>

        <div class="stat-grid">
          <article class="stat-box">
            <BookOpen :size="18" />
            <strong>{{ stats.article_count }}</strong>
            <span>Articles</span>
          </article>
          <article class="stat-box">
            <Copy :size="18" />
            <strong>{{ stats.quote_count }}</strong>
            <span>Quotes</span>
          </article>
          <article class="stat-box">
            <CalendarDays :size="18" />
            <strong>{{ stats.dates.length }}</strong>
            <span>Dates</span>
          </article>
        </div>

        <div class="two-column">
          <section>
            <div class="quotes-heading">
              <h3>Quotable passages</h3>
              <div class="quotes-heading-actions">
                <label v-if="localQuotes.some((quote) => quote.verification_status === 'rejected')" class="show-rejected">
                  <input v-model="showRejected" type="checkbox" />
                  Show rejected
                </label>
                <button
                  class="button secondary small"
                  type="button"
                  :disabled="suggestingQuotes || !articles.length"
                  @click="suggestQuotablePassages"
                >
                  <Sparkles :size="14" />
                  {{ suggestingQuotes ? 'Suggesting…' : 'Suggest passages' }}
                </button>
              </div>
            </div>
            <p class="muted-note quote-disclaimer">
              Passages are suggested from OCR using your configured LLM, then lightly cleaned. Verify
              against the original scan before citing.
              <template v-if="verifiedQuoteCount">
                {{ verifiedQuoteCount }} verified.
              </template>
            </p>
            <div class="quote-stack">
              <p v-if="!visibleQuotes.length && !suggestingQuotes" class="muted-note">
                No quotable passages yet. Run
                <strong>Suggest passages</strong>
                (requires LLM setup) or open articles to read raw OCR.
              </p>
              <p v-if="suggestingQuotes" class="muted-note">
                Analyzing article OCR for quotable sentences…
              </p>
              <QuoteCard
                v-for="quote in visibleQuotes"
                :key="quote.id"
                :quote="quote"
                :active="highlightQuote?.id === quote.id"
                @updated="handleQuoteUpdated"
                @verify-in-source="handleVerifyInSource"
                @open-article="handleOpenArticle"
              />
              <p v-if="quoteMessage" class="callout success">{{ quoteMessage }}</p>
            </div>
          </section>

          <section class="facet-panel">
            <h3>Research Facets</h3>
            <div class="facet-block">
              <span><UserRound :size="15" /> People</span>
              <p>{{ stats.people.join(', ') || 'No people detected in article text or search terms' }}</p>
            </div>
            <div class="facet-block">
              <span><CalendarDays :size="15" /> Dates</span>
              <p>{{ stats.dates.join(', ') || 'No dates extracted yet' }}</p>
            </div>
            <div class="facet-block">
              <span><Tags :size="15" /> Topics</span>
              <p>{{ stats.topics.join(', ') || 'No recurring topics detected in article text yet' }}</p>
            </div>
            <div class="facet-block">
              <span><FileText :size="15" /> Newspapers</span>
              <p>{{ stats.newspapers?.join(', ') || 'No newspapers listed' }}</p>
            </div>
          </section>
        </div>
      </div>

      <ResearchNotebook
        v-else-if="activeTab === 'notebook'"
        ref="notebookRef"
        :library-id="library.id"
        :project-folder="project.folder"
        :verified-count="verifiedQuoteCount"
        @quote-updated="handleQuoteUpdated"
        @open-article="handleOpenArticle"
        @verify-in-source="handleVerifyInSource"
      />

      <div v-else-if="activeTab === 'articles'" class="article-list">
        <button
          v-for="article in articles"
          :key="article.id"
          class="article-row"
          :class="{ active: article.id === selectedArticleId }"
          type="button"
          @click="openArticle(article.id)"
        >
          <span>
            <strong>{{ article.title }}</strong>
            <small>{{ article.newspaper }} · {{ article.published_date }} · {{ article.page_label }}</small>
          </span>
          <span class="score">{{ Math.round(article.relevance_score * 100) }}%</span>
        </button>
      </div>

      <div v-else class="ask-panel">
        <p class="muted-note ask-hint">
          Answers use your configured LLM over <strong>this library's articles and quotes</strong>
          (not general exploratory research — use the top <strong>Research</strong> step for that).
          Responses include numbered [n] markers and Chicago footnotes you can copy into your draft.
        </p>
        <form class="ask-form" @submit.prevent="ask">
          <input
            v-model="question"
            placeholder="e.g. List all people mentioned in these articles"
          />
          <button class="button primary" type="submit" :disabled="asking">
            <Send :size="16" />
            {{ asking ? 'Asking...' : 'Ask' }}
          </button>
        </form>
        <AskAnswerPanel
          v-if="answer"
          :answer="answer"
          :question="question"
          :library-id="library.id"
          @saved="handleAnswerSaved"
        />
      </div>
    </div>

    <ArticleViewer
      :article="selectedArticle || selectedArticleSummary"
      :loading="articleLoading"
      :highlight-quote="highlightQuote"
      @quote-updated="handleQuoteUpdated"
      @open="openArticle(selectedArticleId)"
    />
  </section>
</template>
