import type { BudgetFit, CartResult } from '../types/api'

interface CartViewProps {
  cart: CartResult
  budgetFit?: BudgetFit | null
  acceptedClosestMatch?: boolean
  onAcceptClosestMatch?: () => void
  onAdjustAndRetry?: () => void
}

export function CartView({
  cart,
  budgetFit,
  acceptedClosestMatch = false,
  onAcceptClosestMatch,
  onAdjustAndRetry,
}: CartViewProps) {
  const budgetRatio = Math.min(100, Math.round((cart.total_gbp / cart.budget_gbp) * 100))
  const requiresApproval = Boolean(budgetFit?.requires_user_approval && !acceptedClosestMatch)

  return (
    <section className="panel">
      {requiresApproval ? (
        <div className="budget-approval-banner" role="note" aria-label="Budget approval required">
          <p>
            This is the closest plan we could find. The cart total is <strong>£{cart.total_gbp.toFixed(2)}</strong> of{' '}
            <strong>£{cart.budget_gbp.toFixed(2)}</strong>.
          </p>
          <div className="budget-approval-actions">
            <button
              className="primary-button"
              type="button"
              onClick={onAcceptClosestMatch}
              disabled={!onAcceptClosestMatch}
            >
              Accept plan
            </button>
            <button className="secondary-button" type="button" onClick={onAdjustAndRetry} disabled={!onAdjustAndRetry}>
              Adjust and retry
            </button>
          </div>
        </div>
      ) : null}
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

