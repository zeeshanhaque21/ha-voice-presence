"""Constants shared by the SimpMusic Music Assistant provider."""

CONF_BRIDGE_URL = "bridge_url"
CONF_API_TOKEN = "api_token"
CONF_CACHE_ENABLED = "cache_enabled"
CONF_CACHE_ROOT = "cache_root"
CONF_DOWNLOAD_CONCURRENCY = "download_concurrency"
CONF_MINIMUM_FREE_SPACE_MB = "minimum_free_space_mb"
CONF_REMOTE_FALLBACK = "remote_fallback"

DEFAULT_BRIDGE_URL = "http://127.0.0.1:8098"
DEFAULT_REQUEST_TIMEOUT = 15.0
DEFAULT_CACHE_ENABLED = True
DEFAULT_CACHE_ROOT = "/media/simpmusic-cache"
DEFAULT_DOWNLOAD_CONCURRENCY = 1
DEFAULT_MINIMUM_FREE_SPACE_MB = 512
DEFAULT_REMOTE_FALLBACK = True
