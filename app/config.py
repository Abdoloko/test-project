"""
app/config.py -- Flask-level configuration classes.
Imports from the central config/settings.py to keep
all settings in one place.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import (
    SECRET_KEY, DEBUG, DATABASE_PATH,
    EXPORTS_DIR, LOGS_DIR, LOG_FILE,
)


class BaseConfig:
    """Shared settings for all environments."""
    SECRET_KEY              = SECRET_KEY
    SQLALCHEMY_TRACK_MODIFICATIONS = False  # Unused but avoids warnings if SQLAlchemy added
    MAX_CONTENT_LENGTH      = 16 * 1024 * 1024   # 16 MB max upload
    JSON_SORT_KEYS          = False
    DATABASE_PATH           = DATABASE_PATH
    EXPORTS_DIR             = EXPORTS_DIR
    LOGS_DIR                = LOGS_DIR
    LOG_FILE                = LOG_FILE


class DevelopmentConfig(BaseConfig):
    """Development environment -- debug on, verbose logging."""
    DEBUG    = True
    TESTING  = False


class ProductionConfig(BaseConfig):
    """Production environment -- debug off, stricter settings."""
    DEBUG    = False
    TESTING  = False


class TestingConfig(BaseConfig):
    """Test environment."""
    DEBUG    = True
    TESTING  = True


# Map env name -> config class
config_map = {
    "development": DevelopmentConfig,
    "production":  ProductionConfig,
    "testing":     TestingConfig,
}


def get_config(env: str = None) -> BaseConfig:
    """Return the appropriate config class based on FLASK_ENV or env arg."""
    env = env or os.environ.get("FLASK_ENV", "development")
    return config_map.get(env, DevelopmentConfig)

