import { useMemo, useState } from 'react'

import type { PlanRequest, Shop } from '../types/api'

interface PlanFormProps {
  isSubmitting: boolean
  onSubmit: (request: PlanRequest) => Promise<void>
}

const defaultState = {
  budget: '75',
  numPeople: '4',
  shop: 'tesco' as Shop,
  dietaryPreferences: '',
  days: '7',
}

export function PlanForm({ isSubmitting, onSubmit }: PlanFormProps) {
  const [budget, setBudget] = useState(defaultState.budget)
  const [numPeople, setNumPeople] = useState(defaultState.numPeople)
  const [shop, setShop] = useState<Shop>(defaultState.shop)
  const [dietaryPreferences, setDietaryPreferences] = useState(defaultState.dietaryPreferences)
  const [days, setDays] = useState(defaultState.days)

  const parsedPreferences = useMemo(
    () => dietaryPreferences.split(',').map((item) => item.trim()).filter(Boolean),
    [dietaryPreferences],
  )

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onSubmit({
      budget_gbp: Number(budget),
      num_people: Number(numPeople),
      shop,
      dietary_preferences: parsedPreferences,
      days: Number(days),
    })
  }

  return (
    <form className="plan-form" onSubmit={handleSubmit}>
      <div className="field-grid">
        <label className="field">
          <span>Budget (GBP)</span>
          <input
            min="20"
            step="1"
            type="number"
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
            required
          />
        </label>

        <label className="field">
          <span>People</span>
          <input
            min="1"
            max="12"
            type="number"
            value={numPeople}
            onChange={(event) => setNumPeople(event.target.value)}
            required
          />
        </label>

        <label className="field">
          <span>Shop</span>
          <select value={shop} onChange={(event) => setShop(event.target.value as Shop)}>
            <option value="tesco">Tesco</option>
            <option value="sainsburys">Sainsbury&apos;s</option>
          </select>
        </label>

        <label className="field">
          <span>Days</span>
          <input
            min="1"
            max="14"
            type="number"
            value={days}
            onChange={(event) => setDays(event.target.value)}
            required
          />
        </label>
      </div>

      <label className="field">
        <span>Dietary preferences</span>
        <input
          placeholder="Vegetarian, high protein, low dairy"
          type="text"
          value={dietaryPreferences}
          onChange={(event) => setDietaryPreferences(event.target.value)}
        />
      </label>

      <button className="primary-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? 'Planning meals...' : 'Create meal plan'}
      </button>
    </form>
  )
}

