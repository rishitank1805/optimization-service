# Optimization Service

Given demand, solar production and prices for the next few intervals, this API decides when to charge the vehicles and when to use the battery. It returns power schedules that you can pass straight to [Simulation](https://github.com/rishitank1805/simulation-service#readme).

## Run locally

Use Python 3.12 or newer and a shell such as Bash or Zsh. Django and Django REST Framework serve the API. SciPy’s mixed-integer solver uses NumPy arrays. You can start the server, check its health and run tests with the other services stopped. See [requirements.txt](requirements.txt) for package versions.

```bash
git clone https://github.com/rishitank1805/optimization-service.git
cd optimization-service
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

On later starts, activate the environment and run `python manage.py runserver` from the repository directory. The default port is `8006`. In a second terminal, try `GET /health/` without a token.

```bash
BASE=http://127.0.0.1:8006
curl -sS "$BASE/health/"
```

```json
{"service": "optimization"}
```

## Site access

Run [Fleet](https://github.com/rishitank1805/fleet-service#readme) on port 8000. Follow its README to register, get an access token and create a site. If Fleet runs elsewhere, set `FLEET_URL` before starting this service. Evaluation requires an `admin` or `operator`. Fleet is the only other service you need because you send all inputs in the request.

In the terminal where you set `BASE`, replace both values with your own.

```bash
TOKEN='your-access-token'
SITE_ID='8351a63f-a269-4549-adbe-59dc43a349fb'
```

## How to read the schedule

The workshop uses 8 kW and its roof supplies 2 kW. At 12:15 the import price falls from €0.40 to €0.10 per kWh. A vehicle needs 1 kWh by 12:30, so charging it for one quarter hour at 4 kW is enough.

| Field | Meaning |
| --- | --- |
| `rows` | 1–192 consecutive 15-minute intervals in order. Power is in kW and prices are in EUR/kWh. |
| `battery` | Capacity, reserve and initial state of charge in kWh, power limits in kW and one-way efficiency in (0, 1]. |
| `jobs` | Up to 100 sessions. Slot indices start at zero. `start` is inclusive and `end` is exclusive. Use `[]` when there are no vehicles. |
| `battery_kw` | One value per slot. Positive charges the battery and negative discharges it. |
| `ev_kw` | One array per job, in input order. Each array covers all slots, including zeros outside the session. |

### Calculate a dispatch plan

`POST /sites/{site}/evaluate/`

The solver minimizes the electricity bill with a small penalty for cycling the battery. It keeps the final state of charge equal to the initial one. Row order sets the timeline. Timestamps are optional here and useful for replay.

```bash
curl -sS "$BASE/sites/$SITE_ID/evaluate/" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  --data-binary @- <<'JSON'
{
  "rows": [
    {
      "timestamp": "2026-06-01T12:00:00Z",
      "load_kw": 8,
      "pv_kw": 2,
      "import_eur_kwh": 0.4,
      "export_eur_kwh": 0.05
    },
    {
      "timestamp": "2026-06-01T12:15:00Z",
      "load_kw": 8,
      "pv_kw": 2,
      "import_eur_kwh": 0.1,
      "export_eur_kwh": 0.05
    }
  ],
  "battery": {
    "capacity_kwh": 10,
    "reserve_kwh": 1,
    "soc_kwh": 5,
    "charge_kw": 4,
    "discharge_kw": 4,
    "efficiency": 1
  },
  "jobs": [
    {
      "start": 0,
      "end": 2,
      "required_kwh": 1,
      "max_kw": 4
    }
  ]
}
JSON
```

**200 OK**

```json
{
  "battery_kw": [
    -4.0,
    4.0
  ],
  "ev_kw": [
    [
      0.0,
      4.0
    ]
  ]
}
```

The battery supplies 4 kW for the first 15 minutes, then takes back 1 kWh in the second interval. The vehicle waits for the lower price. To calculate the bill, add this response as `plan` alongside the original `rows`, `battery` and `jobs` in a Simulation request.

If you get `400`, check the session windows and energy targets. A 4 kW charger can deliver at most 1 kWh per slot. The solver also reports a failure if it cannot finish successfully within its six-second limit. For `403`, check your token and site role. For `503`, check the connection to Fleet.

## Local configuration and tests

SQLite stores local data in `local.sqlite3`. For PostgreSQL, set `DB_HOST` and `DB_PASSWORD` before migrating and starting the server. The [database settings](config/settings.py) expect a database and user both named `energy`. Give each service its own database instance when using those defaults.

Run the tests from the repository directory with the virtual environment active. No other server needs to be running.

```bash
python manage.py test
```

See [routes](config/urls.py), [request validation](api/serializers.py) and [service defaults](api/constants.py), plus the [calculation code](api/engine.py).
