import type { CartResult } from '../types/api'

interface CartViewProps {
  cart: CartResult
}

export function CartView({ cart }: CartViewProps) {
  const budgetRatio = Math.min(100, Math.round((cart.total_gbp / cart.budget_gbp) * 100))

  return (
    <section className="panel">
      <div className="panel-header">
        <div>
          <h2>Budget check</h2>
          <p>{cart.within_budget ? 'Within budget' : 'Over budget'}</p>
        </div>
        <div className="budget-summary">
          <strong>£{cart.total_gbp.toFixed(2)}</strong>
          <span>of £{cart.budget_gbp.toFixed(2)}</span>
        </div>
      </div>

      <div className="budget-bar" aria-hidden="true">
        <div
          className={`budget-bar-fill ${cart.within_budget ? 'ok' : 'over'}`}
          style={{ width: `${budgetRatio}%` }}
        />
      </div>

      <div className="cart-table">
        {cart.line_items.map((lineItem) => (
          <div className="cart-row" key={`${lineItem.ingredient}-${lineItem.product_id}`}>
            <div>
              <p className="cart-title">{lineItem.ingredient}</p>
              <p className="muted">{lineItem.name}</p>
              {lineItem.substitution_note ? <p className="note">{lineItem.substitution_note}</p> : null}
            </div>
            <div className="cart-prices">
              <span>
                £{lineItem.price_gbp.toFixed(2)} x {lineItem.qty}
              </span>
              <strong>£{lineItem.total_gbp.toFixed(2)}</strong>
            </div>
          </div>
        ))}
      </div>

      {cart.notes.length > 0 ? (
        <ul className="notes-list">
          {cart.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

