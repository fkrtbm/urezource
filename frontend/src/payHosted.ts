import * as WebBrowser from "expo-web-browser";
import { api } from "./api";

export type PayResult = "paid" | "cancelled" | "opened";
export type PayOpts = { sheetPath: string; checkoutPath: string; body?: any };

/** Stripe's secure hosted page. Sample (App Store reviewer) and free bookings are confirmed without a card. */
export async function payHosted(opts: PayOpts): Promise<{ status: PayResult; data: any }> {
  const r = await api(opts.checkoutPath, { method: "POST", body: JSON.stringify({ ...(opts.body || {}), mode: "checkout" }) });
  if (r?.demo || r?.free) return { status: "paid", data: r };
  if (r?.url) await WebBrowser.openBrowserAsync(r.url);
  return { status: "opened", data: r };
}
