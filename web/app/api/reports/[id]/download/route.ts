import { NextResponse } from "next/server";

import { API_BASE, getAccessToken } from "@/lib/api";

/** Streams a generated monthly report through the session cookie. */
export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  const token = await getAccessToken();
  if (!token) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  const response = await fetch(`${API_BASE}/reports/monthly/${id}/download`, {
    headers: { authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!response.ok) {
    return new NextResponse("Report is not available for download.", {
      status: response.status,
    });
  }

  const body = await response.arrayBuffer();
  return new NextResponse(body, {
    headers: {
      "content-type": response.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition":
        response.headers.get("content-disposition") ?? `attachment; filename="report-${id}.pdf"`,
    },
  });
}
