# Enatega Rider App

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

The rider app is not compatible with Expo Go. Install the Enatega development APK, then start Metro from this folder:

```bash
npm start -- --dev-client --lan
```

Open the QR code with the installed Enatega app, or enter the `exp://` URL printed by Expo in its development launcher. The phone and computer must be on the same network. If the LAN connection is blocked, try `npx expo start --dev-client --tunnel`.

## Important

- This is not an Expo Go project
- It uses native modules including `expo-dev-client` and MapLibre
- Run it with a custom dev build on a simulator or emulator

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

## Maps setup

- Android Firebase config is read from `google-services.json`

```bash
EXPO_PUBLIC_MAPS_API_URL=
```

Copy `.env.example` to `.env` and set the base URL of the Django backend
providing `/api/maps/route`. For an Android emulator, use
`http://10.0.2.2:8000`; for a physical device, use the computer's LAN IP or an
HTTPS tunnel. No Google Maps key is required.

## Notes

- Expo SDK: `53`
- If sourcemap upload is needed, provide `SENTRY_AUTH_TOKEN` through CI or local environment variables
