const fs = require('fs');
const path = require('path');

/**
 * Dynamic Expo config wrapper:
 * - On EAS Build, resolves `android.googleServicesFile` from the EAS file env var `GOOGLE_SERVICES_JSON`.
 * - Locally, falls back to `./google-services.json` if present (kept gitignored).
 * - Never embeds credentials in source control.
 */
module.exports = ({ config }) => {
  const envGoogleServices = String(process.env.GOOGLE_SERVICES_JSON || '').trim();
  const localGoogleServices = path.join(__dirname, 'google-services.json');

  let resolvedGoogleServices;
  if (envGoogleServices && fs.existsSync(envGoogleServices)) {
    resolvedGoogleServices = envGoogleServices;
  } else if (fs.existsSync(localGoogleServices)) {
    resolvedGoogleServices = './google-services.json';
  }

  const androidConfig = { ...(config.android || {}) };
  if (resolvedGoogleServices) {
    androidConfig.googleServicesFile = resolvedGoogleServices;
  } else {
    delete androidConfig.googleServicesFile;
  }

  return {
    ...config,
    android: androidConfig,
  };
};
