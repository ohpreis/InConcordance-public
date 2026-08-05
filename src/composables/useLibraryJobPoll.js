import { onUnmounted, ref } from 'vue'
import { api } from '../api/client'

export function useLibraryJobPoll() {
  const jobProgress = ref(0)
  const jobStep = ref('')
  const activeLibraryId = ref(null)
  const running = ref(false)
  let pollTimer = null

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  async function pollOnce(libraryId, { onComplete, onFailed } = {}) {
    const status = await api.getLibraryJob(libraryId)
    const job = status.job
    if (job) {
      jobProgress.value = job.progress ?? 0
      jobStep.value = job.step || 'Working...'
    }

    if (job?.status === 'complete' && status.library_status === 'complete') {
      stopPolling()
      running.value = false
      jobProgress.value = 100
      jobStep.value = 'Complete'
      if (onComplete) {
        await onComplete(libraryId, status)
      }
      return 'complete'
    }

    if (job?.status === 'failed' || status.library_status === 'failed') {
      stopPolling()
      running.value = false
      const err = new Error(job?.error || status.library_status || 'Library research failed')
      if (onFailed) {
        onFailed(err)
      }
      throw err
    }

    return 'running'
  }

  async function watchLibrary(libraryId, { onComplete, onFailed, intervalMs = 1500, initialJob } = {}) {
    stopPolling()
    activeLibraryId.value = libraryId
    running.value = true

    if (initialJob) {
      jobProgress.value = initialJob.progress ?? 5
      jobStep.value = initialJob.step || 'Starting research'
    } else {
      jobProgress.value = 5
      jobStep.value = 'Starting research'
    }

    try {
      const state = await pollOnce(libraryId, { onComplete, onFailed })
      if (state === 'complete') {
        return
      }

      pollTimer = setInterval(async () => {
        try {
          await pollOnce(libraryId, { onComplete, onFailed })
        } catch (err) {
          if (onFailed) {
            onFailed(err)
          }
        }
      }, intervalMs)
    } catch (err) {
      stopPolling()
      running.value = false
      throw err
    }
  }

  async function resumeWatching(libraryId, handlers = {}) {
    const status = await api.getLibraryJob(libraryId)
    await watchLibrary(libraryId, {
      ...handlers,
      initialJob: status.job
    })
  }

  onUnmounted(stopPolling)

  return {
    jobProgress,
    jobStep,
    activeLibraryId,
    running,
    stopPolling,
    pollOnce,
    watchLibrary,
    resumeWatching
  }
}
