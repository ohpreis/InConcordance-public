<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  BookMarked,
  Database,
  FileQuestion,
  FolderPlus,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PlugZap,
  Search,
  Sparkles,
  Sun
} from 'lucide-vue-next'
import { api } from './api/client'
import { getStoredTheme, setTheme } from './theme'
import ExploreResearch from './components/ExploreResearch.vue'
import ResearchConsult from './components/ResearchConsult.vue'
import HowItWorks from './components/HowItWorks.vue'
import LlmSetup from './components/LlmSetup.vue'
import ProjectCreate from './components/ProjectCreate.vue'
import LibraryHub from './components/LibraryHub.vue'
import LibraryWorkspace from './components/LibraryWorkspace.vue'
import ContextStrip from './components/ContextStrip.vue'
import {
  clearLastLibraryId,
  clearSession,
  getLastLibraryId,
  getLastProjectId,
  getLastWorkspaceTab,
  setLastLibraryId,
  setLastProjectId,
  setLastWorkspaceTab
} from './session'

const loading = ref(true)
const error = ref('')
const connections = ref([])
const projects = ref([])
const archivedProjects = ref([])
const selectedProject = ref(null)
const currentOverview = ref(null)
const view = ref('setup')
const previousView = ref('projects')
const workspaceTab = ref('insights')
const libraryCreateKey = ref(0)
const libraryDraft = ref(null)
const pendingLibraryPrompt = ref('')
const pendingLibraryTitle = ref('')
const pendingLibrarySearchPlan = ref(null)
const editRerunLibrary = ref(null)
const showInstructions = ref(readInstructionPreference())
const theme = ref(getStoredTheme())

const activeConnection = computed(() => connections.value.find((item) => item.is_active) || null)
const llmConfigured = computed(() => connections.value.some((item) => item.is_active))

const providerLabels = {
  self_hosted: 'Self-hosted',
  openai_compatible: 'OpenAI-compatible',
  grok: 'Grok',
  gemini: 'Gemini'
}

const activeLlmLabel = computed(() => {
  const provider = activeConnection.value?.provider
  return provider ? providerLabels[provider] || provider : null
})

const workflowStep = computed(() => {
  if (view.value === 'explore') return 1
  if (view.value === 'consult') return 2
  if (view.value === 'projects') return 3
  if (view.value === 'library') return 4
  if (view.value === 'workspace') return workspaceTab.value === 'ask' ? 6 : 5
  return 0
})

const canGoToExplore = computed(() => llmConfigured.value)
const canGoToConsult = computed(() => llmConfigured.value)

function goToExplore() {
  if (!canGoToExplore.value) {
    goToLlmSetup()
    return
  }
  view.value = 'explore'
}

function goToConsult() {
  if (!canGoToConsult.value) {
    goToLlmSetup()
    return
  }
  view.value = 'consult'
}

const canGoToProjects = computed(() => llmConfigured.value)

function goToProjects() {
  if (!canGoToProjects.value) return
  view.value = 'projects'
}

async function openLibraryById(libraryId, { tab = 'insights' } = {}) {
  if (!libraryId) return false
  loading.value = true
  error.value = ''
  try {
    currentOverview.value = await api.getOverview(libraryId)
    setLastLibraryId(libraryId)
    workspaceTab.value = tab
    setLastWorkspaceTab(tab)
    view.value = 'workspace'
    return true
  } catch (err) {
    error.value = err.message
    clearLastLibraryId()
    return false
  } finally {
    loading.value = false
  }
}

async function openLibraryForProject({ tab = 'insights' } = {}) {
  if (!selectedProject.value) return false

  if (currentOverview.value?.library?.id) {
    workspaceTab.value = tab
    setLastWorkspaceTab(tab)
    view.value = 'workspace'
    return true
  }

  try {
    const libraries = await api.listLibraries(selectedProject.value.id)
    if (!libraries.length) {
      openLibraryHub()
      return false
    }
    const lastId = getLastLibraryId()
    const target = libraries.find((library) => library.id === lastId) || libraries[0]
    return openLibraryById(target.id, { tab })
  } catch (err) {
    error.value = err.message
    return false
  }
}

async function ensureWorkspaceReady(tab = 'insights') {
  if (!llmConfigured.value) {
    goToLlmSetup()
    return false
  }
  if (!selectedProject.value) {
    view.value = 'projects'
    return false
  }
  return openLibraryForProject({ tab })
}

async function goToReview() {
  if (!(await ensureWorkspaceReady('insights'))) return
}

function handleExploreUsePrompt({ prompt, title = '', searchPlan = null }) {
  pendingLibraryPrompt.value = prompt
  pendingLibraryTitle.value = title
  pendingLibrarySearchPlan.value = searchPlan
  if (selectedProject.value) {
    openLibraryHub()
    return
  }
  view.value = 'projects'
}

function handleExploreGoProjects() {
  view.value = 'projects'
}

watch(workspaceTab, (tab) => {
  if (view.value === 'workspace') {
    setLastWorkspaceTab(tab)
  }
})

onMounted(async () => {
  await bootstrap()
})

async function loadProjects() {
  const [activeRows, archivedRows] = await Promise.all([
    api.listProjects(),
    api.listArchivedProjects()
  ])
  projects.value = activeRows
  archivedProjects.value = archivedRows
}

async function bootstrap() {
  loading.value = true
  error.value = ''
  try {
    const [connectionRows] = await Promise.all([api.listConnections(), loadProjects()])
    connections.value = connectionRows

    if (!llmConfigured.value) {
      view.value = 'setup'
      return
    }

    const lastProjectId = getLastProjectId()
    const lastProject = projects.value.find((project) => project.id === lastProjectId)
    if (lastProjectId && !lastProject) {
      clearSession()
    }
    if (lastProject) {
      selectedProject.value = lastProject
      const lastLibraryId = getLastLibraryId()
      if (lastLibraryId) {
        const restored = await openLibraryById(lastLibraryId, { tab: getLastWorkspaceTab() })
        if (restored) return
      }
      view.value = 'library'
      return
    }

    view.value = 'explore'
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

function clearProjectWorkspaceState() {
  selectedProject.value = null
  currentOverview.value = null
  libraryDraft.value = null
  clearSession()
  view.value = 'projects'
}

function goToLlmSetup() {
  if (view.value !== 'setup') {
    previousView.value = view.value
  }
  view.value = 'setup'
}

function leaveLlmSetup() {
  if (previousView.value && previousView.value !== 'setup') {
    view.value = previousView.value
    return
  }
  view.value = llmConfigured.value ? 'explore' : 'setup'
}

async function handleConnectionSaved({ leave = false } = {}) {
  connections.value = await api.listConnections()
  if (leave) {
    leaveLlmSetup()
  }
}

function openLibraryHub() {
  libraryDraft.value = null
  libraryCreateKey.value += 1
  view.value = 'library'
}

function handleEditRerun(library) {
  editRerunLibrary.value = library
  libraryCreateKey.value += 1
  view.value = 'library'
}

function clearEditRerun() {
  editRerunLibrary.value = null
}

async function handleLibraryOpen(library) {
  await openLibraryById(library.id, { tab: 'insights' })
}

async function handleProjectCreated(project) {
  selectedProject.value = project
  setLastProjectId(project.id)
  currentOverview.value = null
  clearLastLibraryId()
  projects.value = [project, ...projects.value.filter((item) => item.id !== project.id)]
  openLibraryHub()
}

function handleProjectSelected(project) {
  selectedProject.value = project
  setLastProjectId(project.id)
  currentOverview.value = null
  clearLastLibraryId()
  openLibraryHub()
}

function handleNewLibrary() {
  currentOverview.value = null
  openLibraryHub()
}

function handleBackToProjects() {
  selectedProject.value = null
  currentOverview.value = null
  clearLastLibraryId()
  view.value = 'projects'
}

function handleProjectDeleted(projectId) {
  projects.value = projects.value.filter((item) => item.id !== projectId)
  archivedProjects.value = archivedProjects.value.filter((item) => item.id !== projectId)
  if (selectedProject.value?.id === projectId) {
    clearProjectWorkspaceState()
  } else if (getLastProjectId() === projectId) {
    clearSession()
  }
}

function handleProjectArchived(project) {
  projects.value = projects.value.filter((item) => item.id !== project.id)
  archivedProjects.value = [project, ...archivedProjects.value.filter((item) => item.id !== project.id)]
  if (selectedProject.value?.id === project.id) {
    clearProjectWorkspaceState()
  } else if (getLastProjectId() === project.id) {
    clearSession()
  }
}

function handleProjectUnarchived(project) {
  archivedProjects.value = archivedProjects.value.filter((item) => item.id !== project.id)
  projects.value = [project, ...projects.value.filter((item) => item.id !== project.id)]
}

function handleLibraryDeleted(libraryId) {
  if (currentOverview.value?.library?.id === libraryId) {
    currentOverview.value = null
  }
  if (getLastLibraryId() === libraryId) {
    clearLastLibraryId()
  }
  openLibraryHub()
}

function handleResearchReset() {
  projects.value = []
  archivedProjects.value = []
  selectedProject.value = null
  currentOverview.value = null
  libraryDraft.value = null
  clearSession()
  view.value = 'projects'
}

function handleLibraryCreated(overview) {
  currentOverview.value = overview
  libraryDraft.value = null
  setLastLibraryId(overview.library.id)
  workspaceTab.value = 'insights'
  setLastWorkspaceTab('insights')
  view.value = 'workspace'
}

async function handleSwitchLibrary(libraryId) {
  await openLibraryById(libraryId, { tab: workspaceTab.value })
}

async function refreshOverview() {
  if (!currentOverview.value?.library?.id) return
  currentOverview.value = await api.getOverview(currentOverview.value.library.id)
}

function readInstructionPreference() {
  if (typeof window === 'undefined') return true
  return window.localStorage.getItem('research-tool:show-instructions') !== 'false'
}

function toggleInstructions() {
  showInstructions.value = !showInstructions.value
  window.localStorage.setItem('research-tool:show-instructions', String(showInstructions.value))
}

function toggleTheme() {
  theme.value = setTheme(theme.value === 'dark' ? 'light' : 'dark')
}
</script>

<template>
  <div class="app-shell" :class="{ 'instructions-hidden': !showInstructions }">
    <HowItWorks
      v-if="showInstructions"
      :active-step="workflowStep"
      :llm-configured="llmConfigured"
    />

    <main class="main-stage">
      <header class="topbar">
        <div>
          <p class="eyebrow">Research AI</p>
          <h1>Concordance AI Workspace</h1>
        </div>
        <div class="topbar-actions">
          <button
            class="icon-button theme-toggle"
            type="button"
            :title="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
            :aria-label="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
            @click="toggleTheme"
          >
            <Sun v-if="theme === 'dark'" :size="17" />
            <Moon v-else :size="17" />
          </button>
          <button
            class="icon-button guide-toggle"
            type="button"
            :title="showInstructions ? 'Hide guide' : 'Show guide'"
            :aria-label="showInstructions ? 'Hide guide' : 'Show guide'"
            @click="toggleInstructions"
          >
            <PanelLeftClose v-if="showInstructions" :size="17" />
            <PanelLeftOpen v-else :size="17" />
          </button>
          <nav class="step-strip" aria-label="Main sections">
            <button
              type="button"
              class="step-strip-item step-strip-config"
              :class="{ current: view === 'setup', ready: llmConfigured }"
              :title="
                activeLlmLabel
                  ? `AI connection · ${activeLlmLabel} active`
                  : 'AI connection settings'
              "
              @click="goToLlmSetup"
            >
              <PlugZap :size="16" /> LLM
            </button>
            <button
              type="button"
              class="step-strip-item"
              :class="{ active: workflowStep >= 1, current: view === 'explore' }"
              :disabled="!canGoToExplore"
              :title="canGoToExplore ? 'Explore a topic before searching archives' : 'Set a primary LLM first'"
              @click="goToExplore"
            >
              <FileQuestion :size="16" /> Explore
            </button>
            <button
              type="button"
              class="step-strip-item"
              :class="{ active: workflowStep >= 2, current: view === 'consult' }"
              :disabled="!canGoToConsult"
              :title="canGoToConsult ? 'Ask your LLM with reference links' : 'Set a primary LLM first'"
              @click="goToConsult"
            >
              <BookMarked :size="16" /> Consult
            </button>
            <button
              type="button"
              class="step-strip-item"
              :class="{ active: workflowStep >= 3, current: view === 'projects' }"
              :disabled="!canGoToProjects"
              :title="canGoToProjects ? 'Step 3 · Projects' : 'Set a primary LLM first'"
              @click="goToProjects"
            >
              <FolderPlus :size="16" /> Project
            </button>
            <button
              type="button"
              class="step-strip-item"
              :class="{ active: workflowStep >= 4, current: view === 'library' }"
              :disabled="!selectedProject"
              :title="
                selectedProject
                  ? 'Step 4 · Libraries for this project'
                  : 'Open a project first'
              "
              @click="selectedProject && openLibraryHub()"
            >
              <Search :size="16" /> Library
            </button>
            <button
              type="button"
              class="step-strip-item"
              :class="{ active: workflowStep >= 5, current: view === 'workspace' && workspaceTab !== 'ask' }"
              :disabled="!selectedProject"
              :title="selectedProject ? 'Step 5 · Review' : 'Open a project first'"
              @click="goToReview"
            >
              <Sparkles :size="16" /> Review
            </button>
          </nav>
        </div>
      </header>

      <ContextStrip
        v-if="!loading && !error && view !== 'setup' && view !== 'explore' && view !== 'consult'"
        :project="selectedProject"
        :library="currentOverview?.library"
        :llm-label="activeLlmLabel"
        :show-library="view === 'workspace'"
        @open-project="goToProjects"
        @open-library="selectedProject && openLibraryHub()"
        @open-llm="goToLlmSetup"
      />

      <section v-if="loading" class="panel state-panel">
        <Database :size="22" />
        <p>Loading workspace...</p>
      </section>

      <section v-else-if="error" class="panel state-panel error">
        <p>{{ error }}</p>
        <button class="button secondary" type="button" @click="bootstrap">Retry</button>
      </section>

      <LlmSetup
        v-else-if="view === 'setup'"
        :connections="connections"
        @saved="handleConnectionSaved"
        @cancel="leaveLlmSetup"
      />

      <ExploreResearch
        v-else-if="view === 'explore'"
        @use-prompt="handleExploreUsePrompt"
        @go-projects="handleExploreGoProjects"
      />

      <ResearchConsult v-else-if="view === 'consult'" />

      <ProjectCreate
        v-else-if="view === 'projects'"
        :projects="projects"
        :archived-projects="archivedProjects"
        :selected-project-id="selectedProject?.id"
        @created="handleProjectCreated"
        @selected="handleProjectSelected"
        @deleted="handleProjectDeleted"
        @archived="handleProjectArchived"
        @unarchived="handleProjectUnarchived"
        @reset="handleResearchReset"
      />

      <LibraryHub
        v-else-if="view === 'library' && selectedProject"
        :key="`${selectedProject.id}-${libraryCreateKey}`"
        :project="selectedProject"
        :create-key="libraryCreateKey"
        :initial-edit-rerun="editRerunLibrary"
        :initial-prompt="pendingLibraryPrompt"
        :initial-title="pendingLibraryTitle"
        :initial-search-plan="pendingLibrarySearchPlan"
        @created="handleLibraryCreated"
        @open="handleLibraryOpen"
        @back="handleBackToProjects"
        @deleted="handleLibraryDeleted"
        @edit-rerun-cleared="clearEditRerun"
        @prompt-consumed="
          pendingLibraryPrompt = '';
          pendingLibraryTitle = '';
          pendingLibrarySearchPlan = null
        "
      />

      <LibraryWorkspace
        v-else-if="view === 'workspace'"
        :project="selectedProject"
        :overview="currentOverview"
        :active-tab="workspaceTab"
        @update:active-tab="workspaceTab = $event"
        @new-library="handleNewLibrary"
        @back-to-libraries="openLibraryHub"
        @edit-rerun="handleEditRerun"
        @deleted="handleLibraryDeleted"
        @refresh="refreshOverview"
        @switch-library="handleSwitchLibrary"
      />
    </main>
  </div>
</template>
