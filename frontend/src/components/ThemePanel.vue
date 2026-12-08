<script setup lang="ts">
import type { ResumeDetail, TemplatePresetMeta, ThemeConfig } from '../types/resume'

defineProps<{
  templates: TemplatePresetMeta[]
  presetColors: Array<{ label: string; value: string }>
  currentResume: ResumeDetail | null
}>()

const emit = defineEmits<{
  (e: 'switch-template', tpl: TemplatePresetMeta): void
  (e: 'update-theme', patch: Partial<ThemeConfig>): void
}>()
</script>

<template>
  <aside
    class="no-print border-l border-slate-200 bg-white p-4 space-y-5 overflow-y-auto max-h-[calc(100vh-56px)]"
  >
    <div>
      <h2 class="text-xs font-bold text-slate-800 uppercase tracking-wider mb-2.5">
        预设简历模板（{{ templates.length }} 套）
      </h2>
      <div class="space-y-2">
        <button
          v-for="tpl in templates"
          :key="tpl.id"
          type="button"
          :disabled="!currentResume"
          class="w-full text-left rounded-xl border p-2.5 transition-all"
          :class="
            currentResume?.template_id === tpl.id
              ? 'border-blue-600 bg-blue-50/60 ring-2 ring-blue-100'
              : 'border-slate-200 hover:border-slate-300'
          "
          @click="emit('switch-template', tpl)"
        >
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5">
              <span
                class="inline-block h-3 w-3 rounded-xs shrink-0"
                :style="{ backgroundColor: tpl.defaultColor }"
              />
              <span
                v-if="tpl.accentColor"
                class="inline-block h-3 w-1.5 rounded-xs shrink-0 -ml-1"
                :style="{ backgroundColor: tpl.accentColor }"
              />
              <span class="text-xs font-semibold text-slate-900">{{ tpl.name }}</span>
            </div>
            <span class="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
              {{ tpl.badge }}
            </span>
          </div>
          <div class="text-[11px] text-slate-500 mt-1 leading-snug">{{ tpl.desc }}</div>
        </button>
      </div>
    </div>

    <div v-if="currentResume" class="space-y-4 border-t border-slate-200 pt-4">
      <h2 class="text-xs font-bold text-slate-800 uppercase tracking-wider">主题外观微调</h2>

      <label class="flex items-center justify-between text-xs text-slate-700 cursor-pointer">
        <span>显示证件照占位框</span>
        <input
          type="checkbox"
          :checked="currentResume.theme_config.showPhoto !== false"
          class="rounded border-slate-300"
          @change="emit('update-theme', { showPhoto: ($event.target as HTMLInputElement).checked })"
        />
      </label>

      <div>
        <label class="block text-xs text-slate-600 mb-1.5">主题主色调</label>
        <div class="flex items-center gap-2">
          <button
            v-for="c in presetColors"
            :key="c.value"
            type="button"
            class="h-7 w-7 rounded-full border-2 transition-transform"
            :style="{ backgroundColor: c.value }"
            :class="
              currentResume.theme_config.primaryColor === c.value
                ? 'border-slate-900 scale-110'
                : 'border-transparent'
            "
            :title="c.label"
            @click="emit('update-theme', { primaryColor: c.value })"
          />
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-600 mb-1.5">正文字号档位</label>
        <div class="grid grid-cols-3 gap-1.5 text-xs">
          <button
            v-for="scale in (['compact', 'normal', 'relaxed'] as const)"
            :key="scale"
            type="button"
            class="rounded-lg border py-1.5 font-medium"
            :class="
              currentResume.theme_config.fontSizeScale === scale
                ? 'border-blue-600 bg-blue-50 text-blue-700'
                : 'border-slate-200 text-slate-600'
            "
            @click="emit('update-theme', { fontSizeScale: scale })"
          >
            {{ scale === 'compact' ? '紧凑' : scale === 'normal' ? '标准' : '宽松' }}
          </button>
        </div>
      </div>

      <div>
        <label class="block text-xs text-slate-600 mb-1">
          页边距：{{ currentResume.theme_config.pageMarginMm }} mm
        </label>
        <input
          type="range"
          min="8"
          max="22"
          :value="currentResume.theme_config.pageMarginMm"
          class="w-full"
          @change="
            emit('update-theme', { pageMarginMm: Number(($event.target as HTMLInputElement).value) })
          "
        />
      </div>
    </div>

    <div class="rounded-xl bg-slate-50 border border-slate-200 p-3 text-[11px] text-slate-600 space-y-1">
      <div class="font-semibold text-slate-800">交互使用提示</div>
      <p>1. 直接将左侧经历卡片拖入中间 A4 画布；</p>
      <p>2. 画布内可拖拽调整同板块经历排序，悬浮可局部覆写本岗位描述；</p>
      <p>3. 点击顶部“本地脱敏给 AI”可纯本地完成隐私脱敏与差异对比。</p>
    </div>
  </aside>
</template>
