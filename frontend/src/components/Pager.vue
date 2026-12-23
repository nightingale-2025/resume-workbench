<script setup lang="ts">
import { computed, watch } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { pageNumbers } from '../utils/workspace'
const props = defineProps<{ total: number; size: number }>()
const page = defineModel<number>({ required: true })
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
watch(
  pages,
  (n) => {
    if (page.value > n) page.value = n
  },
  { immediate: true },
)
</script>
<template>
  <nav class="pager" v-if="total" aria-label="列表分页">
    <span>共 {{ total }} 条</span>
    <button aria-label="上一页" :disabled="page <= 1" @click="page--"><ChevronLeft /></button>
    <button
      v-for="n in pageNumbers(page, pages)"
      :key="n"
      :aria-current="page === n ? 'page' : undefined"
      @click="page = n"
    >
      {{ n }}
    </button>
    <button aria-label="下一页" :disabled="page >= pages" @click="page++"><ChevronRight /></button>
  </nav>
</template>
