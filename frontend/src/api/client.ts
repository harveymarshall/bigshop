import type { PlanRequest, PlanResult, ToolingHealth } from '../types/api'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export async function createMealPlan(payload: PlanRequest): Promise<PlanResult> {
  const response = await fetch(`${API_BASE_URL}/api/plan`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  })

  if (!response.ok) {
    let detail = ''
    try {
      const body = (await response.json()) as { detail?: string }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        detail = body.detail
      }
    } catch {
      // Ignore parse failures and fall back to status-only message.
    }
    throw new Error(detail || `Request failed with status ${response.status}`)
  }

  return response.json() as Promise<PlanResult>
}

export async function fetchToolingHealth(): Promise<ToolingHealth> {
  const response = await fetch(`${API_BASE_URL}/api/tooling/health`)
  if (!response.ok) {
    throw new Error(`Tooling check failed with status ${response.status}`)
  }
  return response.json() as Promise<ToolingHealth>
}

