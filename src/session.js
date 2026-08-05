const LAST_PROJECT_KEY = 'research-tool:last-project-id'
const LAST_LIBRARY_KEY = 'research-tool:last-library-id'
const LAST_WORKSPACE_TAB_KEY = 'research-tool:last-workspace-tab'
const EXPLORE_SESSION_KEY = 'research-tool:explore-session'
const CONSULT_SESSION_KEY = 'research-tool:consult-session'
const CONSULT_PINS_KEY = 'research-tool:consult-pins'

export function getLastProjectId() {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(LAST_PROJECT_KEY)
}

export function setLastProjectId(projectId) {
  if (typeof window === 'undefined' || !projectId) return
  window.localStorage.setItem(LAST_PROJECT_KEY, projectId)
}

export function getLastLibraryId() {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(LAST_LIBRARY_KEY)
}

export function setLastLibraryId(libraryId) {
  if (typeof window === 'undefined' || !libraryId) return
  window.localStorage.setItem(LAST_LIBRARY_KEY, libraryId)
}

export function clearLastLibraryId() {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(LAST_LIBRARY_KEY)
}

export function getLastWorkspaceTab() {
  if (typeof window === 'undefined') return 'insights'
  const tab = window.localStorage.getItem(LAST_WORKSPACE_TAB_KEY)
  return tab === 'articles' || tab === 'notebook' || tab === 'ask' ? tab : 'insights'
}

export function setLastWorkspaceTab(tab) {
  if (typeof window === 'undefined' || !tab) return
  window.localStorage.setItem(LAST_WORKSPACE_TAB_KEY, tab)
}

export function clearSession() {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(LAST_PROJECT_KEY)
  window.localStorage.removeItem(LAST_LIBRARY_KEY)
  window.localStorage.removeItem(LAST_WORKSPACE_TAB_KEY)
}

export function getExploreSession() {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(EXPLORE_SESSION_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function saveExploreSession(session) {
  if (typeof window === 'undefined' || !session) return
  window.localStorage.setItem(EXPLORE_SESSION_KEY, JSON.stringify(session))
}

export function clearExploreSession() {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(EXPLORE_SESSION_KEY)
}

export function getConsultSession() {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(CONSULT_SESSION_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function saveConsultSession(session) {
  if (typeof window === 'undefined' || !session) return
  window.localStorage.setItem(CONSULT_SESSION_KEY, JSON.stringify(session))
}

export function clearConsultSession() {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(CONSULT_SESSION_KEY)
}

export function getConsultPins() {
  if (typeof window === 'undefined') return []
  try {
    const raw = window.localStorage.getItem(CONSULT_PINS_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function saveConsultPins(pins) {
  if (typeof window === 'undefined' || !Array.isArray(pins)) return
  window.localStorage.setItem(CONSULT_PINS_KEY, JSON.stringify(pins))
}
