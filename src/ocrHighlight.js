function escapeHtml(text) {
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function normalizeForMatch(text) {
  return String(text)
    .toLowerCase()
    .replace(/[^\w\s']/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function findCaseInsensitiveIndex(haystack, needle) {
  return haystack.toLowerCase().indexOf(needle.toLowerCase())
}

function findNormalizedMatch(ocr, quoteText) {
  const ocrNorm = normalizeForMatch(ocr)
  const quoteNorm = normalizeForMatch(quoteText)
  if (!ocrNorm || !quoteNorm) return null

  const normIndex = ocrNorm.indexOf(quoteNorm)
  if (normIndex < 0) return null

  const tokens = quoteNorm.split(' ').filter(Boolean)
  if (!tokens.length) return null

  const pattern = tokens.map((token) => token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')
  const regex = new RegExp(pattern, 'i')
  const match = ocr.match(regex)
  if (!match || match.index === undefined) return null
  return { start: match.index, end: match.index + match[0].length }
}

function findPrefixMatch(ocr, quoteText) {
  const words = normalizeForMatch(quoteText).split(' ').filter(Boolean)
  if (words.length < 4) return null

  for (let size = Math.min(words.length, 10); size >= 4; size -= 1) {
    const prefix = words.slice(0, size).join(' ')
    const pattern = prefix
      .split(' ')
      .map((token) => token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
      .join('\\s+')
    const regex = new RegExp(pattern, 'i')
    const match = ocr.match(regex)
    if (match && match.index !== undefined) {
      return { start: match.index, end: match.index + match[0].length }
    }
  }

  return null
}

export function findQuoteSpan(ocr, quoteText) {
  if (!ocr || !quoteText) return null

  const directIndex = findCaseInsensitiveIndex(ocr, quoteText)
  if (directIndex >= 0) {
    return { start: directIndex, end: directIndex + quoteText.length }
  }

  return findNormalizedMatch(ocr, quoteText) || findPrefixMatch(ocr, quoteText)
}

export function highlightQuoteInOcr(ocr, quoteText) {
  const text = ocr || ''
  const span = findQuoteSpan(text, quoteText)
  if (!span) {
    return { html: escapeHtml(text), found: false }
  }

  const before = escapeHtml(text.slice(0, span.start))
  const hit = escapeHtml(text.slice(span.start, span.end))
  const after = escapeHtml(text.slice(span.end))
  return {
    html: `${before}<mark class="ocr-highlight">${hit}</mark>${after}`,
    found: true
  }
}

export function verificationStatusLabel(status) {
  switch (status) {
    case 'verified':
      return 'Verified'
    case 'rejected':
      return 'Rejected'
    case 'edited':
      return 'Edited'
    default:
      return 'Suggested'
  }
}
