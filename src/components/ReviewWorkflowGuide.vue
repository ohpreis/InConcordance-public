<script setup>
defineProps({
  compact: {
    type: Boolean,
    default: false
  },
  verifiedCount: {
    type: Number,
    default: 0
  },
  notebookCount: {
    type: Number,
    default: 0
  }
})

const emit = defineEmits(['go-notebook', 'go-export'])
</script>

<template>
  <aside class="review-workflow-guide" :class="{ compact }">
    <p class="review-workflow-heading">Research workflow</p>
    <ol class="review-workflow-steps">
      <li>Browse <strong>Articles</strong> and run <strong>Suggest passages</strong> on Insights.</li>
      <li>Verify quotes against the scan, then pin strong passages.</li>
      <li>
        Collect pins and Ask answers in
        <button class="link-button" type="button" @click="emit('go-notebook')">Notebook</button>.
      </li>
      <li>
        <button class="link-button" type="button" @click="emit('go-export')">Export citations</button>
        to your project <code>exports/</code> folder.
      </li>
    </ol>
    <p v-if="verifiedCount || notebookCount" class="review-workflow-status muted-note">
      <template v-if="verifiedCount">{{ verifiedCount }} verified quote(s).</template>
      <template v-if="verifiedCount && notebookCount"> </template>
      <template v-if="notebookCount">{{ notebookCount }} notebook item(s) ready.</template>
    </p>
  </aside>
</template>
