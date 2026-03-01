from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    nhl_cache_db: str = "data/nhl_cache.db"
    use_mock_data: bool = False

    schedule_ttl: int = 900  # 15 min
    standings_ttl: int = 3600  # 1h
    team_stats_ttl: int = 3600  # 1h

    odds_api_key: str = ""

    host: str = "0.0.0.0"
    port: int = 8000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")
