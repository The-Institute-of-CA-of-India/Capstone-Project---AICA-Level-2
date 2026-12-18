export type Role = "salesman" | "director" | "viewer";
export type StockStatus = "available" | "low" | "out_of_stock";
export type PhotoKind = "shelf" | "display" | "price" | "other";

export interface Profile { id: string; full_name: string; phone: string | null; role: Role; active: boolean; }
export interface Chain { id: string; name: string; name_ar: string | null; color: string; sort_order: number; }
export interface Branch {
  id: string; chain_id: string; name: string; name_ar: string | null; area: string | null;
  lat: number | null; lng: number | null; radius_m: number; active: boolean;
}
export interface Product { id: string; name: string; name_ar: string | null; size_ml: number; pack_size: number; sku_code: string | null; sort_order: number; active: boolean; }

export interface VisitRow {
  id: string; salesman_id: string; branch_id: string; visit_date: string;
  checkin_at: string; checkout_at: string | null;
  checkin_lat: number | null; checkin_lng: number | null; checkin_accuracy_m: number | null;
  distance_m: number | null; location_status: "verified" | "first_pin" | "unverified";
  notes: string | null; status: string; submitted_at: string; synced_offline: boolean;
  plan_id: string | null; shelf_rating: number | null; promo_display: boolean | null;
  competitor_notes: string | null; manager_feedback: string | null;
  director_comment?: string | null; reviewed_by?: string | null; reviewed_at?: string | null;
}

export interface StockLine {
  product_id: string; status: StockStatus; facings: number | null; note: string | null;
  shelf_packs: number | null; store_packs: number | null; order_packs: number | null;
  nearest_expiry: string | null; shelf_price: number | null;
}

export interface Plan { id: string; plan_date: string; salesman_id: string; branch_id: string; seq: number; note: string | null; }
export interface PlanTemplate { id: string; salesman_id: string; weekday: number; branch_id: string; seq: number; }

export interface PendingPhoto {
  id: string; kind: PhotoKind; blob: Blob; taken_at: string;
  lat: number | null; lng: number | null; accuracy_m: number | null;
}
export interface PendingVisit {
  visit: Omit<VisitRow, "submitted_at" | "status" | "director_comment" | "reviewed_by" | "reviewed_at">;
  stock: StockLine[];
  photos: PendingPhoto[];
  pinBranch: boolean;
  queuedAt: string;
}
