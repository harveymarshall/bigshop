import { useMemo, useState } from 'react'

import type { MealType, PlanRequest, Shop } from '../types/api'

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
  mealTypes: ['dinner'] as MealType[],
  repeatBreakfasts: false,
  breakfastRepeatCount: '3',
  repeatLunches: false,
  lunchRepeatCount: '2',
}

const mealTypeOptions: { value: MealType; label: string }[] = [
  { value: 'breakfast', label: 'Breakfast' },
  { value: 'lunch', label: 'Lunch' },
  { value: 'dinner', label: 'Dinner' },
]

export function PlanForm({ isSubmitting, onSubmit }: PlanFormProps) {
  const [budget, setBudget] = useState(defaultState.budget)
  const [numPeople, setNumPeople] = useState(defaultState.numPeople)
  const [shop, setShop] = useState<Shop>(defaultState.shop)
  const [dietaryPreferences, setDietaryPreferences] = useState(defaultState.dietaryPreferences)
  const [days, setDays] = useState(defaultState.days)
  const [mealTypes, setMealTypes] = useState<MealType[]>(defaultState.mealTypes)
  const [repeatBreakfasts, setRepeatBreakfasts] = useState(defaultState.repeatBreakfasts)
  const [breakfastRepeatCount, setBreakfastRepeatCount] = useState(defaultState.breakfastRepeatCount)
  const [repeatLunches, setRepeatLunches] = useState(defaultState.repeatLunches)
  const [lunchRepeatCount, setLunchRepeatCount] = useState(defaultState.lunchRepeatCount)

  const parsedPreferences = useMemo(
    () => dietaryPreferences.split(',').map((item) => item.trim()).filter(Boolean),
    [dietaryPreferences],
  )

  function toggleMealType(mealType: MealType) {
    setMealTypes((currentMealTypes) => {
      if (currentMealTypes.includes(mealType)) {
        const nextMealTypes = currentMealTypes.filter((value) => value !== mealType)
        return nextMealTypes.length > 0 ? nextMealTypes : currentMealTypes
      }
      return [...currentMealTypes, mealType]
    })
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onSubmit({
      budget_gbp: Number(budget),
      num_people: Number(numPeople),
      shop,
      dietary_preferences: parsedPreferences,
      days: Number(days),
      meal_types: mealTypes,
      repeat_breakfasts: repeatBreakfasts,
      breakfast_repeat_count: Number(breakfastRepeatCount),
      repeat_lunches: repeatLunches,
      lunch_repeat_count: Number(lunchRepeatCount),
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

      <fieldset className="field meal-type-fieldset">
        <legend>Meals to include</legend>
        <div className="meal-type-options">
          {mealTypeOptions.map((option) => (
            <label className="meal-type-option" key={option.value}>
              <input
                checked={mealTypes.includes(option.value)}
                onChange={() => toggleMealType(option.value)}
                type="checkbox"
              />
              <span>{option.label}</span>
            </label>
          ))}
        </div>
      </fieldset>

      {mealTypes.includes('breakfast') ? (
        <fieldset className="field repeat-fieldset">
          <legend>Breakfast repetition</legend>
          <label className="meal-type-option">
            <input
              checked={repeatBreakfasts}
              onChange={(event) => setRepeatBreakfasts(event.target.checked)}
              type="checkbox"
            />
            <span>Repeat breakfasts to save budget</span>
          </label>
          {repeatBreakfasts ? (
            <label className="field">
              <span>Repeat each breakfast for</span>
              <input
                min="1"
                max={Number(days)}
                type="number"
                value={breakfastRepeatCount}
                onChange={(event) => setBreakfastRepeatCount(event.target.value)}
                required
              />
              <span className="muted">days</span>
            </label>
          ) : null}
        </fieldset>
      ) : null}

      {mealTypes.includes('lunch') ? (
        <fieldset className="field repeat-fieldset">
          <legend>Lunch repetition</legend>
          <label className="meal-type-option">
            <input
              checked={repeatLunches}
              onChange={(event) => setRepeatLunches(event.target.checked)}
              type="checkbox"
            />
            <span>Repeat lunches to save budget</span>
          </label>
          {repeatLunches ? (
            <label className="field">
              <span>Repeat each lunch for</span>
              <input
                min="1"
                max={Number(days)}
                type="number"
                value={lunchRepeatCount}
                onChange={(event) => setLunchRepeatCount(event.target.value)}
                required
              />
              <span className="muted">days</span>
            </label>
          ) : null}
        </fieldset>
      ) : null}

      <button className="primary-button" type="submit" disabled={isSubmitting}>
        {isSubmitting ? 'Planning meals...' : 'Create meal plan'}
      </button>
    </form>
  )
}

