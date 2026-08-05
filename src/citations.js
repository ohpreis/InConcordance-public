const LOC_COLLECTION = 'Chronicling America: Historic American Newspapers, Library of Congress'

const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December'
]

const MONTHS_MLA = [
  'Jan.',
  'Feb.',
  'Mar.',
  'Apr.',
  'May',
  'June',
  'July',
  'Aug.',
  'Sept.',
  'Oct.',
  'Nov.',
  'Dec.'
]

function parseIsoDate(iso) {
  if (!iso) return null
  const match = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!match) return null
  const [, year, month, day] = match
  return {
    year: Number(year),
    month: Number(month),
    day: Number(day)
  }
}

function formatDateChicago(iso) {
  const parts = parseIsoDate(iso)
  if (!parts) return iso || 'n.d.'
  return `${MONTHS[parts.month - 1]} ${parts.day}, ${parts.year}`
}

function formatDateMla(iso) {
  const parts = parseIsoDate(iso)
  if (!parts) return iso || 'n.d.'
  return `${parts.day} ${MONTHS_MLA[parts.month - 1]} ${parts.year}`
}

function formatDateApa(iso) {
  const parts = parseIsoDate(iso)
  if (!parts) return iso || 'n.d.'
  return `${MONTHS[parts.month - 1]} ${parts.day}, ${parts.year}`
}

function formatAccessDateChicago(date = new Date()) {
  return formatDateChicago(
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
  )
}

function formatAccessDateMla(date = new Date()) {
  return formatDateMla(
    `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
  )
}

function normalizePage(pageLabel) {
  if (!pageLabel) return ''
  return String(pageLabel).replace(/^Page\s+/i, '').trim()
}

function pageSegmentChicago(pageLabel) {
  const page = normalizePage(pageLabel)
  return page ? `, ${page}` : ''
}

function pageSegmentMla(pageLabel) {
  const page = normalizePage(pageLabel)
  return page ? `, p. ${page}` : ''
}

function isUnknownSpeaker(speaker) {
  const value = (speaker || '').trim()
  return !value || /^unknown speaker$/i.test(value)
}

function normalizeQuoteText(text) {
  return String(text).trim().replace(/[.,;:!?]+$/, '')
}

function articleTitle(article) {
  return (article?.title || article?.article_title || 'Untitled').trim()
}

function newspaperName(article) {
  return (article?.newspaper || 'Unknown newspaper').trim()
}

function sourceUrl(article) {
  return (article?.source_url || '').trim()
}

export function articleFromQuote(quote) {
  return {
    title: quote.article_title || quote.title || 'Untitled',
    newspaper: quote.newspaper || 'Unknown newspaper',
    published_date: quote.published_date || '',
    page_label: quote.page_label || '',
    source_url: quote.source_url || ''
  }
}

export function formatQuoteOnly(quote) {
  const note = quote.verification_note ? ` (${quote.verification_note})` : ''
  return `"${quote.quote}" — ${quote.speaker}${note}`
}

export function formatChicagoFootnote(article, quote = null) {
  const title = articleTitle(article)
  const newspaper = newspaperName(article)
  const date = formatDateChicago(article.published_date)
  const page = pageSegmentChicago(article.page_label)
  const url = sourceUrl(article)
  const accessed = formatAccessDateChicago(new Date())
  const urlPart = url
    ? `. ${LOC_COLLECTION}, ${url} (accessed ${accessed}).`
    : `. ${LOC_COLLECTION}.`

  if (quote?.quote) {
    const quoteText = normalizeQuoteText(quote.quote)
    const speakerPart = isUnknownSpeaker(quote.speaker) ? '' : `${quote.speaker}, `
    return `"${quoteText}," ${speakerPart}"${title}," ${newspaper}, ${date}${page}${urlPart}`
  }

  return `"${title}," ${newspaper}, ${date}${page}${urlPart}`
}

export function formatChicagoBibliography(article) {
  const title = articleTitle(article)
  const newspaper = newspaperName(article)
  const date = formatDateChicago(article.published_date)
  const url = sourceUrl(article)
  const accessed = formatAccessDateChicago(new Date())
  const urlPart = url
    ? ` ${LOC_COLLECTION}. ${url} (accessed ${accessed}).`
    : ` ${LOC_COLLECTION}.`

  return `${newspaper}. "${title}." ${date}.${urlPart}`
}

export function formatMlaCitation(article, quote = null) {
  const title = articleTitle(article)
  const newspaper = newspaperName(article)
  const date = formatDateMla(article.published_date)
  const page = pageSegmentMla(article.page_label)
  const url = sourceUrl(article)
  const accessed = formatAccessDateMla(new Date())
  const urlPart = url ? ` ${url}. Accessed ${accessed}.` : ''

  if (quote?.quote) {
    const quoteText = normalizeQuoteText(quote.quote)
    const speakerPart = isUnknownSpeaker(quote.speaker) ? '' : `${quote.speaker}. `
    return `"${quoteText}" ${speakerPart}"${title}." ${newspaper}, ${date}${page}.${urlPart}`.trim()
  }

  return `"${title}." ${newspaper}, ${date}${page}.${urlPart}`.trim()
}

export function formatApaCitation(article, quote = null) {
  const title = articleTitle(article)
  const newspaper = newspaperName(article)
  const date = formatDateApa(article.published_date)
  const url = sourceUrl(article)

  if (quote?.quote) {
    const speakerPart = isUnknownSpeaker(quote.speaker) ? '' : ` (${quote.speaker})`
    return `"${quote.quote}"${speakerPart} ${newspaper}. (${date}). ${title}. ${url}`.trim()
  }

  return `${newspaper}. (${date}). ${title}. ${url}`.trim()
}

export const CITATION_COPY_OPTIONS = {
  quote: [
    { id: 'quote-only', label: 'Quote only' },
    { id: 'chicago-footnote', label: 'Quote + Chicago footnote' },
    { id: 'chicago-bibliography', label: 'Chicago bibliography' },
    { id: 'mla', label: 'MLA citation' },
    { id: 'apa', label: 'APA citation' }
  ],
  article: [
    { id: 'chicago-footnote', label: 'Chicago footnote' },
    { id: 'chicago-bibliography', label: 'Chicago bibliography' },
    { id: 'mla', label: 'MLA citation' },
    { id: 'apa', label: 'APA citation' }
  ]
}

export function buildCitationText(optionId, article, quote = null) {
  switch (optionId) {
    case 'quote-only':
      if (!quote) throw new Error('Quote required for quote-only copy')
      return formatQuoteOnly(quote)
    case 'chicago-footnote':
      return formatChicagoFootnote(article, quote)
    case 'chicago-bibliography':
      return formatChicagoBibliography(article)
    case 'mla':
      return formatMlaCitation(article, quote)
    case 'apa':
      return formatApaCitation(article, quote)
    default:
      throw new Error(`Unknown citation option: ${optionId}`)
  }
}
