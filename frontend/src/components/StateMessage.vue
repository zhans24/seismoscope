<script setup>
defineProps({ title: { type: String, required: true }, text: { type: String, default: '' }, error: Boolean })
</script>

<template>
  <div class="state" :class="{ 'is-error': error }" :role="error ? 'alert' : 'status'">
    <strong>{{ title }}</strong>
    <p v-if="text">{{ text }}</p>
    <slot />
  </div>
</template>
