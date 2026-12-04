<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="isOpen" class="modal-overlay" @click="close">
        <div class="modal-container po-modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title">{{ mode === 'view' ? 'Purchase Order' : 'Create Purchase Order' }}</h3>
            <button class="close-button" @click="close">
              <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <path d="M15 5L5 15M5 5L15 15" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
              </svg>
            </button>
          </div>

          <div class="modal-body">
            <!-- Backlog item summary -->
            <div v-if="backlogItem" class="item-summary">
              <div class="summary-name">{{ backlogItem.item_name }}</div>
              <div class="summary-meta">SKU: {{ backlogItem.item_sku }}</div>
              <div class="summary-meta">
                Needed: {{ backlogItem.quantity_needed }} | Available: {{ backlogItem.quantity_available }}
              </div>
            </div>

            <div v-if="error" class="error">{{ error }}</div>

            <!-- View mode -->
            <template v-if="mode === 'view'">
              <div v-if="loading" class="state-message">Loading purchase order...</div>
              <div v-else-if="existingPO" class="po-details">
                <div class="detail-row">
                  <span class="detail-label">Supplier</span>
                  <span class="detail-value">{{ existingPO.supplier_name }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Quantity</span>
                  <span class="detail-value">{{ existingPO.quantity }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Unit Cost</span>
                  <span class="detail-value">{{ formatMoney(existingPO.unit_cost) }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Expected Delivery</span>
                  <span class="detail-value">{{ existingPO.expected_delivery_date }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Status</span>
                  <span class="status-badge" :class="statusClass(existingPO.status)">{{ existingPO.status }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Created</span>
                  <span class="detail-value">{{ existingPO.created_date }}</span>
                </div>
                <div class="detail-row">
                  <span class="detail-label">Notes</span>
                  <span class="detail-value">{{ existingPO.notes || 'None' }}</span>
                </div>
              </div>
            </template>

            <!-- Create mode -->
            <form v-else id="po-form" class="po-form" @submit.prevent="handleSubmit">
              <div class="form-group">
                <label for="po-supplier">Supplier</label>
                <input id="po-supplier" v-model="form.supplier_name" type="text" class="po-input" required />
              </div>
              <div class="form-row">
                <div class="form-group">
                  <label for="po-quantity">Quantity</label>
                  <input id="po-quantity" v-model="form.quantity" type="number" min="1" class="po-input" required />
                </div>
                <div class="form-group">
                  <label for="po-unit-cost">Unit Cost</label>
                  <input id="po-unit-cost" v-model="form.unit_cost" type="number" min="0" step="0.01" class="po-input" required />
                </div>
              </div>
              <div class="form-group">
                <label for="po-delivery">Expected Delivery</label>
                <input id="po-delivery" v-model="form.expected_delivery_date" type="date" class="po-input" required />
              </div>
              <div class="form-group">
                <label for="po-notes">Notes</label>
                <textarea id="po-notes" v-model="form.notes" rows="3" class="po-input"></textarea>
              </div>
            </form>
          </div>

          <div class="modal-footer">
            <button type="button" class="btn-secondary" @click="close">
              {{ mode === 'view' ? 'Close' : 'Cancel' }}
            </button>
            <button
              v-if="mode !== 'view'"
              type="submit"
              form="po-form"
              class="btn-primary"
              :disabled="!canSubmit"
            >
              {{ loading ? 'Creating...' : 'Create Purchase Order' }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script>
import { ref, computed, watch } from 'vue'
import { api } from '../api'

const emptyForm = () => ({
  supplier_name: '',
  quantity: '',
  unit_cost: '',
  expected_delivery_date: '',
  notes: ''
})

export default {
  name: 'PurchaseOrderModal',
  props: {
    isOpen: {
      type: Boolean,
      required: true
    },
    backlogItem: {
      type: Object,
      default: null
    },
    mode: {
      type: String,
      default: 'create'
    }
  },
  emits: ['close', 'po-created'],
  setup(props, { emit }) {
    const form = ref(emptyForm())
    const loading = ref(false)
    const error = ref(null)
    const existingPO = ref(null)

    const canSubmit = computed(() => {
      const f = form.value
      return !loading.value &&
        !!props.backlogItem &&
        !!f.supplier_name.trim() &&
        f.quantity !== '' && f.quantity !== null &&
        f.unit_cost !== '' && f.unit_cost !== null &&
        !!f.expected_delivery_date
    })

    const close = () => emit('close')

    const formatMoney = (value) => {
      const num = Number(value)
      if (isNaN(num)) return '-'
      return num.toLocaleString('en-US', { style: 'currency', currency: 'USD' })
    }

    const statusClass = (status) => {
      const map = { delivered: 'green', ordered: 'blue', pending: 'yellow', cancelled: 'red' }
      return map[String(status).toLowerCase()] || 'blue'
    }

    const initCreate = () => {
      form.value = emptyForm()
      error.value = null
      if (props.backlogItem) {
        // Default to the shortage; never below zero if stock already covers the need
        form.value.quantity = Math.max(
          0,
          props.backlogItem.quantity_needed - props.backlogItem.quantity_available
        )
      }
    }

    const loadExisting = async () => {
      existingPO.value = null
      error.value = null
      if (!props.backlogItem) return
      loading.value = true
      try {
        existingPO.value = await api.getPurchaseOrderByBacklogItem(props.backlogItem.id)
      } catch (err) {
        // A 404 simply means no PO exists yet for this backlog item
        error.value = err?.response?.status === 404
          ? 'No purchase order found for this item.'
          : 'Failed to load purchase order.'
        console.error('Load purchase order error:', err)
      } finally {
        loading.value = false
      }
    }

    const handleSubmit = async () => {
      if (!canSubmit.value) return
      loading.value = true
      error.value = null
      try {
        const po = await api.createPurchaseOrder({
          backlog_item_id: props.backlogItem.id,
          supplier_name: form.value.supplier_name,
          quantity: Number(form.value.quantity),
          unit_cost: Number(form.value.unit_cost),
          expected_delivery_date: form.value.expected_delivery_date,
          notes: form.value.notes || null
        })
        emit('po-created', po)
        form.value = emptyForm()
      } catch (err) {
        error.value = err?.response?.data?.detail
          ? String(err.response.data.detail)
          : 'Failed to create purchase order.'
        console.error('Create purchase order error:', err)
      } finally {
        loading.value = false
      }
    }

    // Only (re)initialize when the modal opens (or mode changes while open)
    watch(
      () => [props.isOpen, props.mode],
      ([open]) => {
        if (!open) return
        if (props.mode === 'view') {
          loadExisting()
        } else {
          loading.value = false
          initCreate()
        }
      },
      { immediate: true }
    )

    return {
      form,
      loading,
      error,
      existingPO,
      canSubmit,
      close,
      formatMoney,
      statusClass,
      handleSubmit
    }
  }
}
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-container {
  background: white;
  border-radius: 12px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
  width: 90%;
  max-width: 560px;
  max-height: 85vh;
  display: flex;
  flex-direction: column;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 1.5rem 2rem;
  border-bottom: 2px solid #e2e8f0;
}

.modal-title {
  font-size: 1.5rem;
  font-weight: 600;
  color: #0f172a;
  margin: 0;
}

.close-button {
  background: none;
  border: none;
  color: #64748b;
  cursor: pointer;
  padding: 0.5rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  transition: all 0.2s ease;
}

.close-button:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.modal-body {
  padding: 2rem;
  overflow-y: auto;
  flex: 1;
}

.modal-footer {
  padding: 1.5rem 2rem;
  border-top: 2px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 1rem;
}

.btn-secondary {
  padding: 0.75rem 1.5rem;
  background: #f1f5f9;
  color: #475569;
  border: none;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-secondary:hover {
  background: #e2e8f0;
}

.btn-primary {
  padding: 0.75rem 1.5rem;
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-primary:hover:not(:disabled) {
  background: #1e293b;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.item-summary {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 1rem 1.25rem;
  margin-bottom: 1.5rem;
}

.summary-name {
  font-weight: 600;
  color: #0f172a;
  margin-bottom: 0.25rem;
}

.summary-meta {
  font-size: 0.875rem;
  color: #64748b;
}

.error {
  background: #fee2e2;
  color: #991b1b;
  border-radius: 8px;
  padding: 0.75rem 1rem;
  margin-bottom: 1rem;
  font-size: 0.875rem;
}

.state-message {
  text-align: center;
  padding: 2rem;
  color: #64748b;
}

.po-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.form-row {
  display: flex;
  gap: 1rem;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  flex: 1;
}

label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #475569;
}

.po-input {
  padding: 0.75rem;
  border: 2px solid #e2e8f0;
  border-radius: 8px;
  font-size: 0.95rem;
  transition: border-color 0.2s ease;
  font-family: inherit;
}

.po-input:focus {
  outline: none;
  border-color: #64748b;
}

.po-details {
  display: flex;
  flex-direction: column;
}

.detail-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
  padding: 0.75rem 0;
  border-bottom: 1px solid #e2e8f0;
}

.detail-row:last-child {
  border-bottom: none;
}

.detail-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
}

.detail-value {
  color: #0f172a;
  text-align: right;
}

.status-badge {
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: capitalize;
  padding: 0.25rem 0.625rem;
  border-radius: 4px;
}

.status-badge.green {
  background: #d1fae5;
  color: #065f46;
}

.status-badge.blue {
  background: #dbeafe;
  color: #1e40af;
}

.status-badge.yellow {
  background: #fed7aa;
  color: #92400e;
}

.status-badge.red {
  background: #fecaca;
  color: #991b1b;
}

/* Modal transitions */
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.3s ease;
}

.modal-enter-active .modal-container,
.modal-leave-active .modal-container {
  transition: transform 0.3s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from .modal-container,
.modal-leave-to .modal-container {
  transform: scale(0.9);
}
</style>
