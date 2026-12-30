"""Settings from the environment, and the database location saved by the admin panel."""

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class DatabaseConfig(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=3306, ge=1, le=65535)
    name: str = Field(default="blink1082", min_length=1, max_length=64)
    user: str = Field(default="blink1082", min_length=1, max_length=128)
    password: str = Field(default="", repr=False)


class Settings(BaseSettings):
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "blink1082"
    db_user: str = "blink1082"
    db_password: str = Field(default="", repr=False)
    log_level: str = "INFO"
    data_dir: Path = Path("data")
    static_dir: Path = Path("static")
    modules_dir: Path = Path("modules")

    @property
    def database_file(self) -> Path:
        return self.data_dir / "database.json"

    def load_database(self) -> DatabaseConfig:
        """The location saved in the admin panel wins over the environment."""
        if self.database_file.exists():
            return DatabaseConfig.model_validate_json(self.database_file.read_text())
        return DatabaseConfig(
            host=self.db_host,
            port=self.db_port,
            name=self.db_name,
            user=self.db_user,
            password=self.db_password,
        )

    def save_database(self, config: DatabaseConfig) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        temp = self.database_file.with_suffix(".tmp")
        # Only the app's own user may read the file, because it holds the password.
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(config.model_dump(), file, indent=2)
        temp.replace(self.database_file)
