"""
All configuration in one place, read once from the project-root .env (environment variables override it).
Every module imports `settings` from here instead of reading the environment itself.
"""
import socket
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


def lan_ip() -> str:
    """This machine's address on the local network (no packet is sent), so a phone can open links to it."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # Demo fixtures are opt-in and never added during normal startup.
    demo_data_enabled: bool = False

    # Services
    port: int = 5000
    web_port: int = 3000
    # Base URL printed in certificate QR codes; empty = http://<this machine's LAN address>:<web_port>
    public_base_url: str = Field("", validation_alias=AliasChoices("PUBLIC_BASE_URL", "FRONTEND_URL"))

    # Database and auth
    mongo_uri: str = "mongodb://localhost:27017/artportal"
    jwt_secret: str = "super-secret-key-change-in-production"

    # OCR
    tesseract_cmd: str = ""

    # Blockchain: where the API's chain keeps its blocks between runs
    chain_dir: Path = ROOT / "var" / "chain"

    # API Setu / DigiLocker sandbox
    api_setu_client_id: str = "mock-client-id"
    api_setu_client_secret: str = "mock-client-secret"

    @property
    def verify_base_url(self) -> str:
        return (self.public_base_url or f"http://{lan_ip()}:{self.web_port}").rstrip("/")



settings = Settings()
