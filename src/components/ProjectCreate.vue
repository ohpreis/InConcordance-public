<script setup>
import { computed, reactive, ref } from 'vue'
import { Archive, ArchiveRestore, ChevronDown, FolderOpen, FolderPlus, Plus, Trash2 } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  projects: {
    type: Array,
    default: () => []
  },
  archivedProjects: {
    type: Array,
    default: () => []
  },
  selectedProjectId: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['created', 'selected', 'reset', 'deleted', 'archived', 'unarchived'])
const saving = ref(false)
const deletingId = ref(null)
const archivingId = ref(null)
const unarchivingId = ref(null)
const resetting = ref(false)
const showResetConfirm = ref(false)
const showArchived = ref(false)
const resetConfirm = ref('')
const error = ref('')
const resetError = ref('')
const resetMessage = ref('')
const deleteMessage = ref('')
const archiveMessage = ref('')
const form = reactive({
  title: '',
  description: '',
  folder: ''
})

const totalProjectCount = computed(() => props.projects.length + props.archivedProjects.length)

async function createProject() {
  saving.value = true
  error.value = ''
  resetMessage.value = ''
  archiveMessage.value = ''
  try {
    const project = await api.createProject({
      ...form,
      folder: form.folder || null
    })
    emit('created', project)
  } catch (err) {
    error.value = err.message
  } finally {
    saving.value = false
  }
}

function cancelReset() {
  showResetConfirm.value = false
  resetConfirm.value = ''
  resetError.value = ''
}

async function archiveProject(project, event) {
  event?.stopPropagation()
  if (
    !window.confirm(
      `Archive "${project.title}"?\n\nIt will be hidden from your active project list. Libraries, quotes, and files stay on disk until you restore or delete the project.`
    )
  ) {
    return
  }

  archivingId.value = project.id
  error.value = ''
  archiveMessage.value = ''
  deleteMessage.value = ''
  try {
    const updated = await api.archiveProject(project.id)
    archiveMessage.value = `"${project.title}" archived. Restore it from the Archived section below.`
    emit('archived', updated)
  } catch (err) {
    error.value = err.message
  } finally {
    archivingId.value = null
  }
}

async function unarchiveProject(project, event) {
  event?.stopPropagation()
  unarchivingId.value = project.id
  error.value = ''
  archiveMessage.value = ''
  try {
    const updated = await api.unarchiveProject(project.id)
    archiveMessage.value = `"${project.title}" restored to your active projects.`
    emit('unarchived', updated)
  } catch (err) {
    error.value = err.message
  } finally {
    unarchivingId.value = null
  }
}

async function deleteProject(project, event) {
  event?.stopPropagation()
  const folder = project.folder || 'its project folder'
  if (
    !window.confirm(
      `Delete "${project.title}"?\n\nThis removes all library runs, articles, quotes, and saved files under:\n${folder}\n\nThis cannot be undone.`
    )
  ) {
    return
  }

  deletingId.value = project.id
  error.value = ''
  deleteMessage.value = ''
  archiveMessage.value = ''
  try {
    const result = await api.deleteProject(project.id)
    if (result.folder?.shared) {
      deleteMessage.value =
        'Project removed. Its library folders were deleted; the shared project folder was kept because another project still uses it.'
    } else if (result.folder?.error) {
      error.value = `Project removed from the app, but the folder could not be deleted: ${result.folder.error}`
    } else {
      deleteMessage.value = 'Project and its folder were removed.'
    }
    emit('deleted', project.id)
  } catch (err) {
    error.value = err.message
  } finally {
    deletingId.value = null
  }
}

async function resetResearch() {
  if (resetConfirm.value !== 'RESET') return
  resetting.value = true
  resetError.value = ''
  resetMessage.value = ''
  try {
    const result = await api.resetResearch({ confirm: 'RESET' })
    resetConfirm.value = ''
    showResetConfirm.value = false
    const folderErrors = result.folder_errors?.length || 0
    resetMessage.value = `Removed ${result.projects_removed} project(s) and ${result.folders_removed?.length || 0} folder(s). AI connection settings were kept.${
      folderErrors ? ` ${folderErrors} folder path(s) could not be deleted.` : ''
    }`
    emit('reset', result)
  } catch (err) {
    resetError.value = err.message
  } finally {
    resetting.value = false
  }
}
</script>

<template>
  <section class="split-stage">
    <form class="panel" @submit.prevent="createProject">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">Step 2</p>
          <h2>Create New Project</h2>
          <p>Choose where this research project and its libraries will be stored.</p>
        </div>
        <FolderPlus :size="28" />
      </div>

      <div class="form-grid single">
        <label>
          <span>Title</span>
          <input
            v-model="form.title"
            required
            placeholder="e.g. Chester A. Arthur Research"
          />
        </label>
        <label>
          <span>Description</span>
          <textarea
            v-model="form.description"
            rows="4"
            placeholder="e.g. Research on Chester A. Arthur as Collector of the Port of New York"
          />
        </label>
        <label>
          <span>Project Folder</span>
          <input
            v-model="form.folder"
            placeholder="Leave blank for sample-projects/[title]-[id]"
          />
        </label>
      </div>

      <div class="action-row">
        <button class="button primary" type="submit" :disabled="saving">
          <Plus :size="16" />
          {{ saving ? 'Creating...' : 'Create Project' }}
        </button>
      </div>
      <p v-if="error" class="form-error">{{ error }}</p>
    </form>

    <section class="panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">Recent</p>
          <h2>Open Project</h2>
          <p>Continue an existing workspace.</p>
        </div>
        <FolderOpen :size="28" />
      </div>

      <div v-if="!projects.length" class="empty-state">
        <p>No active projects yet.</p>
      </div>

      <div v-for="project in projects" :key="project.id" class="library-row-wrap">
        <button
          class="project-row"
          :class="{ active: project.id === props.selectedProjectId }"
          type="button"
          @click="emit('selected', project)"
        >
          <span>
            <strong>{{ project.title }}</strong>
            <small>{{ project.folder }}</small>
          </span>
          <FolderOpen :size="18" />
        </button>
        <button
          class="icon-button library-archive"
          type="button"
          :title="`Archive ${project.title}`"
          :disabled="archivingId === project.id || deletingId === project.id"
          @click="archiveProject(project, $event)"
        >
          <Archive :size="16" />
        </button>
        <button
          class="icon-button library-delete"
          type="button"
          :title="`Delete ${project.title}`"
          :disabled="deletingId === project.id || archivingId === project.id"
          @click="deleteProject(project, $event)"
        >
          <Trash2 :size="16" />
        </button>
      </div>

      <p v-if="archiveMessage" class="callout success">{{ archiveMessage }}</p>
      <p v-if="deleteMessage" class="callout success">{{ deleteMessage }}</p>

      <div v-if="archivedProjects.length" class="archived-projects">
        <button
          class="archived-projects-toggle"
          type="button"
          :aria-expanded="showArchived"
          @click="showArchived = !showArchived"
        >
          <ChevronDown :size="16" :class="{ open: showArchived }" />
          Archived ({{ archivedProjects.length }})
        </button>

        <div v-if="showArchived" class="archived-projects-list">
          <p class="muted-note">
            Archived projects are hidden from the workspace until restored. Files stay on disk.
          </p>
          <div v-for="project in archivedProjects" :key="project.id" class="library-row-wrap archived-row">
            <div class="project-row archived-project-row">
              <span>
                <strong>{{ project.title }}</strong>
                <small>{{ project.folder }}</small>
              </span>
            </div>
            <button
              class="button secondary small project-restore"
              type="button"
              :disabled="unarchivingId === project.id || deletingId === project.id"
              @click="unarchiveProject(project, $event)"
            >
              <ArchiveRestore :size="14" />
              {{ unarchivingId === project.id ? 'Restoring…' : 'Restore' }}
            </button>
            <button
              class="icon-button library-delete"
              type="button"
              :title="`Delete ${project.title}`"
              :disabled="deletingId === project.id || unarchivingId === project.id"
              @click="deleteProject(project, $event)"
            >
              <Trash2 :size="16" />
            </button>
          </div>
        </div>
      </div>
    </section>

    <section class="panel danger-panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow danger">Danger zone</p>
          <h2>Reset all research</h2>
          <p>
            Delete every project (including archived), library, article, and on-disk project folder.
            Your LLM connection settings are not changed.
          </p>
        </div>
        <Trash2 :size="28" />
      </div>

      <p v-if="!totalProjectCount" class="muted-note">No projects to remove.</p>

      <template v-else>
        <button
          v-if="!showResetConfirm"
          class="button danger"
          type="button"
          @click="showResetConfirm = true"
        >
          <Trash2 :size="16" />
          Reset all projects…
        </button>

        <form v-else class="reset-confirm" @submit.prevent="resetResearch">
          <p>
            This will remove <strong>{{ totalProjectCount }}</strong> project(s) and their files. Type
            <strong>RESET</strong> to confirm.
          </p>
          <label>
            <span>Confirmation</span>
            <input v-model="resetConfirm" placeholder="RESET" autocomplete="off" />
          </label>
          <div class="action-row">
            <button
              class="button danger"
              type="submit"
              :disabled="resetting || resetConfirm !== 'RESET'"
            >
              <Trash2 :size="16" />
              {{ resetting ? 'Resetting...' : 'Delete all research data' }}
            </button>
            <button
              class="button secondary"
              type="button"
              :disabled="resetting"
              @click="cancelReset"
            >
              Cancel
            </button>
          </div>
        </form>
      </template>

      <p v-if="resetError" class="form-error">{{ resetError }}</p>
      <p v-if="resetMessage" class="callout success">{{ resetMessage }}</p>
    </section>
  </section>
</template>
