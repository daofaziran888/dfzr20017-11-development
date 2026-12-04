import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- 底本选用 ----

export type DocumentCandidate = {
  id: number
  文献标题: string
  文献类型: string
  索引编号: string
  使用资格: string
  编目状态: string
  可选用: boolean
}

export async function listDocumentCandidates(
  title: string,
  docType = '',
): Promise<DocumentCandidate[]> {
  const query = new URLSearchParams({ title })
  if (docType) query.set('doc_type', docType)
  const response = await request(`/api/business/document-candidates?${query}`)
  if (!response.ok) throw new Error('同题文献检索失败')
  return await response.json()
}

export async function createSelectionSlip(
  values: Record<string, string | number>,
): Promise<ActionResult> {
  const response = await request('/api/business/selection-slips', {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function correctDocumentIndex(
  id: number,
  newIndex: string,
): Promise<ActionResult> {
  const response = await request(`/api/business/documentation/${id}/correct-index`, {
    method: 'POST',
    body: JSON.stringify({ new_index: newIndex }),
  })
  return await response.json()
}

export async function adjustDocumentEligibility(
  id: number,
  eligibility: string,
): Promise<ActionResult> {
  const response = await request(`/api/business/documentation/${id}/eligibility`, {
    method: 'POST',
    body: JSON.stringify({ eligibility }),
  })
  return await response.json()
}
