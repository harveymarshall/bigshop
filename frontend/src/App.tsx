import { useEffect, useState } from 'react'

import './App.css'
import { createMealPlan, fetchToolingHealth } from './api/client'
import { CartView } from './components/CartView'
import { MealPlanView } from './components/MealPlanView'
import { PlanForm } from './components/PlanForm'
import { ShoppingListView } from './components/ShoppingListView'
import type { PlanRequest, PlanResult, ToolingHealth } from './types/api'

function App() {
  const [result, setResult] = useState<PlanResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [toolingHealth, setToolingHealth] = useState<ToolingHealth | null>(null)
  const [toolingError, setToolingError] = useState<string | null>(null)
  const [acceptedClosestMatch, setAcceptedClosestMatch] = useState(false)

  useEffect(() => {
    async function loadToolingHealth() {
      try {
        const health = await fetchToolingHealth()
        setToolingHealth(health)
        setToolingError(null)
      } catch (healthError) {
        setToolingError(healthError instanceof Error ? healthError.message : 'Tooling health check failed')
      }
    }

    void loadToolingHealth()
  }, [])

  async function handleSubmit(request: PlanRequest) {
    try {
      setIsSubmitting(true)
      setError(null)
      setAcceptedClosestMatch(false)
      const planResult = await createMealPlan(request)
      setResult(planResult)
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : 'Request failed')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="app-shell">
      <section className="hero-panel">
        <div>
          <p className="eyebrow">Bigshop</p>
          <h1>Meal Shop Agent</h1>
          <p className="hero-copy">
            Turn a weekly budget, party size, and supermarket choice into a meal plan, shopping
            list, and costed cart.
          </p>
        </div>
        <div className="provider-pill">{result ? `Planner: ${result.provider}` : 'Planner ready'}</div>
      </section>

      <PlanForm isSubmitting={isSubmitting} onSubmit={handleSubmit} />

      {toolingHealth ? (
        <section className="tooling-panel">
          <h3>Tooling readiness</h3>
          <p>
            Planner mode: {toolingHealth.planner_mode} |{' '}
            Live grocery mode: {toolingHealth.require_live_grocery ? 'required' : 'optional'} | Browser fallback:{' '}
            {toolingHealth.browser_enabled ? 'enabled' : 'disabled'}
          </p>
          <ul className="notes-list">
            {Object.entries(toolingHealth.grocery_cli).map(([shop, status]) => (
              <li key={shop}>
                <strong>{shop}</strong>: {status.status} - {status.detail}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {toolingError ? <p className="error-banner">{toolingError}</p> : null}

      {error ? <p className="error-banner">{error}</p> : null}

      {result ? (
        <div className="results-layout">
          <MealPlanView mealPlan={result.meal_plan} />
          <ShoppingListView shoppingList={result.shopping_list} />
          <CartView
            cart={result.cart}
            budgetFit={result.budget_fit}
            acceptedClosestMatch={acceptedClosestMatch}
            onAcceptClosestMatch={() => setAcceptedClosestMatch(true)}
            onAdjustAndRetry={() => {
              setResult(null)
              setAcceptedClosestMatch(false)
              window.scrollTo({ top: 0, behavior: 'smooth' })
            }}
          />
        </div>
      ) : (
        <section className="empty-state">
          <h2>Start with the basics</h2>
          <p>Choose a budget, group size, and shop to generate the first weekly plan.</p>
        </section>
      )}
    </main>
  )
}

export default App
