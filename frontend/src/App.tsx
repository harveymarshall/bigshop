import { useState } from 'react'

import './App.css'
import { createMealPlan } from './api/client'
import { CartView } from './components/CartView'
import { MealPlanView } from './components/MealPlanView'
import { PlanForm } from './components/PlanForm'
import { ShoppingListView } from './components/ShoppingListView'
import type { PlanRequest, PlanResult } from './types/api'

function App() {
  const [result, setResult] = useState<PlanResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(request: PlanRequest) {
    try {
      setIsSubmitting(true)
      setError(null)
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

      {error ? <p className="error-banner">{error}</p> : null}

      {result ? (
        <div className="results-layout">
          <MealPlanView mealPlan={result.meal_plan} />
          <ShoppingListView shoppingList={result.shopping_list} />
          <CartView cart={result.cart} />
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
