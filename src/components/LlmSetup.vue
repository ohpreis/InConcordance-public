<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ArrowLeft, CheckCircle2, KeyRound, PlugZap, Server, Trash2, Wand2 } from 'lucide-vue-next'
import { api } from '../api/client'

const props = defineProps({
  connections: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['saved', 'cancel'])

const providers = [
  {
    id: 'self_hosted',
    label: 'Self-hosted',
    baseUrl: 'http://localhost:11434',
    model: 'llama3.1:8b'
  },
  {
    id: 'openai_compatible',
    label: 'OpenAI-compatible',
    baseUrl: 'https://api.openai.com/v1',
    model: 'gpt-4.1-mini'
  },
  {
    id: 'grok',
    label: 'Grok',
    baseUrl: 'https://api.x.ai/v1',
    model: 'grok-4.3'
  },
  {
    id: 'gemini',
    label: 'Gemini',
    baseUrl: 'https://generativelanguage.googleapis.com',
    model: 'gemini-2.5-flash'
  }
]

const selectedProvider = ref(providers[0].id)
const testing = ref(false)
const saving = ref(false)
const deleting = ref(false)
const switchingPrimary = ref(false)
const setAsPrimary = ref(true)
const primaryConnectionId = ref('')
const result = ref(null)
const error = ref('')
const saveMessage = ref('')
const form = reactive({
  name: 'Research LLM',
  provider: providers[0].id,
  base_url: providers[0].baseUrl,
  model: providers[0].model,
  api_key: '',
  context_window: 4096
})

const selectedLabel = computed(() => providers.find((provider) => provider.id === selectedProvider.value)?.label)
const savedConnections = computed(() => props.connections.filter((connection) => connection.id))
const providerConnection = computed(
  () => props.connections.find((connection) => connection.provider === selectedProvider.value) || null
)
const activeConnection = computed(() => props.connections.find((connection) => connection.is_active) || null)
const isEditing = computed(() => Boolean(providerConnection.value?.id))
const isSelfHosted = computed(() => selectedProvider.value === 'self_hosted')
const isGrok = computed(() => selectedProvider.value === 'grok')
const hasPrimary = computed(() => Boolean(activeConnection.value))
const apiKeyHint = computed(() => {
  if (isSelfHosted.value && !providerConnection.value?.api_key_configured) {
    return 'Optional for local models'
  }
  if (providerConnection.value?.api_key_configured) {
    return 'Leave blank to keep the saved key'
  }
  return 'Required for this provider'
})

function connectionLabel(connection) {
  const provider = providers.find((item) => item.id === connection.provider)
  const providerLabel = provider?.label || connection.provider
  return `${providerLabel} · ${connection.model}`
}

function syncPrimarySelection() {
  const active = props.connections.find((connection) => connection.is_active)
  primaryConnectionId.value = active?.id || ''
  setAsPrimary.value = !active
}

function applyProviderSettings() {
  const connection = providerConnection.value
  const defaults = providers.find((provider) => provider.id === selectedProvider.value) || providers[0]

  if (connection) {
    form.name = connection.name || 'Research LLM'
    form.provider = connection.provider
    form.base_url = connection.base_url || defaults.baseUrl
    form.model = connection.model || defaults.model
    form.context_window = connection.context_window ?? 4096
  } else {
    form.name = 'Research LLM'
    form.provider = defaults.id
    form.base_url = defaults.baseUrl
    form.model = defaults.model
    form.context_window = 4096
  }

  form.api_key = ''
  result.value = null
  error.value = ''
}

watch(
  () => props.connections,
  () => {
    syncPrimarySelection()
    applyProviderSettings()
  },
  { deep: true, immediate: true }
)

function selectProvider(provider) {
  selectedProvider.value = provider.id
  applyProviderSettings()
}

function isProviderPrimary(provider) {
  return activeConnection.value?.provider === provider.id
}

function isProviderSaved(provider) {
  return props.connections.some((connection) => connection.provider === provider.id)
}

async function test() {
  testing.value = true
  result.value = null
  error.value = ''
  try {
    result.value = await api.testConnection(testPayload())
  } catch (err) {
    error.value = err.message
  } finally {
    testing.value = false
  }
}

async function save({ leave = false } = {}) {
  saving.value = true
  error.value = ''
  saveMessage.value = ''
  try {
    const payload = savePayload()
    const existing = providerConnection.value
    const saved = existing?.id
      ? await api.updateConnection(existing.id, payload)
      : await api.createConnection(payload)

    if (setAsPrimary.value || !hasPrimary.value) {
      await api.activateConnection(saved.id)
      saveMessage.value = `${selectedLabel.value} saved and set as primary for research.`
    } else {
      saveMessage.value = `${selectedLabel.value} settings saved.`
    }

    emit('saved', { leave })
  } catch (err) {
    error.value = err.message
  } finally {
    saving.value = false
  }
}

async function removeConnection() {
  const connection = providerConnection.value
  if (!connection?.id) return

  const confirmed = window.confirm(
    `Delete the saved ${selectedLabel.value} connection? This removes its API key and settings from this app.`
  )
  if (!confirmed) return

  deleting.value = true
  error.value = ''
  saveMessage.value = ''
  try {
    await api.deleteConnection(connection.id)
    saveMessage.value = `${selectedLabel.value} connection deleted.`
    emit('saved', { leave: false })
  } catch (err) {
    error.value = err.message
  } finally {
    deleting.value = false
  }
}

async function onPrimaryChange() {
  if (!primaryConnectionId.value || primaryConnectionId.value === activeConnection.value?.id) {
    return
  }

  switchingPrimary.value = true
  error.value = ''
  saveMessage.value = ''
  try {
    await api.activateConnection(primaryConnectionId.value)
    const selected = savedConnections.value.find((connection) => connection.id === primaryConnectionId.value)
    saveMessage.value = `${connectionLabel(selected)} is now the primary LLM for Ask AI and search plans.`
    emit('saved', { leave: false })
  } catch (err) {
    error.value = err.message
    syncPrimarySelection()
  } finally {
    switchingPrimary.value = false
  }
}

function savePayload() {
  const trimmedKey = form.api_key.trim()
  const payload = {
    ...form,
    api_key: trimmedKey || null
  }
  if (!isSelfHosted.value) {
    delete payload.context_window
  } else {
    payload.context_window = Number(form.context_window) || 4096
  }
  return payload
}

function testPayload() {
  return {
    ...savePayload(),
    connection_id: providerConnection.value?.id || null
  }
}
</script>

<template>
  <section class="panel setup-grid">
    <div class="panel-heading">
      <div>
        <p class="eyebrow">Configuration</p>
        <h2>AI Connection</h2>
        <p>
          Configure each provider separately. Pick one primary LLM for Ask AI and search plans — saved
          providers keep their own keys and settings.
        </p>
      </div>
      <PlugZap :size="28" />
    </div>

    <label v-if="savedConnections.length" class="full primary-llm-picker">
      <span>Primary LLM for research</span>
      <select
        v-model="primaryConnectionId"
        :disabled="switchingPrimary"
        @change="onPrimaryChange"
      >
        <option v-for="connection in savedConnections" :key="connection.id" :value="connection.id">
          {{ connectionLabel(connection) }}
        </option>
      </select>
      <small class="field-hint">
        Ask AI and library search plans use the primary LLM only. Switch here without re-entering API keys.
      </small>
    </label>

    <div class="provider-row">
      <button
        v-for="provider in providers"
        :key="provider.id"
        type="button"
        class="provider-button"
        :class="{
          active: provider.id === selectedProvider,
          'is-primary': isProviderPrimary(provider)
        }"
        @click="selectProvider(provider)"
      >
        <span class="provider-button-label">{{ provider.label }}</span>
        <span v-if="isProviderPrimary(provider)" class="provider-pill primary">Primary</span>
        <span v-else-if="isProviderSaved(provider)" class="provider-pill saved">Saved</span>
      </button>
    </div>

    <form class="form-grid" @submit.prevent="save({ leave: !connections.length })">
      <label>
        <span>Name</span>
        <input v-model="form.name" required />
      </label>
      <label>
        <span>Provider</span>
        <input :value="selectedLabel" disabled />
      </label>
      <label>
        <span>Base URL</span>
        <input v-model="form.base_url" required />
      </label>
      <label>
        <span>Model</span>
        <input v-model="form.model" required />
        <small v-if="isGrok" class="field-hint">
          Use the model ID from console.x.ai (e.g. grok-4.3). The app calls x.ai's /v1/responses endpoint.
        </small>
      </label>
      <label v-if="isSelfHosted">
        <span>Context window (tokens)</span>
        <input v-model.number="form.context_window" type="number" min="2048" max="262144" step="1024" required />
        <small class="field-hint">
          Ollama defaults to 4096. Raise this (e.g. 32768 or 131072) for Gemma 4 long-context models if your
          machine has enough RAM. Ask AI uses the full library context when this is 32768 or higher.
        </small>
      </label>
      <label class="full">
        <span>API Key</span>
        <div class="input-icon">
          <KeyRound :size="16" />
          <input v-model="form.api_key" type="password" :placeholder="apiKeyHint" />
        </div>
        <small v-if="isEditing && providerConnection?.api_key_configured" class="field-hint success-hint">
          A key is already saved for {{ selectedLabel }}. Leave the field blank to keep it, or enter a new value
          to replace it.
        </small>
        <small v-else-if="!isSelfHosted" class="field-hint">
          Keys are stored separately per provider.
        </small>
      </label>

      <label v-if="savedConnections.length || isEditing" class="full toggle-row">
        <input v-model="setAsPrimary" type="checkbox" />
        <span>Set as primary LLM for research when saving</span>
      </label>

      <div class="action-row full">
        <button v-if="connections.length" class="button secondary" type="button" @click="emit('cancel')">
          <ArrowLeft :size="16" />
          Back
        </button>
        <button
          v-if="isEditing"
          class="button secondary danger"
          type="button"
          :disabled="deleting"
          @click="removeConnection"
        >
          <Trash2 :size="16" />
          {{ deleting ? 'Deleting...' : 'Delete' }}
        </button>
        <button class="button secondary" type="button" :disabled="testing" @click="test">
          <Server :size="16" />
          {{ testing ? 'Testing...' : 'Test Connection' }}
        </button>
        <button class="button primary" type="submit" :disabled="saving">
          <Wand2 :size="16" />
          {{ saving ? 'Saving...' : isEditing ? 'Save Changes' : 'Save & Continue' }}
        </button>
      </div>
    </form>

    <div v-if="saveMessage" class="callout success">
      <CheckCircle2 :size="18" />
      <span>{{ saveMessage }}</span>
    </div>

    <div v-if="result" class="callout" :class="{ success: result.ok, warning: !result.ok }">
      <CheckCircle2 v-if="result.ok" :size="18" />
      <span>{{ result.message }} <template v-if="result.latency_ms">({{ result.latency_ms }} ms)</template></span>
    </div>
    <p v-if="error" class="form-error">{{ error }}</p>
  </section>
</template>
