<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div v-if="successMessage" class="success-banner">{{ successMessage }}</div>

      <div class="card budget-card">
        <div class="budget-row">
          <label class="budget-label" for="budget-slider">{{ t('restocking.budgetLabel') }}</label>
          <div class="budget-value">{{ formatCurrency(budget, currentCurrency) }}</div>
        </div>
        <input
          id="budget-slider"
          v-model.number="budget"
          type="range"
          class="budget-slider"
          min="0"
          :max="maxBudget"
          :step="step"
        />
        <div class="budget-scale">
          <span>{{ formatCurrency(0, currentCurrency) }}</span>
          <span>{{ formatCurrency(maxBudget, currentCurrency) }}</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.selectedTitle') }}</div>
          <div class="stat-value">{{ t('restocking.selectedCount', { count: checkedRows.length }) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.allocated') }}</div>
          <div class="stat-value">{{ formatCurrency(allocated, currentCurrency) }}</div>
        </div>
        <div :class="['stat-card', remaining < 0 ? 'danger' : 'warning']">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ formatCurrency(remaining, currentCurrency) }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendedTitle') }}</h3>
          <button class="place-order-btn" :disabled="!canPlaceOrder" @click="placeOrder">
            {{ t('restocking.placeOrder') }}
          </button>
        </div>
        <div v-if="!candidates.length || !checkedRows.length" class="empty-note">
          {{ t('restocking.noRecommendations') }}
        </div>
        <div v-if="candidates.length" class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.include') }}</th>
                <th>{{ t('restocking.table.item') }}</th>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.currentDemand') }}</th>
                <th>{{ t('restocking.table.forecastedDemand') }}</th>
                <th>{{ t('restocking.table.qty') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineTotal') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in candidates" :key="row.id">
                <td>
                  <input
                    v-model="checkedIds"
                    type="checkbox"
                    :value="row.id"
                    :aria-label="t('restocking.include')"
                  />
                </td>
                <td>{{ row.item_name }}</td>
                <td><strong>{{ row.item_sku }}</strong></td>
                <td>
                  <span :class="['badge', row.trend]">{{ t(`trends.${row.trend}`) }}</span>
                </td>
                <td>{{ row.current_demand }}</td>
                <td>{{ row.forecasted_demand }}</td>
                <td><strong>{{ row.qty }}</strong></td>
                <td>{{ formatCurrency(row.unit_cost, currentCurrency) }}</td>
                <td><strong>{{ formatCurrency(row.lineCost, currentCurrency) }}</strong></td>
                <td>{{ row.lead_time_days }} {{ t('restocking.days') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

const TREND_PRIORITY = { increasing: 0, stable: 1, decreasing: 2 }
const MS_PER_DAY = 86400000

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const successMessage = ref('')
    const forecasts = ref([])
    const budget = ref(0)
    const checkedIds = ref([])
    const step = 500

    // Candidates: items whose forecasted demand exceeds current demand.
    // Sorted trend-first (increasing, stable, decreasing), then largest gap first.
    const candidates = computed(() => {
      return forecasts.value
        .map(f => {
          const qty = Math.max(0, f.forecasted_demand - f.current_demand)
          return { ...f, qty, lineCost: qty * f.unit_cost }
        })
        .filter(row => row.qty > 0)
        .sort((a, b) => {
          const byTrend = (TREND_PRIORITY[a.trend] ?? 3) - (TREND_PRIORITY[b.trend] ?? 3)
          return byTrend !== 0 ? byTrend : b.qty - a.qty
        })
    })

    // Slider max: total cost of every candidate, rounded up to the nearest 1000
    const maxBudget = computed(() => {
      const total = candidates.value.reduce((sum, row) => sum + row.lineCost, 0)
      return Math.ceil(total / 1000) * 1000
    })

    // Greedy allocation in priority order. An item that doesn't fit in the remaining
    // budget is skipped (not a stop condition) so cheaper, lower-priority items
    // can still use up the leftover budget.
    const recommendedIds = computed(() => {
      const ids = []
      let running = 0
      for (const row of candidates.value) {
        if (running + row.lineCost <= budget.value) {
          ids.push(row.id)
          running += row.lineCost
        }
      }
      return ids
    })

    // Reset the user's manual selection to the greedy recommendation whenever the budget moves
    watch(budget, () => {
      checkedIds.value = [...recommendedIds.value]
    })

    // Clear the success banner once the user changes the budget or selection
    watch([budget, checkedIds], () => {
      if (successMessage.value) successMessage.value = ''
    })

    const checkedRows = computed(() => candidates.value.filter(row => checkedIds.value.includes(row.id)))
    const allocated = computed(() => checkedRows.value.reduce((sum, row) => sum + row.lineCost, 0))
    const remaining = computed(() => budget.value - allocated.value)
    const canPlaceOrder = computed(() => checkedRows.value.length > 0 && allocated.value <= budget.value)

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
        // Start at ~50% of the max budget, snapped to the slider step
        const initial = Math.round((maxBudget.value * 0.5) / step) * step
        if (initial === budget.value) {
          checkedIds.value = [...recommendedIds.value]
        } else {
          budget.value = initial // triggers the watcher
        }
      } catch (err) {
        error.value = 'Failed to load demand forecasts: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (!canPlaceOrder.value) return
      try {
        const now = new Date()
        // The order is only complete once the slowest item arrives, so use the max lead time
        const maxLeadDays = Math.max(...checkedRows.value.map(row => row.lead_time_days))
        const expected = new Date(now.getTime() + maxLeadDays * MS_PER_DAY)

        await api.createOrder({
          customer: 'Internal Restock',
          items: checkedRows.value.map(row => ({
            sku: row.item_sku,
            name: row.item_name,
            quantity: row.qty,
            unit_price: row.unit_cost
          })),
          total_value: allocated.value,
          order_date: now.toISOString(),
          expected_delivery: expected.toISOString(),
          status: 'Submitted'
        })

        error.value = null
        // Clear the selection so the identical order can't be re-submitted immediately
        // (Place Order requires at least one checked row, so it disables).
        checkedIds.value = []
        // Let the clear-on-change watcher flush for the reset above, then show the
        // banner so it isn't immediately cleared by that same watcher.
        await nextTick()
        successMessage.value = t('restocking.orderPlaced')
      } catch (err) {
        successMessage.value = ''
        error.value = 'Failed to place order: ' + err.message
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      currentCurrency,
      formatCurrency,
      loading,
      error,
      successMessage,
      budget,
      step,
      maxBudget,
      candidates,
      checkedIds,
      checkedRows,
      allocated,
      remaining,
      canPlaceOrder,
      placeOrder
    }
  }
}
</script>

<style scoped>
.budget-card {
  padding: 1.5rem;
  margin-bottom: 1.5rem;
}

.budget-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 1rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
  accent-color: #3b82f6;
  cursor: pointer;
}

.budget-scale {
  display: flex;
  justify-content: space-between;
  margin-top: 0.5rem;
  font-size: 0.75rem;
  color: #64748b;
}

.place-order-btn {
  padding: 0.5rem 1.25rem;
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.success-banner {
  background: #d1fae5;
  border: 1px solid #10b981;
  color: #065f46;
  border-radius: 8px;
  padding: 0.75rem 1rem;
  margin-bottom: 1.5rem;
  font-size: 0.875rem;
  font-weight: 500;
}

.empty-note {
  padding: 1rem 1.5rem;
  color: #64748b;
  font-size: 0.875rem;
}
</style>
