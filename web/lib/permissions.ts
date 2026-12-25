/** Permission catalogue shared by the Permissions editor and employee creation dialog. */
export type PermissionGroup = { title: string; codes: [string, string][] };

export const permissionGroups: PermissionGroup[] = [
  {
    title: "Sales",
    codes: [
      ["process_pos_sales", "Process POS sales"],
      ["apply_discount", "Apply item discounts"],
      ["void_refund_sale", "Void or refund sales"],
    ],
  },
  {
    title: "Catalogue",
    codes: [
      ["view_products", "View products & prices"],
      ["manage_products_prices", "Manage products & prices"],
    ],
  },
  {
    title: "Inventory",
    codes: [
      ["view_inventory", "View stock levels"],
      ["adjust_stock", "Adjust stock"],
      ["receive_purchases", "Receive purchase orders"],
    ],
  },
  {
    title: "Reports & expenses",
    codes: [
      ["view_dashboard_reports", "View dashboard reports"],
      ["view_record_expenses", "View & record expenses"],
    ],
  },
];

export const defaultEmployeePermissions = [
  "view_products",
  "view_inventory",
  "process_pos_sales",
];

export const allPermissions = permissionGroups.flatMap((group) => group.codes);
