import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";
import { invoiceStatusSchema, type InvoiceStatus } from "@/lib/api/invoices";

// Importes como texto decimal ("1234.56"): la web nunca los suma ni los redondea.
const money = z.string().regex(/^-?\d+\.\d{2}$/);
const amountCount = z.object({ count: z.number().int(), amount: money });
const slice = z.object({
  id: z.uuid().nullable(),
  name: z.string(),
  color: z.string().nullable().optional(),
  total: money,
  count: z.number().int(),
  other: z.boolean(),
});

const dashboardSchema = z.object({
  period: z.object({ date_from: z.iso.date(), date_to: z.iso.date() }),
  today: z.iso.date(),
  kpis: z.object({
    spend: money,
    month: z.object({
      month: z.string(),
      total: money,
      previous_month: z.string(),
      previous_total: money,
    }),
    processed: z.number().int(),
    pending_review: z.number().int(),
    validated: z.number().int(),
    pending_payment: amountCount,
    overdue: amountCount,
    paid: amountCount,
    vat: money,
    igic: money,
    suppliers_active: z.number().int(),
    suppliers_total: z.number().int(),
    time_saved: z.object({
      fields_kept: z.number().int(),
      invoices: z.number().int(),
      seconds_per_field: z.number().int(),
      minutes: z.number().int(),
    }),
  }),
  monthly: z.array(z.object({ month: z.string(), total: money, count: z.number().int() })),
  by_category: z.array(slice),
  by_supplier: z.array(slice),
  comparison: z.object({
    month: z.string(),
    previous_month: z.string(),
    rows: z.array(
      z.object({ id: z.uuid().nullable(), name: z.string(), current: money, previous: money }),
    ),
    current_total: money,
    previous_total: money,
  }),
  statuses: z.array(z.object({ status: invoiceStatusSchema, count: z.number().int() })),
  upcoming: z.array(
    z.object({
      id: z.uuid(),
      supplier_name: z.string().nullable(),
      invoice_number: z.string().nullable(),
      due_date: z.iso.date(),
      total: money.nullable(),
      currency: z.string(),
      overdue: z.boolean(),
    }),
  ),
  other_currencies: z.number().int(),
  total_invoices: z.number().int(),
});

export type Dashboard = z.infer<typeof dashboardSchema>;
export type DashboardSlice = z.infer<typeof slice>;

export type DashboardQuery = {
  date_from?: string;
  date_to?: string;
  supplier_id?: string;
  category?: string;
  status?: InvoiceStatus;
};

export async function getDashboard(query: DashboardQuery): Promise<Dashboard> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, value);
  }
  const res = await apiFetch(`/v1/dashboard?${params}`);
  return dashboardSchema.parse(await res.json());
}
