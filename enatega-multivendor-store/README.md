# Enatega Store App

## Requirements

- Node `v20.16.0`
- npm
- Xcode for iOS or Android Studio for Android

## Development

```bash
nvm use
npm install
npm run ios
```

Or:

```bash
npm run android
```

### Physical Android device

The store app is not compatible with Expo Go. Install the Enatega development APK, then start Metro from this folder. Tunnel mode avoids common Android LAN and firewall connection problems:

```bash
npm start -- --dev-client --tunnel --clear --port 8082
```

Open the QR code with the installed Enatega app, or enter the URL printed by Expo in its development launcher. Keep the Metro terminal open while using the app. Tunnel mode requires internet access on both the phone and computer.

To use the local network instead:

```bash
npm start -- --dev-client --lan --clear
```

For LAN mode, put the phone and computer on the same network and allow Node.js through the Windows firewall. If the app reports `LoadBundleFromServerRequestError`, verify the Metro URL is still active and reachable from the phone.

## Important

- This is not an Expo Go project
- It uses `expo-dev-client`, so use a custom dev build on a simulator or emulator
- Keep-awake is best-effort on order screens. If the native module is unavailable, the app logs a warning and continues normally.
- After changing native dependencies or upgrading the Expo SDK, rebuild and reinstall the development APK before connecting to Metro.

## Production

This app does not currently expose dedicated `build:production` npm scripts.
Use EAS directly:

```bash
nvm use
npm install
eas build --profile production -p all
```

Platform-specific builds:

```bash
eas build --profile production -p ios
eas build --profile production -p android
```

## Endpoint setup

This app currently uses the committed values in `environment.ts`.
Those defaults were left unchanged here to avoid switching local setup between hosted and local backends without confirmation.

## Notes

- Expo SDK: `54`
- If you need Sentry sourcemap uploads in EAS, set `SENTRY_AUTH_TOKEN` as an EAS secret or environment variable, not in `eas.json`
