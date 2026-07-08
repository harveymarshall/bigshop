import type { MealPlan } from '../types/api'

interface MealPlanViewProps {
  mealPlan: MealPlan
}

export function MealPlanView({ mealPlan }: MealPlanViewProps) {
  return (
    <section className="panel">
      <div className="panel-header">
        <h2>Meal plan</h2>
        <p>{mealPlan.meals.length} dinners planned</p>
      </div>
      <div className="meal-grid">
        {mealPlan.meals.map((meal) => (
          <article className="meal-card" key={`${meal.day}-${meal.name}`}>
            <div className="meal-card-top">
              <span className="badge">Day {meal.day}</span>
              <span className="muted">Serves {meal.servings}</span>
            </div>
            <h3>{meal.name}</h3>
            <p className="cost">Est. £{meal.estimated_cost_gbp.toFixed(2)}</p>
            <ul className="ingredients">
              {meal.ingredients.map((ingredient) => (
                <li key={`${meal.day}-${ingredient.ingredient}`}>
                  {ingredient.ingredient} · {ingredient.quantity} {ingredient.unit}
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </section>
  )
}

