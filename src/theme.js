const THEME_KEY = 'research-tool:theme'

export function getStoredTheme() {
  if (typeof window === 'undefined') return 'light'
  const stored = window.localStorage.getItem(THEME_KEY)
  return stored === 'dark' ? 'dark' : 'light'
}

export function applyTheme(theme) {
  const resolved = theme === 'dark' ? 'dark' : 'light'
  document.documentElement.dataset.theme = resolved
  document.documentElement.style.colorScheme = resolved
}

export function setTheme(theme) {
  const resolved = theme === 'dark' ? 'dark' : 'light'
  window.localStorage.setItem(THEME_KEY, resolved)
  applyTheme(resolved)
  return resolved
}

export function initTheme() {
  applyTheme(getStoredTheme())
}

export function toggleTheme() {
  const next = getStoredTheme() === 'dark' ? 'light' : 'dark'
  return setTheme(next)
}
