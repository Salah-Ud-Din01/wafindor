from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "wafindor_http_requests_total",
    "HTTP requests",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "wafindor_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
READINGS_INGESTED = Counter(
    "wafindor_readings_ingested_total", "Sensor readings stored", ["sensor"]
)
POSITIONS_INGESTED = Counter("wafindor_positions_ingested_total", "Positions stored")
STEPS_INGESTED = Counter("wafindor_steps_ingested_total", "Steps stored")
WS_CLIENTS = Gauge("wafindor_ws_clients", "Connected dashboard websockets")
ACTIVE_SESSIONS = Gauge("wafindor_active_sessions", "Sessions currently recording")
