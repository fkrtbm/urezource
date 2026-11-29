import * as WebBrowser from "expo-web-browser";
import { api } from "./api";

export type PayResult = "paid" | "cancelled" | "opened";

/** Web: Stripe's secure hosted page (the in-app sheet is native-only). */
export async function payInApp(opts: { sheetPath: string; checkoutPath: string; body?: any }): Promise<{ status: PayResult; data: any }> {
  const r = await api(opts.checkoutPath, { method: "POST", body: JSON.stringify({ ...(opts.body || {}), mode: "checkout" }) });
  if (r?.demo) return { status: "paid", data: r }; // App Store reviewer sample booking, no card
  if (r?.url) await WebBrowser.openBrowserAsync(r.url);
  return { status: "opened", data: r };
}
