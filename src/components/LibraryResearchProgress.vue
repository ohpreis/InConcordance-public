<script setup>
import { computed } from 'vue'
import { CloudDownload, Database, Loader2, Search } from 'lucide-vue-next'

const props = defineProps({
  running: {
    type: Boolean,
    default: false
  },
  jobProgress: {
    type: Number,
    default: 0
  },
  jobStep: {
    type: String,
    default: ''
  },
  libraryTitle: {
    type: String,
    default: ''
  },
  libraryId: {
    type: String,
    default: ''
  },
  maxResults: {
    type: Number,
    default: null
  },
  useSampleData: {
    type: Boolean,
    default: false
  },
  compact: {
    type: Boolean,
    default: false
  }
})

const stepState = computed(() => {
  const progress = props.jobProgress
  return {
    plan: progress >= 15,
    fetch: progress >= 35,
    save: progress >= 80,
    done: progress >= 100
  }
})

const fetchLabel = computed(() => (props.useSampleData ? 'Sample data' : 'LOC search'))

const detailLine = computed(() => {
  if (props.useSampleData) {
    return 'Loading offline sample articles'
  }
  if (props.maxResults) {
    return `Fetching up to ${props.maxResults} articles from Chronicling America (~3s between requests)`
  }
  return 'Fetching articles from Chronicling America'
})
</script>

<template>
  <div
    v-if="running"
    class="research-progress"
    :class="{ compact }"
    role="status"
    aria-live="polite"
  >
    <div class="progress-header">
      <Loader2 class="spinner" :size="20" />
      <div>
        <strong>{{ jobStep || 'Research in progress…' }}</strong>
        <small v-if="libraryTitle">{{ libraryTitle }}</small>
        <small v-else-if="libraryId">Library {{ libraryId.slice(0, 8) }}…</small>
        <small v-if="!compact" class="progress-detail">{{ detailLine }}</small>
      </div>
      <span class="progress-percent">{{ jobProgress }}%</span>
    </div>
    <div class="progress-track" aria-hidden="true">
      <div class="progress-fill" :style="{ width: `${Math.min(jobProgress, 100)}%` }" />
    </div>

    <div class="run-steps" :class="{ active: running, compact }">
      <span :class="{ done: stepState.plan, current: running && !stepState.plan }">
        <Search :size="15" /> Search plan
      </span>
      <span
        :class="{
          done: stepState.fetch,
          current: running && stepState.plan && !stepState.fetch
        }"
      >
        <Database :size="15" />
        {{ fetchLabel }}
      </span>
      <span :class="{ done: stepState.save, current: running && stepState.fetch && !stepState.save }">
        <CloudDownload :size="15" /> Save library
      </span>
      <span :class="{ done: stepState.done }">
        <CloudDownload :size="15" /> Complete
      </span>
    </div>
  </div>
</template>
