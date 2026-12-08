<script setup lang="ts">
defineProps<{
  tpl: string
  primaryColor: string
  label: string
  enLabel?: string
}>()
</script>

<template>
  <!-- 1. capsule 胶囊蓝灰 -->
  <div v-if="tpl === 'capsule'" class="flex-1 flex items-center gap-2 relative">
    <span
      class="rounded-full px-4 py-0.5 text-xs font-semibold text-white tracking-wider shrink-0"
      :style="{ backgroundColor: primaryColor }"
    >
      {{ label }}
    </span>
    <div class="flex-1 h-px bg-slate-300" />
  </div>

  <!-- 2. ribbon 折角蓝金 -->
  <div v-else-if="tpl === 'ribbon'" class="flex-1 flex items-end relative">
    <span
      class="px-4 py-1 pr-7 text-xs font-semibold text-white tracking-wider shrink-0"
      :style="{
        backgroundColor: primaryColor,
        clipPath: 'polygon(0 0, 86% 0, 100% 100%, 0 100%)',
      }"
    >
      {{ label }}
    </span>
    <div class="flex-1 h-px bg-slate-400" />
  </div>

  <!-- 3. classic 极简学院线条 <<< -->
  <div
    v-else-if="tpl === 'classic'"
    class="flex-1 border-b pb-1"
    :style="{ borderColor: primaryColor }"
  >
    <h2 class="text-sm font-bold tracking-wider" :style="{ color: primaryColor }">
      &lt;&lt;&lt;&nbsp; {{ label }}
    </h2>
  </div>

  <!-- 4. modern 深栏中英双语 -->
  <div
    v-else-if="tpl === 'modern'"
    class="flex-1 border-b border-slate-300 pb-1 flex items-baseline gap-2"
  >
    <h2 class="text-[15px] font-bold" :style="{ color: primaryColor }">{{ label }}</h2>
    <span v-if="enLabel" class="text-xs text-slate-400">/ {{ enLabel }}</span>
  </div>

  <!-- 5. sidebar 左竖条圆角标签 -->
  <div v-else-if="tpl === 'sidebar'" class="flex-1 border-b border-slate-300 pb-1">
    <span
      class="inline-block rounded-xs px-3 py-0.5 text-xs font-semibold text-white tracking-wider"
      :style="{ backgroundColor: primaryColor }"
    >
      {{ label }}
    </span>
  </div>

  <!-- 6. stripe 双竖杠灰底条 -->
  <div v-else class="flex-1 flex items-center bg-slate-100">
    <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
    <span class="w-1 h-6 mr-0.5" :style="{ backgroundColor: primaryColor }" />
    <span
      class="px-4 py-1 text-xs font-semibold text-white tracking-wider"
      :style="{ backgroundColor: primaryColor }"
    >
      {{ label }}
    </span>
  </div>
</template>
