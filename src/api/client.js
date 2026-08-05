const API_BASE =
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {})
      },
      ...options
    })
  } catch {
    throw new Error(
      `Could not reach the API at ${API_BASE}. Restart the backend (npm run api or npm run dev:all) and try again.`
    )
  }

  const text = await response.text()
  let data = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      throw new Error(text.slice(0, 240) || 'Unexpected server response')
    }
  }

  if (!response.ok) {
    let message = data?.detail || response.statusText
    if (Array.isArray(message)) {
      message = message.map((item) => item.msg || JSON.stringify(item)).join(' ')
    } else if (typeof message !== 'string') {
      message = JSON.stringify(message)
    }
    if (response.status === 404 && message === 'Not Found') {
      message =
        'API endpoint not found. Restart the backend (npm run api or npm run dev:all) and try again.'
    }
    throw new Error(message)
  }

  return data
}

export const api = {
  health: () => request('/health'),
  listConnections: () => request('/llm-connections'),
  testConnection: (payload) =>
    request('/llm-connections/test', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  createConnection: (payload) =>
    request('/llm-connections', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  updateConnection: (connectionId, payload) =>
    request(`/llm-connections/${connectionId}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    }),
  activateConnection: (connectionId) =>
    request(`/llm-connections/${connectionId}/activate`, {
      method: 'POST'
    }),
  deleteConnection: (connectionId) =>
    request(`/llm-connections/${connectionId}`, {
      method: 'DELETE'
    }),
  resetResearch: (payload) =>
    request('/admin/reset-research', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  listProjects: () => request('/projects'),
  listArchivedProjects: () => request('/projects/archived'),
  createProject: (payload) =>
    request('/projects', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  archiveProject: (projectId) =>
    request(`/projects/${projectId}/archive`, {
      method: 'POST'
    }),
  unarchiveProject: (projectId) =>
    request(`/projects/${projectId}/unarchive`, {
      method: 'POST'
    }),
  deleteProject: (projectId) =>
    request(`/projects/${projectId}`, {
      method: 'DELETE'
    }),
  listLibraries: (projectId) => request(`/projects/${projectId}/libraries`),
  createLibrary: (projectId, payload) =>
    request(`/projects/${projectId}/libraries`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  getLibraryJob: (libraryId) => request(`/libraries/${libraryId}/job`),
  getOverview: (libraryId) => request(`/libraries/${libraryId}/overview`),
  suggestQuotes: (libraryId) =>
    request(`/libraries/${libraryId}/suggest-quotes`, {
      method: 'POST'
    }),
  waitForLibrary: async (libraryId, { intervalMs = 1500, timeoutMs = 45 * 60 * 1000 } = {}) => {
    const started = Date.now()
    while (Date.now() - started < timeoutMs) {
      const status = await request(`/libraries/${libraryId}/job`)
      const job = status.job
      if (job?.status === 'complete' && status.library_status === 'complete') {
        return status
      }
      if (job?.status === 'failed' || status.library_status === 'failed') {
        throw new Error(job?.error || status.library_status || 'Library research failed')
      }
      await new Promise((resolve) => setTimeout(resolve, intervalMs))
    }
    throw new Error('Library research timed out. Check the server logs and try again.')
  },
  deleteLibrary: (libraryId) =>
    request(`/libraries/${libraryId}`, {
      method: 'DELETE'
    }),
  cancelLibrary: (libraryId) =>
    request(`/libraries/${libraryId}/cancel`, {
      method: 'POST'
    }),
  rerunLibrary: (libraryId, payload = {}) =>
    request(`/libraries/${libraryId}/rerun`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  getArticle: (articleId) => request(`/articles/${articleId}`),
  updateQuote: (quoteId, payload) =>
    request(`/quotes/${quoteId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    }),
  listPins: (libraryId) => request(`/libraries/${libraryId}/pins`),
  createPin: (libraryId, payload) =>
    request(`/libraries/${libraryId}/pins`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  updatePin: (pinId, payload) =>
    request(`/pins/${pinId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    }),
  deletePin: (pinId) =>
    request(`/pins/${pinId}`, {
      method: 'DELETE'
    }),
  exportLibrary: (libraryId, payload) =>
    request(`/libraries/${libraryId}/export`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  saveAnswer: (libraryId, payload) =>
    request(`/libraries/${libraryId}/saved-answers`, {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  listSavedAnswers: (libraryId) => request(`/libraries/${libraryId}/saved-answers`),
  updateSavedAnswer: (answerId, payload) =>
    request(`/saved-answers/${answerId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    }),
  deleteSavedAnswer: (answerId) =>
    request(`/saved-answers/${answerId}`, {
      method: 'DELETE'
    }),
  exploreResearch: (payload) =>
    request('/research/explore', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  consultResearch: (payload) =>
    request('/research/consult', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  exploreLibraryPrompt: (payload) =>
    request('/research/explore/library-prompt', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  askLibrary: (libraryId, payload) =>
    request(`/libraries/${libraryId}/ask`, {
      method: 'POST',
      body: JSON.stringify(payload)
    })
}
