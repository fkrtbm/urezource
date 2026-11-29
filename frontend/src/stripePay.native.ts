import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { initStripe, initPaymentSheet, presentPaymentSheet } from "@stripe/stripe-react-native";
import { api } from "./api";

export type PayResult = "paid" | "cancelled" | "opened";

let readyKey = "";
let testMode = true;
const MERCHANT_ID = "merchant.com.emergent.studentmarketplace.sy9vox";

async function ensureStripe(): Promise<boolean> {
  if (readyKey) return true;
  const cfg = await api("/payments/config").catch(() => null);
  if (!cfg?.publishable_key) return false;
  await initStripe({ publishableKey: cfg.publishable_key, merchantIdentifier: MERCHANT_ID, urlScheme: Linking.createURL("").split(":")[0] });
  readyKey = cfg.publishable_key;
  testMode = cfg.publishable_key.startsWith("pk_test");
  return true;
}

/** Native: Stripe's payment sheet opens inside the app (card; Apple Pay / Google Pay in real builds).
 *  Falls back to the secure hosted page if the in-app sheet isn't available. */
export async function payInApp(opts: { sheetPath: string; checkoutPath: string; body?: any }): Promise<{ status: PayResult; data: any }> {
  if (!(await ensureStripe())) {
    const r = await api(opts.checkoutPath, { method: "POST", body: JSON.stringify({ ...(opts.body || {}), mode: "checkout" }) });
    if (r?.url) await WebBrowser.openBrowserAsync(r.url);
    return { status: "opened", data: r };
  }
  const r = await api(opts.sheetPath, { method: "POST", body: JSON.stringify({ ...(opts.body || {}), mode: "sheet" }) });
  if (r?.demo) return { status: "paid", data: r }; // App Store reviewer sample booking, no card
  const init = await initPaymentSheet({
    merchantDisplayName: "uRezource",
    paymentIntentClientSecret: r.client_secret,
    returnURL: Linking.createURL("stripe-redirect"),
    defaultBillingDetails: { address: { country: "CA" } },
    // One-tap wallets (real builds only; Apple Pay needs the Merchant ID registered in Apple + Stripe)
    applePay: { merchantCountryCode: "CA" },
    googlePay: { merchantCountryCode: "CA", currencyCode: "CAD", testEnv: testMode },
  });
  if (init.error) throw new Error(init.error.message);
  const res = await presentPaymentSheet();
  if (res.error) {
    if (res.error.code === "Canceled") return { status: "cancelled", data: r };
    throw new Error(res.error.message);
  }
  return { status: "paid", data: r };
}
