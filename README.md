# cron-next-api

Small FastAPI service that answers the only question people actually ask about
a cron expression: **when does this run next?**

Built because every serious backend eventually needs this computation — for
deploy-freeze dashboards, "was this triggered on schedule or manually"
heuristics, scheduling UIs, and anything that wants to reason about future
fires — and because that logic does not belong inside your main app. It's
stateless, pure, and perfect for its own 20-line container.

Powered by [`croniter`](https://pypi.org/project/croniter/) for the hard parts
(5-field and 6-field parsing, DST-correct iteration via `zoneinfo`) and a
hand-written describer for the easy parts (so the output stays honest about
what it actually understands).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/next` | Next N fire times after an anchor |
| POST | `/next` | Same as GET, via JSON body (for `#`/`?` characters that hate URLs) |
| GET | `/prev` | Previous N fire times before an anchor |
| GET | `/describe` | Naive human-readable description, or `null` |
| GET | `/validate` | `{valid, error, error_position}` |
| GET | `/health` | Liveness |
| GET | `/` | HTML explainer |
| GET | `/docs` | OpenAPI / Swagger UI |

### `/next` query parameters

| name | default | notes |
|---|---|---|
| `expr` | *(required)* | 5-field or 6-field cron expression |
| `count` | `1` | 1–100 |
| `tz` | `UTC` | IANA zone, validated against `zoneinfo` |
| `after` | *now* | ISO-8601; trailing `Z` is accepted |

`/prev` takes `before` instead of `after`.

### Example

```bash
curl "http://localhost:8000/next?expr=*/5+*+*+*+*&count=3&tz=Asia/Tokyo&after=2026-04-15T00:00:00Z"
```

```json
{
  "expression": "*/5 * * * *",
  "timezone": "Asia/Tokyo",
  "after": "2026-04-15T00:00:00+00:00",
  "fires": [
    {"utc": "2026-04-15T00:05:00+00:00", "local": "2026-04-15T09:05:00+09:00"},
    {"utc": "2026-04-15T00:10:00+00:00", "local": "2026-04-15T09:10:00+09:00"},
    {"utc": "2026-04-15T00:15:00+00:00", "local": "2026-04-15T09:15:00+09:00"}
  ],
  "parsed": {
    "minutes": [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55],
    "hours": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23],
    "day_of_month": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31],
    "month": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    "day_of_week": [0, 1, 2, 3, 4, 5, 6],
    "seconds": null
  }
}
```

## Describe coverage

`/describe` handles the shapes humans actually write:

- `* * * * *` → "Every minute"
- `*/N * * * *` → "Every N minutes"
- `M * * * *` → "Every hour, at minute M"
- `M H * * *` → "Every day at H:M"
- `M H * * D` / `1-5` → "At H:M on Monday" / "on weekdays"
- `M H D * *` → "At H:M on day D of every month"
- `M H D MONTH *` → "At H:M on January D"
- `@hourly`, `@daily`, `@weekly`, `@monthly`, `@yearly`
- 6-field: same as the 5-field equivalent, plus "(at second N)" when needed

For anything more complex (`L`, `W`, `#`, comma lists, step-by-step ranges),
`description` is `null` and `covered` is `false`. The service never guesses.

## Run

### Docker (recommended)

```bash
docker build -t cron-next-api .
docker run --rm -p 8000:8000 cron-next-api
```

### Local

```bash
pip install -e ".[dev]"
python -m cron_next_api
pytest -q
```

## Environment

| var | default | meaning |
|---|---|---|
| `HOST` | `0.0.0.0` | bind address |
| `PORT` | `8000` | bind port |
| `MAX_BODY_KB` | `8` | request body cap for POST |

## Limitations

- Quartz-style extensions (`L`, `W`, `#`) are handed directly to `croniter`;
  whether they work depends on the installed version.
- `?` as a synonym for `*` is accepted in `parse()` but the parsed
  breakdown returns the raw string for that field.
- Sub-second precision is not supported — the 6-field form uses whole seconds.
- The service has no persistence. If you need "show me the last time this
  actually fired," wire that up in your own data layer.

## License

MIT — see [LICENSE](LICENSE).

<!-- sen-publish:links -->
## Links

- 📝 dev.to: https://dev.to/sendotltd/when-does-this-cron-run-next-give-it-its-own-70-mb-container-2ool
<!-- /sen-publish:links -->
