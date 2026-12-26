/**
 * Response types mirroring the backend module schemas
 * (see the OpenAPI contract at /api/v1/openapi.json).
 */

export type UserRole =
  | "owner"
  | "manager"
  | "cashier"
  | "stock_clerk"
  | string;

export type UserSummary = {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  username: string | null;
  role: UserRole;
  is_active: boolean;
  account_status?: string;
  is_owner: boolean;
  permissions: string[];
  must_change_password?: boolean;
  last_login_at?: string | null;
  created_at: string;
  updated_at: string;
};

export type AuthTokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type?: string;
  expires_in: number;
  user: UserSummary;
};

export type Category = {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type UnitKind =
  | "piece"
  | "pack"
  | "weight"
  | "volume"
  | "length"
  | "other";

export type Unit = {
  id: string;
  name: string;
  symbol: string;
  unit_kind: UnitKind;
  created_at: string;
  updated_at: string;
};

export type UnitRef = {
  id: string;
  name: string;
  symbol: string;
};

export type Barcode = {
  id: string;
  product_id: string;
  barcode_value: string;
  barcode_type: string;
  unit_id: string | null;
  unit: UnitRef | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type UnitConversion = {
  id: string;
  product_id: string;
  unit_id: string;
  unit: UnitRef;
  factor_to_base: string;
  selling_price: string | null;
  is_default_sale_unit: boolean;
};

export type Product = {
  id: string;
  name: string;
  description: string | null;
  category_id: string;
  category: Category;
  base_unit_id: string;
  base_unit: UnitRef;
  cost_price: string;
  base_selling_price: string;
  image_url: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type ProductDetail = Product & {
  unit_conversions: UnitConversion[];
  barcodes: Barcode[];
};

export type StockMovement = {
  id: string;
  product_id: string;
  product: { id: string; name: string } | null;
  movement_type: string;
  quantity_delta: string;
  balance_after: string;
  reason: string | null;
  reference?: string | null;
  created_at: string;
};

export type StockBalance = {
  product_id: string;
  product: { id: string; name: string } | null;
  quantity: string;
  unit: UnitRef | null;
  low_stock_threshold: string | null;
  is_low_stock: boolean;
  updated_at: string;
};
