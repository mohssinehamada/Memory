# Memory Drift Observatory

A lightweight CLI + dashboard to track recall drift over time.

## What it does

- Logs recall attempts to JSON Lines (`data/attempts.jsonl`)
- Captures context signals (sleep, caffeine, time of day, context switching)
- Estimates forgetting curves per memory type
- Generates a static dashboard (`reports/dashboard.html`)
- Simulates synthetic longitudinal data for experimentation
- Evolves memory profiles week-over-week to model drift
- Produces a "forgetting signature" summary

## Quick start

```bash
python3 memory_observatory.py init
python3 memory_observatory.py simulate --days 45 --attempts-per-day 5 --replace
python3 memory_observatory.py evolve --weeks 10 --attempts-per-day 4 --replace --export-profile
python3 memory_observatory.py evolution-report
python3 memory_observatory.py signature
python3 memory_observatory.py add-attempt \
  --memory-type fact \
  --delay-hours 24 \
  --score 0.68 \
  --context-switches 5 \
  --sleep-hours 6.5 \
  --caffeine-mg 120 \
  --emotional-weight 0.4 \
  --notes "Names from yesterday's meeting"
python3 memory_observatory.py dashboard
```

Open `reports/dashboard.html` in your browser.

## Commands

- `init`: create `data/` and `reports/` folders with starter files
- `add-attempt`: append one recall attempt
- `dashboard`: generate `reports/dashboard.html`
- `evolution-report`: generate `reports/evolution.html` from `reports/evolution_profile.json`
- `summary`: print text summary in terminal
- `signature`: readable forgetting-profile insights
- `simulate`: generate synthetic attempts to explore patterns
- `evolve`: generate synthetic attempts with weekly profile drift

## Data model

Each attempt includes:

- `timestamp`
- `memory_type`: `fact | narrative | spatial_sequence | procedural | other`
- `delay_hours`
- `score` (0.0 to 1.0)
- `context_switches`
- `sleep_hours`
- `caffeine_mg`
- `emotional_weight` (0.0 to 1.0)
- `notes`

## Notes

This first scaffold uses a simple exponential fit (`score ~= exp(-k * delay_hours)`) per memory type.
It is intentionally transparent and easy to extend.
