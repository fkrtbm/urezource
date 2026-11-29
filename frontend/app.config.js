/* global __dirname */
// Extends app.json at build time. The Firebase `google-services.json` (needed only for push
// notifications) is referenced ONLY when the file actually exists, so EAS prebuild never fails
// with "google-services.json is missing" on builds where it hasn't been provided yet.
const fs = require("fs");
const path = require("path");

module.exports = ({ config }) => {
  const googleServices = path.join(__dirname, "google-services.json");
  const android = { ...(config.android || {}) };
  if (fs.existsSync(googleServices)) {
    android.googleServicesFile = "./google-services.json";
  } else {
    delete android.googleServicesFile;
  }
  return { ...config, android };
};
