import { redirect } from "next/navigation";

/** Root route always redirects; opt out of instant-navigation validation for the redirect. */
export const instant = false;

export default function Home() {
  redirect("/dashboard");
}
