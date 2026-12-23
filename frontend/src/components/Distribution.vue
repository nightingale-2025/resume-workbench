<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight, ChartNoAxesColumn } from 'lucide-vue-next'
import { buckets, palette, type Dimension } from '../utils/workspace'
import type { JobPosting } from '../types/job'
const props = defineProps<{
  jobs: JobPosting[]
  by: Dimension
  title: string
  ring?: boolean
  limit?: number
  more?: boolean
}>()
defineEmits<{ filter: [key: Dimension, term: string]; expand: [] }>()
const data = computed(() => {
  const items = buckets(props.jobs, props.by)
  let start = 0
  return items.slice(0, props.limit || items.length).map(({ count, label }, i) => {
    const portion = (count / Math.max(props.jobs.length, 1)) * 100
    const part = { label, count, portion, start, color: palette[i % palette.length] }
    start += portion
    return part
  })
})
</script>
<template>
  <section class="panel distribution" :class="{ round: ring }">
    <div class="panel-head">
      <h2>{{ title }}</h2>
      <button v-if="more" class="sub-link" @click="$emit('expand')">查看全部 <ChevronRight /></button
      ><span v-else>{{ by === 'skill' ? '岗位数' : '占比' }}</span>
    </div>
    <div v-if="!data.length" class="nothing">
      <ChartNoAxesColumn />{{ jobs.length ? '暂无相关数据' : '收录岗位后可查看统计' }}
    </div>
    <div v-else class="chart-area">
      <div class="donut" v-if="ring">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle
            v-for="entry in data"
            :key="entry.label"
            cx="60"
            cy="60"
            r="50"
            pathLength="100"
            fill="none"
            stroke-width="15"
            :stroke="entry.color"
            :stroke-dasharray="(data.length > 1 ? Math.max(0.1, entry.portion - 0.65) : 100) + ' 100'"
            :stroke-dashoffset="-entry.start"
            transform="rotate(-90 60 60)"
          />
        </svg>
        <div>
          <b>{{ jobs.length }}</b
          ><span>岗位</span>
        </div>
      </div>
      <div class="legend">
        <button
          v-for="(item, index) in data"
          :key="item.label"
          @click="$emit('filter', by, item.label)"
          :title="'查看' + item.label + '相关岗位'"
        >
          <i v-if="ring" :style="{ background: item.color }"></i>
          <span v-if="by === 'skill'" class="rank">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="bar-name">{{ item.label }}</span>
          <span v-if="!ring" class="track"
            ><i
              :style="{
                background: by === 'skill' ? '#567df7' : item.color,
                width: (100 * item.count) / data[0].count + '%',
              }"
            ></i
          ></span>
          <b>{{ item.count }}</b
          ><span v-if="!more && by !== 'skill'" class="percent">{{ Math.round(item.portion) }}%</span>
        </button>
      </div>
    </div>
  </section>
</template>
