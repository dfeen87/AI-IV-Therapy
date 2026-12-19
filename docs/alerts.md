# Alert Log Format

## Overview
Alert events are emitted as single-line NDJSON entries in `*_system.log`, prefixed with `ALERT `. This makes them easy to filter with log tailers while preserving the existing log stream.

## Line Format
```
ALERT {"timestamp":<epoch_ms>,"severity":"<DEBUG|INFO|WARN|ERROR|CRITICAL>","source":"<component>","code":"<STABLE_CODE>","message":"<human text>","context":{...}}
```

- `timestamp` is epoch milliseconds.
- `severity` uses a fixed, uppercase enum.
- `source` is the emitting component/module name.
- `code` is a short, stable identifier.
- `message` is a human-readable summary.
- `context` is optional and, when present, is a JSON object with lightweight key/value data.

## Examples
```
ALERT {"timestamp":1731283025123,"severity":"WARN","source":"Telemetry","code":"SENSOR_QUALITY_LOW","message":"Telemetry signal quality below threshold","context":{"signal_quality":0.55,"threshold":0.6}}
ALERT {"timestamp":1731283025350,"severity":"WARN","source":"SafetyMonitor","code":"LOW_CARDIAC_RESERVE","message":"Cardiac reserve below minimum threshold","context":{"cardiac_reserve":0.18}}
ALERT {"timestamp":1731283025601,"severity":"CRITICAL","source":"SafetyMonitor","code":"VOLUME_BUDGET_EXHAUSTED","message":"Simulated accounting budget exhausted; no positive command"}
```

## Modeled constraint flags

| Code | Meaning within the simulation |
|---|---|
| `VOLUME_LIMIT_APPROACH` | Existing approach-throttle threshold crossed by projected demand. |
| `VOLUME_BUDGET_LIMITED` | Remaining accounting budget imposes an additional ceiling. |
| `VOLUME_BUDGET_EXHAUSTED` | No positive rate permitted by the remaining accounting budget. |
| `RATE_CHANGE_LIMITED` | Demand is outside the feasible symmetric slew interval. |
| `RATE_CHANGE_PREEMPTED` | The lower slew bound conflicts with a hard ceiling and is preempted. |
| `NOMINAL_MIN_RATE_UNAVAILABLE` | A ceiling lies below the nominal synthetic target. |
| `INVALID_SIMULATION_INPUT` | A malformed source observation, unchecked/invalid derived state or invalid accounting withholds a positive simulated output; clamping does not clear this qualification failure. |

The historical `EMERGENCY_MIN_RATE` code is retained in old logs but no longer
emitted by the corrected core: nominal targets cannot raise hard ceilings.
These flags are software observations, not clinical alarms or treatment decisions.

## Filtering
```
tail -F ai_iv_<session>_system.log | rg '^ALERT '
```
