import type { WorkOrder } from "./model";

// Read these native fields through FormData when saving, just like order creation.
export function BillingInputs({ order }: { order: WorkOrder }) {
  return (
    <>
      {order.dc && (
        <label>
          DC Date
          <input
            type="date"
            name="dcDate"
            aria-label={`DC Date for ${order.id}`}
            defaultValue={order.billing.dcDate ?? ""}
          />
        </label>
      )}
      <label>
        Bill Number
        <input
          type="text"
          name="billNumber"
          aria-label={`Bill Number for ${order.id}`}
          defaultValue={order.billing.billNumber ?? ""}
          maxLength={100}
          placeholder="Enter bill / invoice number"
        />
      </label>
    </>
  );
}
