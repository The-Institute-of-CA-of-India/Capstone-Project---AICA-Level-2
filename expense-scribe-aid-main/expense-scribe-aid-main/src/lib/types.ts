export type Trip = {
  id: string;
  user_id: string;
  name: string;
  destination: string | null;
  start_date: string;
  end_date: string | null;
  currency: string;
  status: string;
  created_at: string;
};

export type Expense = {
  id: string;
  trip_id: string;
  vendor: string;
  expense_date: string;
  amount: number;
  currency: string;
  category: string;
  bill_number: string | null;
  payment_method: string | null;
  notes: string | null;
  receipt_path: string | null;
  raw_text: string | null;
  city: string | null;
  country: string | null;
  address: string | null;
  latitude: number | null;
  longitude: number | null;
  captured_via: string | null;
  created_at: string;
};

export const CATEGORIES = [
  "Lodging",
  "Meals",
  "Transit",
  "Airfare",
  "Fuel",
  "Communication",
  "Misc",
] as const;
