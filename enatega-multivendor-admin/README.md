# Enatega Admin Dashboard

## Requirements

- Node `v20.16.0`
- npm `>=10`

## Development

```bash
nvm use
npm install
cp .env.example .env.local
npm run dev
```

The app runs on `http://localhost:3000`.

## Production

```bash
nvm use
npm install
cp .env.example .env.local
npm run build
npm run start
```

The production server also uses port `3000` unless `PORT` is overridden.

## Backend selection

This module supports two setup styles:

- Local backend: keep `.env.local` pointed at `http://localhost:8001/`
- Hosted backend: replace the values in `.env.local` with a hosted `https://` API URL and matching `wss://` websocket URL

## Admin application link

Set `NEXT_PUBLIC_SINGLE_VENDOR_ADMIN_URL` in `.env.local` to the deployed Single-vendor Admin URL. The header link defaults to `https://enatega-singlevendor-admin.netlify.app/` when the variable is not configured.

## Maps

- Admin maps use MapLibre and do not require a Google Maps key.
- Set `NEXT_PUBLIC_MAPS_API_URL` to the backend base URL for place search.
- The backend provides place search at `/api/maps/search`.
- Google OAuth client IDs still come from backend configuration.

## Notes

- The committed `.env.example` is set up for the local API in this repo
- Use `wss://` when the API is served over `https://`
