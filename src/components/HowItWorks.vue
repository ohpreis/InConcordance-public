<script setup>
import { BookMarked, CloudDownload, FileQuestion, Folder, Lightbulb, Search, Settings2, Star } from 'lucide-vue-next'

defineProps({
  activeStep: {
    type: Number,
    default: 0
  },
  llmConfigured: {
    type: Boolean,
    default: false
  }
})

const steps = [
  {
    icon: Lightbulb,
    title: 'Explore a topic',
    text: 'Ask your LLM about dates, people, and newspapers before you search the archive — then refine your library prompt.'
  },
  {
    icon: BookMarked,
    title: 'Consult your LLM',
    text: 'Ask broader research questions and get short answers with web links and book or chapter references to follow up.'
  },
  {
    icon: Folder,
    title: 'Create a Project',
    text: 'Set the title, description, and local folder where libraries and files will live.'
  },
  {
    icon: CloudDownload,
    title: 'Create a Library',
    text: 'Enter a research prompt and let the app build a structured LOC search plan.'
  },
  {
    icon: Star,
    title: 'Review & Explore',
    text: 'Browse articles, verify quotes against scans, and pin passages to your notebook.'
  },
  {
    icon: FileQuestion,
    title: 'Ask your library',
    text: 'In the workspace, ask follow-up questions grounded in downloaded articles and saved quotes.'
  }
]
</script>

<template>
  <aside class="how-panel">
    <div class="brand-block">
      <Search :size="32" />
      <h2>InConcordance</h2>
      <p>
        Research in concordance with your sources — a local-first assistant for historical
        newspaper research.
      </p>
    </div>

    <article class="config-item" :class="{ done: llmConfigured }">
      <div class="workflow-icon config">
        <Settings2 :size="20" />
      </div>
      <div>
        <h3>Configuration · AI connection</h3>
        <p>Configure Grok, Gemini, OpenAI-compatible, Ollama, or a self-hosted endpoint before you run research.</p>
      </div>
    </article>

    <div class="workflow-list">
      <p class="section-label">Research workflow</p>
      <article
        v-for="(item, index) in steps"
        :key="item.title"
        class="workflow-item"
        :class="{ current: activeStep === index + 1, done: activeStep > index + 1 }"
      >
        <div class="workflow-icon">
          <component :is="item.icon" :size="20" />
        </div>
        <div>
          <h3>{{ index + 1 }} {{ item.title }}</h3>
          <p>{{ item.text }}</p>
        </div>
      </article>
    </div>

    <div class="stack-list">
      <p class="section-label">Technology Stack</p>
      <ul>
        <li>Vue 3 + Vite</li>
        <li>FastAPI + SQLite</li>
        <li>Library of Congress API</li>
        <li>Local project folders</li>
        <li>LLM provider adapters</li>
      </ul>
    </div>
  </aside>
</template>
