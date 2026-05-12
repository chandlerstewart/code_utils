# configkit

Configuration management for Python backends — typed settings loaded from environment variables and `.env` files, with a singleton pattern, secret masking, and test helpers.

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from configkit import BaseConfig
from pydantic import SecretStr

class Config(BaseConfig):
    app_name: str = "myapp"
    debug: bool = False
    port: int = 8000
    database_url: str          # required — raises at startup if missing
    api_key: SecretStr         # value hidden in logs and repr

cfg = Config.load()
print(cfg.app_name)            # "myapp"
print(cfg.api_key)             # SecretStr('**********')
print(cfg.api_key.get_secret_value())  # "actual-key"
```

---

## Loading config

### `Config.load()`

Returns a cached singleton. Safe to call from anywhere — always returns the same instance.

```python
cfg = Config.load()
```

Load from specific `.env` files (later files override earlier ones):

```python
cfg = Config.load(env_files=[".env", ".env.local"])
```

Skip file loading entirely (rely on environment variables only):

```python
cfg = Config.load(env_files=[])
```

Force re-creation (ignores the cache):

```python
cfg = Config.load(reload=True)
```

### Environment variable priority

1. Actual environment variables (highest)
2. Last `.env` file listed
3. Earlier `.env` files
4. Field defaults (lowest)

---

## Multi-file `.env` pattern

A common pattern for different environments:

```
.env           ← shared defaults, committed to git
.env.local     ← your personal overrides, never committed
.env.production ← production values, injected by your platform
```

```python
cfg = Config.load(env_files=[".env", ".env.local"])
```

Each file only needs to contain the values it overrides. Missing files are silently ignored.

---

## Required fields

Fields with no default are required. If the value isn't set, `Config.load()` raises a `ValidationError` at startup — fail fast, not at the moment you first use the value.

```python
class Config(BaseConfig):
    database_url: str    # required
    debug: bool = False  # optional, has default
```

---

## Env var prefix

Namespace all your env vars to avoid collisions:

```python
from pydantic_settings import SettingsConfigDict

class Config(BaseConfig):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )
    debug: bool = False   # reads APP_DEBUG
    port: int = 8000      # reads APP_PORT
```

---

## Nested config

Group related settings into sub-configs. Set nested values with double-underscore in env vars:

```python
class DatabaseConfig(BaseConfig):
    url: str = "sqlite:///dev.db"
    pool_size: int = 5

class Config(BaseConfig):
    app_name: str = "myapp"
    db: DatabaseConfig = DatabaseConfig(_env_file=None)

cfg = Config.load()
cfg.db.url        # "sqlite:///dev.db"
cfg.db.pool_size  # 5
```

```bash
# Set via env var
DB__URL=postgresql://localhost/mydb
DB__POOL_SIZE=10
```

---

## Secrets

Use `SecretStr` for sensitive values. The raw value is never exposed in `repr()`, `str()`, or logs.

```python
from pydantic import SecretStr

class Config(BaseConfig):
    stripe_secret_key: SecretStr
    jwt_secret: SecretStr

cfg = Config.load()
print(cfg)                               # stripe_secret_key=SecretStr('**********')
cfg.stripe_secret_key.get_secret_value() # "sk_live_..."
```

### Safe logging

```python
import logging
logger = logging.getLogger(__name__)

# Logs config at startup without leaking secrets
logger.info("Config: %s", cfg.model_dump_safe())
# {"app_name": "myapp", "stripe_secret_key": "***", "jwt_secret": "***"}
```

---

## Testing

### `Config.from_env(**overrides)`

Create a fresh, uncached instance with field overrides. Env vars are set temporarily and cleaned up automatically — nothing leaks between tests.

```python
def test_something():
    cfg = Config.from_env(database_url="sqlite:///:memory:", debug=True)
    assert cfg.database_url == "sqlite:///:memory:"
```

### `Config.reset()`

Clear the singleton cache between tests:

```python
def test_a():
    Config.reset()
    cfg = Config.load(env_files=[])
    ...

def test_b():
    Config.reset()
    ...
```

### `config_fixture` — pytest fixture helper

Drop this in `conftest.py` to handle reset automatically:

```python
# conftest.py
from configkit.testing import config_fixture
from myapp.config import Config

# Resets cache before and after each test
app_config = config_fixture(Config)

# Resets AND injects an override instance into the test
test_config = config_fixture(Config, database_url="sqlite:///:memory:")
```

```python
# test_mymodule.py
def test_something(test_config):
    assert test_config.database_url == "sqlite:///:memory:"
```

Reset multiple configs at once:

```python
reset_all = config_fixture(Config, OtherConfig)
```
