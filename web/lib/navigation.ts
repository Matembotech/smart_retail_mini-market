/** Primary navigation entries for the owner dashboard shell. */
export const SHOP_NAME = "Kariakoo Mini Mart";

export type NavItem = {
  label: string;
  href: string;
  /** Material Symbols icon name. */
  icon: string;
  /** Optional count badge, e.g. pending sync conflicts. */
  badge?: string;
};

export const navItems: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: "dashboard" },
  { label: "Sales", href: "/sales", icon: "point_of_sale" },
  { label: "Products", href: "/products", icon: "inventory_2" },
  { label: "Inventory", href: "/inventory", icon: "warehouse" },
  { label: "Purchases", href: "/purchases", icon: "shopping_cart" },
  { label: "Suppliers", href: "/suppliers", icon: "local_shipping" },
  { label: "Employees", href: "/employees", icon: "group" },
  { label: "Permissions", href: "/permissions", icon: "admin_panel_settings" },
  { label: "Expenses", href: "/expenses", icon: "receipt_long" },
  { label: "Reports", href: "/reports", icon: "assessment" },
  { label: "Sync", href: "/sync", icon: "sync", badge: "2" },
  { label: "Audit Log", href: "/audit-log", icon: "history" },
  { label: "Notifications", href: "/notifications", icon: "notifications" },
  { label: "Settings", href: "/settings", icon: "settings" },
];

/** Page headings shown in the top bar breadcrumb. */
export const pageTitles: Record<string, string> = {
  "/dashboard": "Dashboard overview",
  "/sales": "Sales",
  "/products": "Products",
  "/inventory": "Inventory",
  "/purchases": "Purchases",
  "/suppliers": "Suppliers",
  "/employees": "Employees",
  "/permissions": "Permissions",
  "/expenses": "Expenses",
  "/reports": "Reports",
  "/sync": "Sync & conflicts",
  "/audit-log": "Audit log",
  "/notifications": "Notifications",
  "/settings": "Settings",
};
