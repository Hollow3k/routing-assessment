# TEN4

Weather-aware truck routing: compares truck routes against the forecast at the hour the
truck reaches each point, and recommends the safest one.

A Django API does the routing, weather and risk work. A React app draws the results.

## Run the backend

Needs Python 3.12 or newer and a free [TomTom](https://developer.tomtom.com) API key.
Copy `.env.example` to `.env`, add the key, then:

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py createcachetable
python manage.py runserver
```

## Run the frontend

Needs Node 22 or newer. With the backend running, in a second terminal:

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. For production, set `VITE_API_URL` to the API's address and run
`npm run build`. Add the site's address to the backend's `CORS_ALLOWED_ORIGINS`.

## Tests

Backend tests make no network calls: `python manage.py test`

## Deploy to Vercel

`vercel.json` deploys the site and the API together at one address.

1. Import the repository, keeping the root directory as it is.
2. Set `TOMTOM_API_KEY` and `SECRET_KEY` (a long random string).
3. Connect a Postgres database under Storage, so `DATABASE_URL` is set. Planned trips are kept
   there. The first deploy fails until this is done.
4. Redeploy.

Leave `DEBUG` and `VITE_API_URL` unset. For a custom domain, also set `ALLOWED_HOSTS`.
Weather is cached per server instance, and Open-Meteo's free limit is counted per IP address,
which may be shared with other apps on Vercel.

## Deploy the backend elsewhere

Run **one** worker with threads, because the weather cache is held in memory:
`gunicorn config.wsgi --workers 1 --threads 8 --timeout 120`

## How a route is chosen

1. TomTom returns up to five truck routes. If fewer than three clearly differ, detour points
   to either side of the trip are tried.
2. **Every** route gets checkpoints every 10, 25 or 50 miles. Each is matched to the Open-Meteo
   forecast for its ETA and rated with the brief's table and load rules.
3. If the fastest route has Severe or No Travel weather, TomTom is asked for routes that avoid
   those areas. New routes are checked the same way. This runs at most twice.
4. Routes with any No Travel checkpoint are ruled out. The rest are ranked by Severe miles,
   High miles, average risk, then travel time.
5. Three are shown: the recommended one, the fastest (even if blocked) and the next best that
   is clearly different.

Forecasts are fetched for every hour at once, so trying other departure times needs no extra
requests. That powers flexible dates, "when does it clear?" and the heatmap slider.

## How the heatmap stays smooth

The server sends all 49 hours in one response. The browser paints them onto one small canvas,
blending between places and between hours, and the map stretches that image over the corridor.
Pixel positions are worked out once, so moving the slider only recalculates colours. The slider's
position lives outside React state, so dragging never re-renders the page.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/geocode?q=` | Place suggestions |
| `GET /api/geocode/reverse?lat=&lon=` | Name of a point clicked on the map |
| `POST /api/trips` | Plan a trip |
| `GET /api/trips/{id}?spacing=10` | Same trip at another checkpoint spacing |
| `GET /api/trips/{id}/departures` | Best result for each of the next 48 hours |
| `GET /api/trips/{id}/heatmap` | Corridor weather for hours 0-48 |
| `GET /api/health` | Health check |

```json
{
  "origin": {"label": "Dallas", "lat": 32.7767, "lon": -96.797},
  "destination": {"label": "Houston", "lat": 29.7604, "lon": -95.3698},
  "departure": "2027-01-05T08:00",
  "load_weight_lb": 42000,
  "spacing_miles": 25,
  "flex_days": 1,
  "flex_hours": 2
}
```

`flex_days` can be 0-7 and `flex_hours` 0-12. Both mean plus or minus.

A departure without a UTC offset is local time at the origin. All returned times are UTC.

## Decisions where the brief was open

- **Shared boundaries** go to the higher level (0.25 in/hr of rain is High). Exactly 1.00 in/hr
  of rain or 3.0 in/hr of snow stays Severe, because No Travel is written as "above" those.
- **Several conditions at once:** the worst sets the level, and all are listed.
- **Wind** is the sustained speed. Gusts are returned for display only.
- **Average risk** runs from Low = 1 to No Travel = 5, weighted by miles. A route that is Low
  throughout always wins; otherwise averages are compared to one decimal, so a trivial
  difference does not add hours to the drive.
- **Missing weather** is "unknown", never Low.
- **Truck:** 35,000 lb empty, 65 mph maximum, loads up to 45,000 lb (80,000 lb in total).

## Limits

- Rest stops and driving-hour rules are not included, so ETAs on multi-day trips are early.
- Forecasts reach about 15 days ahead.
- Open-Meteo's free tier allows 600 locations a minute, 5,000 an hour and 10,000 a day for each
  server address. A cross-country trip uses up to 580. On very long trips nearby checkpoints share a forecast, and the response says so.
  Past the limit, trips still return with the missing weather marked unknown. The page fills it in
  by itself after the per-minute limit resets; the others need a later try.
- The heatmap has a coarser grid than the checkpoints on long trips. Risk ratings always use the
  checkpoints.
- Flexible departures assume drive times do not change with traffic.
