import type { ShoppingList } from '../types/api'

interface ShoppingListViewProps {
  shoppingList: ShoppingList
}

function groupByCategory(shoppingList: ShoppingList) {
  return shoppingList.items.reduce<Record<string, typeof shoppingList.items>>((groups, item) => {
    const key = item.category
    if (!groups[key]) {
      groups[key] = []
    }
    groups[key].push(item)
    return groups
  }, {})
}

export function ShoppingListView({ shoppingList }: ShoppingListViewProps) {
  const grouped = groupByCategory(shoppingList)

  return (
    <section className="panel">
      <div className="panel-header">
        <h2>Shopping list</h2>
        <p>{shoppingList.items.length} line items</p>
      </div>
      <div className="category-grid">
        {Object.entries(grouped).map(([category, items]) => (
          <article className="category-card" key={category}>
            <h3>{category}</h3>
            <ul className="shopping-items">
              {items.map((item) => (
                <li key={`${category}-${item.ingredient}`}>
                  <span>{item.ingredient}</span>
                  <strong>
                    {item.quantity} {item.unit}
                  </strong>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </section>
  )
}

