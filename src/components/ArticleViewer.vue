<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ExternalLink, FileText, Highlighter, Image as ImageIcon } from 'lucide-vue-next'
import { highlightQuoteInOcr } from '../ocrHighlight'
import CitationCopyMenu from './CitationCopyMenu.vue'
import QuoteCard from './QuoteCard.vue'

const props = defineProps({
  article: {
    type: Object,
    default: null
  },
  loading: {
    type: Boolean,
    default: false
  },
  highlightQuote: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['open', 'quote-updated'])

const ocrPanel = ref(null)
const localHighlight = ref(null)

const activeHighlight = computed(() => props.highlightQuote || localHighlight.value)

const ocrContent = computed(() => {
  const text = props.article?.ocr_text || props.article?.snippet || ''
  const quoteText = activeHighlight.value?.quote
  if (!quoteText) {
    return { html: text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'), found: false }
  }
  return highlightQuoteInOcr(text, quoteText)
})

watch(
  () => [props.article?.id, activeHighlight.value?.id],
  async () => {
    if (!activeHighlight.value) return
    await nextTick()
    ocrPanel.value?.querySelector('.ocr-highlight')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }
)

function handleQuoteUpdated(updated) {
  emit('quote-updated', updated)
}

function handleVerifyInSource(quote) {
  localHighlight.value = quote
}
</script>

<template>
  <aside class="panel article-viewer">
    <div class="panel-heading compact">
      <div>
        <p class="eyebrow">Article Viewer</p>
        <h2>{{ article?.newspaper || 'Select an Article' }}</h2>
      </div>
      <FileText :size="24" />
    </div>

    <div v-if="loading" class="empty-state">
      <p>Loading article...</p>
    </div>

    <div v-else-if="article" class="viewer-body">
      <div class="page-preview">
        <img v-if="article.image_url" :src="article.image_url" :alt="article.title" />
        <div v-else class="page-placeholder">
          <ImageIcon :size="42" />
          <span>Page image will appear when LOC image data is available.</span>
        </div>
      </div>

      <div class="article-meta">
        <div class="article-meta-heading">
          <div>
            <h3>{{ article.title }}</h3>
            <p>{{ article.published_date }} · {{ article.page_label }}</p>
            <a :href="article.source_url" target="_blank" rel="noreferrer">
              <ExternalLink :size="15" />
              Source
            </a>
          </div>
          <CitationCopyMenu
            :article="article"
            variant="article"
            :menu-key="`article-${article.id}`"
          />
        </div>
      </div>

      <section ref="ocrPanel" class="ocr-panel" :class="{ 'has-highlight': activeHighlight }">
        <div class="mini-heading">
          <Highlighter :size="16" />
          <span>OCR / Notes</span>
        </div>
        <p v-if="activeHighlight && ocrContent.found" class="ocr-highlight-note">
          Highlighting passage from the selected quote. Compare with the
          <a :href="article.source_url" target="_blank" rel="noreferrer">original scan</a>.
        </p>
        <p v-else-if="activeHighlight && !ocrContent.found" class="ocr-highlight-note warn">
          Could not locate this passage in the OCR text. Verify manually using the
          <a :href="article.source_url" target="_blank" rel="noreferrer">source scan</a>.
        </p>
        <p class="ocr-text" v-html="ocrContent.html" />
      </section>

      <section v-if="article.quotes?.length" class="quote-stack small">
        <QuoteCard
          v-for="quote in article.quotes"
          :key="quote.id"
          :quote="quote"
          :article="article"
          compact
          :active="activeHighlight?.id === quote.id"
          @updated="handleQuoteUpdated"
          @verify-in-source="handleVerifyInSource"
        />
      </section>
    </div>

    <div v-else class="empty-state">
      <p>Choose an article from the Articles tab.</p>
    </div>
  </aside>
</template>
