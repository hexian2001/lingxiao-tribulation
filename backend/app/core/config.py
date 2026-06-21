"""统一运行时配置。所有可调项必须经此入口，禁止散落 os.getenv。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LX_",
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- LLM ----
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "your-api-key-here"
    llm_model: str = "your-model-name"
    llm_temperature: float = 0.4
    llm_max_tokens: int = 4096
    llm_timeout: float = 120.0

    # ---- HTTP ----
    host: str = "0.0.0.0"
    port: int = 8077
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["*"])

    # ---- Bench ----
    bench_host: str = "127.0.0.1"
    bench_ports: dict[str, int] = Field(default_factory=lambda: {
        "sqli": 7101,
        "ssti": 7102,
        "jwt_idor": 7103,
        "lfi": 7104,
        "cmdinject": 7105,
    })

    # ---- Storage ----
    data_dir: Path = Path("./.lingxiao_runs")
    db_path: Path = Path("./.lingxiao_runs/tribulation.db")
    http_proxy: str = ""  # e.g. http://192.168.2.2:7890

    # ---- Planner ----
    planner_max_depth: int = 6
    planner_ucb_c: float = 1.4
    planner_replan_every: int = 2  # 每跑 N 步 evidence-driven replan

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
