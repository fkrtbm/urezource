import * as Linking from "expo-linking";
import { initStripe, initPaymentSheet, presentPaymentSheet } from "@stripe/stripe-react-native";
import { api } from "./api";
import { payHosted, type PayOpts, type PayResult } from "./payHosted";

export type { PayResult };

let readyKey = "";
const MERCHANT_ID = "merchant.com.emergent.studentmarketplace.sy9vox"; // same as the Stripe plugin in app.json

async function ensureStripe(): Promise<boolean> {
  if (readyKey) return true;
  const cfg = await api("/payments/config").catch(() => null);
  if (!cfg?.publishable_key) return false;
  await initStripe({ publishableKey: cfg.publishable_key, merchantIdentifier: MERCHANT_ID, urlScheme: Linking.createURL("").split(":")[0] });
  readyKey = cfg.publishable_key;
  return true;
}

/** Native: Stripe's payment sheet opens inside the app (card, Apple Pay on iPhone, Google Pay on Android).
 *  Falls back to the secure hosted page if the in-app sheet isn't available. */
export async function payInApp(opts: PayOpts): Promise<{ status: PayResult; data: any }> {
  if (!(await ensureStripe())) return payHosted(opts);
  const r = await api(opts.sheetPath, { method: "POST", body: JSON.stringify({ ...(opts.body || {}), mode: "sheet" }) });
  if (r?.demo || r?.free) return { status: "paid", data: r };
  if (!r?.client_secret) return { status: "opened", data: r }; // payments not switched on: nothing to collect
  const init = await initPaymentSheet({
    merchantDisplayName: "uRezource",
    paymentIntentClientSecret: r.client_secret,
    // Saved cards: shows the "save this card" tick box and any card saved earlier (remove them in Profile).
    ...(r.customer_id && r.ephemeral_key ? { customerId: r.customer_id, customerEphemeralKeySecret: r.ephemeral_key } : {}),
    returnURL: Linking.createURL("stripe-redirect"),
    defaultBillingDetails: { address: { country: "CA" } },
    applePay: { merchantCountryCode: "CA" },
    googlePay: { merchantCountryCode: "CA", currencyCode: "CAD", testEnv: readyKey.startsWith("pk_test") },
  });
  if (init.error) throw new Error(init.error.message);
  const res = await presentPaymentSheet();
  if (res.error) {
    if (res.error.code === "Canceled") return { status: "cancelled", data: r };
    throw new Error(res.error.message);
  }
  return { status: "paid", data: r };
}
