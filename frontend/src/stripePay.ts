import { payHosted } from "./payHosted";

export type { PayResult } from "./payHosted";

/** Web: always Stripe's hosted page (the in-app sheet is native-only). */
export const payInApp = payHosted;
