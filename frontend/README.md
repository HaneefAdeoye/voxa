# Voxa Frontend

React 19 + TypeScript + Vite single-page app for the Voxa voice studio.

See the [root README](../README.md) for the full project overview and setup instructions.

## Development

The backend must be running on `http://127.0.0.1:8000`:

```powershell
# from the repository root, in a separate terminal
.\.venv\Scripts\python.exe backend\run.py
```

Then start the Vite dev server:

```powershell
npm install
npm run dev
```

Vite serves the app at `http://127.0.0.1:5173` and proxies API requests to the backend.

## Production build

```powershell
npm run build
```

The bundle is written to `dist/` and is served automatically by the FastAPI backend at `http://127.0.0.1:8000`.

## Structure

- `src/pages/` - Home, Voice Library, Studio, History, Settings
- `src/components/` - audio player, waveform, dialogs, toasts, icons
- `src/api.ts` - typed API client
- `src/styles.css` - dark theme design system

## Scripts

| Command | Purpose |
|---------|---------|
| `npm run dev` | Start the Vite dev server with HMR |
| `npm run build` | Type-check and build the production bundle |
| `npm run preview` | Preview the production build locally |
| `npm run lint` | Run Oxlint |
