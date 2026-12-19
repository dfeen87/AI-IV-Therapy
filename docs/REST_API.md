# REST API Documentation

## Overview

The AI-IV Therapy Control System includes an optional REST API for local access to simulated telemetry, state estimates, control decisions, and alerts. This API provides read-only observability into the running system without affecting control logic.

## Design Principles

- **Separate server thread**: Timing impact has not been qualified; shared data uses mutexes
- **Read-only**: GET endpoints only; this is not a medical safety or security guarantee
- **Thread-safe**: All data access is protected with mutexes
- **Lightweight**: Standard POSIX sockets, no external dependencies
- **JSON responses**: Modern, machine-readable format

## Building with REST API Support

### Standard Build (without REST API)
```bash
make all
```

### Build with REST API Enabled
```bash
g++ -std=c++17 -pthread -DENABLE_REST_API \
    src/adaptive_iv_therapy_control_system.cpp \
    src/rest_api_server.cpp src/SystemLogger.cpp src/SafetyMonitor.cpp \
    src/StateEstimator.cpp src/AdaptiveController.cpp src/precision_spine/PrecisionSpine.cpp \
    -o ai_iv
```

## Running the Server

When built with REST API support, the server automatically starts on port **8080** and the current executable binds to **127.0.0.1** (loopback). No authentication or TLS is implemented.

```bash
./ai_iv
```

The API will be accessible at `http://127.0.0.1:8080/api/`

## API Endpoints

### Root Endpoint
**GET** `/` or `/api/`

Returns available endpoints and service information.

**Example Response:**
```json
{
  "service": "AI-IV Therapy REST API",
  "version": "5.2.0",
  "endpoints": [
    "/api/status",
    "/api/telemetry",
    "/api/telemetry/history",
    "/api/control",
    "/api/state",
    "/api/alerts",
    "/api/config"
  ]
}
```

### System Status
**GET** `/api/status`

Returns current system status and health.

**Example Response:**
```json
{
  "status": "running",
  "timestamp": "2026-02-14T02:56:04.123Z",
  "api_version": "5.2.0",
  "system": "AI-IV Therapy Control System"
}
```

### Current Telemetry
**GET** `/api/telemetry`

Returns the most recent telemetry snapshot from sensors.

**Example Response:**
```json
{
  "timestamp": "2026-02-14T02:56:04.123Z",
  "hydration_pct": 72.50,
  "heart_rate_bpm": 75.30,
  "temp_celsius": 37.20,
  "spo2_pct": 98.00,
  "lactate_mmol": 2.10,
  "cardiac_output_L_min": 5.20
}
```

### Telemetry History
**GET** `/api/telemetry/history`

Returns historical telemetry data (last 1000 samples).

**Example Response:**
```json
{
  "history": [
    {
      "timestamp": "2026-02-14T02:55:00.000Z",
      "hydration_pct": 70.00,
      "heart_rate_bpm": 72.00,
      "temp_celsius": 37.00,
      "spo2_pct": 97.50,
      "lactate_mmol": 2.00,
      "cardiac_output_L_min": 5.00
    },
    ...
  ],
  "count": 1000
}
```

### Control State
**GET** `/api/control`

Returns current control output and decision rationale.

**Example Response:**
```json
{
  "timestamp": "2026-02-14T02:56:04.123Z",
  "infusion_rate_ml_min": 0.850,
  "rationale": "Adaptive control with risk amplification"
}
```

### Patient State
**GET** `/api/state`

Returns estimated synthetic state and the source of its proxy score.
`input_valid` is false before the first qualified observation or when the
estimation input is invalid; numeric state fields are then JSON null.
`energy_proxy_source` is `unavailable`, `rule_based`, or `neural_restricted`.
The latter denotes the restricted five-feature synthetic model, not clinical
validation. Raw telemetry and history endpoints also expose `input_valid`
and null numeric fields for unqualified observations.

**Example Response:**
```json
{
  "input_valid": true,
  "energy_proxy_source": "rule_based",
  "hydration_pct": 72.50,
  "energy_T": 0.650,
  "metabolic_load": 0.320,
  "cardiac_reserve": 0.750,
  "risk_score": 0.280
}
```

### Alerts
**GET** `/api/alerts`

Returns recent system alerts and warnings (last 100).

**Example Response:**
```json
{
  "alerts": [
    {
      "timestamp": "2026-02-14T02:55:30.000Z",
      "severity": "warning",
      "message": "Telemetry signal quality below threshold"
    },
    {
      "timestamp": "2026-02-14T02:54:15.000Z",
      "severity": "info",
      "message": "Infusion rate change limited by safety constraints"
    }
  ],
  "count": 2
}
```

### Configuration
**GET** `/api/config`

Returns current system configuration parameters.

**Example Response:**
```json
{
  "config": {
    "patient_weight_kg": "75.0",
    "patient_age_years": "35.0",
    "max_infusion_rate": "1.5",
    "baseline_hr_bpm": "70.0",
    "session_id": "1739498164"
  }
}
```

## Error Responses

All errors return appropriate HTTP status codes with JSON error messages:

**404 Not Found:**
```json
{
  "error": "Endpoint not found"
}
```

**405 Method Not Allowed:**
```json
{
  "error": "Method not allowed"
}
```

## Security Considerations

**Research-only local interface:** no authentication, TLS, or security
qualification is provided. The executable binds to loopback. GET-only endpoints
do not establish data confidentiality or complete security. Do not expose this
service to untrusted networks or use it to monitor or control patients.

## Example Usage

### Command Line (curl)
```bash
# Get current status
curl http://localhost:8080/api/status

# Get current telemetry
curl http://localhost:8080/api/telemetry

# Get recent alerts
curl http://localhost:8080/api/alerts

# Pretty print JSON
curl http://localhost:8080/api/state | python -m json.tool
```

### Python Client
```python
import requests
import time

API_BASE = "http://localhost:8080/api"

# Monitor telemetry
while True:
    response = requests.get(f"{API_BASE}/telemetry")
    data = response.json()
    print(f"Hydration: {data['hydration_pct']}%, HR: {data['heart_rate_bpm']} bpm")
    time.sleep(1)
```

### JavaScript Client
```javascript
const API_BASE = 'http://localhost:8080/api';

async function getSystemStatus() {
    const response = await fetch(`${API_BASE}/status`);
    const data = await response.json();
    console.log('System Status:', data);
}

async function monitorTelemetry() {
    setInterval(async () => {
        const response = await fetch(`${API_BASE}/telemetry`);
        const data = await response.json();
        console.log(`Hydration: ${data.hydration_pct}%, HR: ${data.heart_rate_bpm} bpm`);
    }, 1000);
}
```

## Integration with Monitoring Systems

### Prometheus/Grafana
The JSON endpoints can be scraped and visualized:
```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'ai-iv'
    metrics_path: '/api/telemetry'
    static_configs:
      - targets: ['localhost:8080']
```

### ELK Stack
Use Logstash to ingest API data:
```ruby
input {
  http_poller {
    urls => {
      telemetry => "http://localhost:8080/api/telemetry"
    }
    schedule => { every => "1s" }
  }
}
```

## Performance

The API uses a separate server thread and history buffers. Response latency,
memory overhead, synchronization impact and real-time deadlines have not been
qualified by the current CI build checks.

## Future Enhancements

Potential future additions (not yet implemented):
- Authentication (API keys, OAuth2)
- HTTPS support
- WebSocket streaming for real-time updates
- Rate limiting
- Request logging and analytics
- Historical data export endpoints
- System configuration updates (POST endpoints with authentication)

## Support

For issues or questions about the REST API, please refer to the main project documentation or open an issue on GitHub.
