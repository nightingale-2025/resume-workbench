<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Bookmark, ChevronRight, ClipboardList, Trash2 } from 'lucide-vue-next'
import type { JobPosting, JobStatus } from '../types/job'
import { platforms, statuses } from '../utils/workspace'
import Pager from './Pager.vue'
const props = defineProps<{
  rows: JobPosting[]
  compact?: boolean
  busy: number | null
  reset: string
}>()
defineEmits<{
  open: [id: number]
  change: [job: JobPosting, status: JobStatus]
  remove: [job: JobPosting]
}>()
const page = ref(1)
const size = computed(() => (props.compact ? 5 : 8))
watch(
  () => props.reset,
  () => (page.value = 1),
)
const visible = computed(() => props.rows.slice((page.value - 1) * size.value, page.value * size.value))
const colors = ['#4b78ef', '#0aafa3', '#9255de', '#fb8461', '#168fc0', '#394875', '#d55f86']
function emblem(j: JobPosting) {
  return (
    (j.company || j.title)
      .replace(/^(广州|深圳|北京|上海|杭州)市?/, '')
      .slice(0, 1)
      .toUpperCase() || '职'
  )
}
</script>
<template>
  <div class="job-list" :class="{ compact }">
    <div v-if="!rows.length" class="nothing"><ClipboardList /><slot>没有符合条件的岗位</slot></div>
    <div v-else class="job-line" v-for="j in visible" :key="j.id">
      <button class="job-main" @click="$emit('open', j.id)">
        <span class="emblem" :style="{ '--accent': colors[j.id % colors.length] }">{{
          emblem(j)
        }}</span>
        <span class="job-title"
          ><strong :title="j.title">{{ j.title }}</strong
          ><small
            >{{ j.company || '未注明公司' }} · {{ j.city || '未知城市'
            }}<template v-if="!compact">
              · {{ j.work_year || '经验不限' }} · {{ j.education || '学历不限' }}</template
            ></small
          ></span
        >
        <span class="salary">{{ j.salary_text || '面议' }}</span>
        <span v-if="!compact" class="from"
          >{{ platforms[j.source_platform] || j.source_platform
          }}<small>{{ j.fetched_at.slice(0, 10) }}</small></span
        >
        <span class="score" :class="{ high: j.match_score >= 70 }" title="岗位匹配度"
          >{{ j.match_score }}%<i><b :style="{ width: j.match_score + '%' }" /></i
        ></span>
      </button>
      <button
        v-if="compact"
        class="ico"
        :class="{ marked: j.status === 'shortlisted' }"
        :title="j.status === 'shortlisted' ? '取消关注' : '重点关注'"
        :disabled="busy !== null"
        @click="$emit('change', j, j.status === 'shortlisted' ? 'inbox' : 'shortlisted')"
      >
        <Bookmark :fill="j.status === 'shortlisted' ? 'currentColor' : 'none'" />
      </button>
      <template v-else>
        <select
          class="state-pick"
          aria-label="岗位状态"
          :value="j.status"
          :disabled="busy !== null"
          @change="$emit('change', j, ($event.target as HTMLSelectElement).value as JobStatus)"
        >
          <option v-for="(label, key) in statuses" :key="key" :value="key">{{ label }}</option>
        </select>
        <button class="ico danger" title="移除岗位" @click="$emit('remove', j)"><Trash2 /></button>
        <button class="ico" title="岗位详情" @click="$emit('open', j.id)"><ChevronRight /></button>
      </template>
    </div>
    <Pager v-model="page" :total="rows.length" :size="size" />
  </div>
</template>
