<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate && !isSelection" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="showCreate && isSelection" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitSlip">
        <h3>登记{{ meta.entity }}</h3>
        <p class="modal-hint">先检索同题文献，再在定位结果中按索引编号选用一件已编目的底本。</p>
        <div class="locate-bar">
          <label class="create-field">
            <span>文献标题</span>
            <input v-model="locateTitle" data-testid="locate-title" placeholder="输入文献标题检索同名资料" required />
          </label>
          <label class="create-field">
            <span>文献类型</span>
            <input v-model="locateType" data-testid="locate-type" placeholder="可选，按文献类型过滤" />
          </label>
          <button class="btn" data-testid="locate" type="button" :disabled="locating || !locateTitle.trim()" @click="locateDocuments">
            {{ locating ? '检索中…' : '检索同题文献' }}
          </button>
        </div>
        <div v-if="located" class="table-scroll locate-result"><table class="data-table">
          <thead>
            <tr><th>选用</th><th>文献标题</th><th>索引编号</th><th>文献类型</th><th>使用资格</th><th>编目状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in candidates" :key="item.id" :data-testid="`candidate-${item.id}`" :class="{ 'candidate-disabled': !item.可选用 }">
              <td>
                <input v-model="chosenId" type="radio" name="candidate" :value="item.id"
                       :disabled="!item.可选用" :data-testid="`choose-${item.id}`" />
              </td>
              <td>{{ item.文献标题 }}</td>
              <td>{{ item.索引编号 }}</td>
              <td>{{ item.文献类型 }}</td>
              <td>{{ item.使用资格 }}</td>
              <td>{{ item.编目状态 }}</td>
            </tr>
            <tr v-if="!candidates.length">
              <td colspan="6" class="empty-state">文献档案中没有同名资料</td>
            </tr>
          </tbody>
        </table></div>
        <template v-if="chosen">
          <label v-for="field in ['目标格式', '分辨率', '负责人']" :key="field" class="create-field">
            <span>{{ field }}</span>
            <input v-model="slipExtras[field]" :data-testid="`create-${field}`" />
          </label>
        </template>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating || !chosen">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="noticeMessage" class="notice-text">{{ noticeMessage }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  adjustDocumentEligibility,
  correctDocumentIndex,
  createEntry,
  createSelectionSlip,
  downloadEntries,
  listDocumentCandidates,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { DocumentCandidate } from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const noticeMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

// —— 底本选用单：先检索同题文献，再按索引编号定位已编目底本 ——
const isSelection = meta.key === 'source_selection'
const locateTitle = ref('')
const locateType = ref('')
const locating = ref(false)
const located = ref(false)
const candidates = ref<DocumentCandidate[]>([])
const chosenId = ref<number | null>(null)
const slipExtras = ref<Record<string, string>>({ 目标格式: '', 分辨率: '', 负责人: '' })
const chosen = computed(() => candidates.value.find((item) => item.id === chosenId.value) ?? null)

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  noticeMessage.value = ''
  if (isSelection) {
    locateTitle.value = ''
    locateType.value = ''
    located.value = false
    candidates.value = []
    chosenId.value = null
    slipExtras.value = { 目标格式: '', 分辨率: '', 负责人: '' }
  }
  showCreate.value = true
}

async function locateDocuments() {
  locating.value = true
  errorMessage.value = ''
  try {
    candidates.value = await listDocumentCandidates(locateTitle.value.trim(), locateType.value.trim())
    located.value = true
    chosenId.value = null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '同题文献检索失败'
  } finally {
    locating.value = false
  }
}

async function submitSlip() {
  if (!chosen.value) return
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createSelectionSlip({
      documentation_id: chosen.value.id,
      文献标题: chosen.value.文献标题,
      索引编号: chosen.value.索引编号,
      文献类型: chosen.value.文献类型,
      ...slipExtras.value,
    })
    if (!result.ok) throw new Error(result.message)
    noticeMessage.value = result.message
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    noticeMessage.value = result.message
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    if (meta.key === 'documentation' && action === '更正索引号') {
      const current = String(row['索引编号'] ?? '')
      const newIndex = window.prompt(`将「${row['文献标题']}」的索引编号由 ${current} 更正为：`, current)
      if (newIndex === null) return
      const result = await correctDocumentIndex(Number(row.id), newIndex.trim())
      if (!result.ok) throw new Error(result.message)
      noticeMessage.value = result.message
    } else if (meta.key === 'documentation' && action === '调整使用资格') {
      const current = String(row['使用资格'] || '可用')
      const next = current === '可用' ? '停用' : '可用'
      if (!window.confirm(`将「${row['文献标题']}」的使用资格由「${current}」调整为「${next}」？`)) return
      const result = await adjustDocumentEligibility(Number(row.id), next)
      if (!result.ok) throw new Error(result.message)
      noticeMessage.value = result.message
    } else {
      const result = await applyAction(meta.key, Number(row.id), action)
      if (!result.ok) throw new Error(result.message)
      noticeMessage.value = result.message
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
