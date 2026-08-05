export function libraryMaxResults(library) {
  return library?.max_results ?? library?.search_plan?.download?.max_results ?? 25
}

export function libraryUsesSampleData(library) {
  return library?.mode === 'sample'
}

export function libraryArticleCount(library) {
  if (library?.article_count != null) {
    return library.article_count
  }
  return library?.stats?.article_count ?? 0
}

export function libraryCanRerun(library) {
  if (!library || library.status === 'running') {
    return false
  }
  if (library.status === 'failed') {
    return true
  }
  if (library.status === 'complete') {
    return libraryArticleCount(library) === 0
  }
  return false
}

export function libraryIsEmptyComplete(library) {
  return library?.status === 'complete' && libraryArticleCount(library) === 0
}
