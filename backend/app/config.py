"""Centralized configuration. Never commit real credentials."""
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./twiggy.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
TOKEN_TTL_HOURS = int(os.getenv("TOKEN_TTL_HOURS", "24"))
if not 1 <= TOKEN_TTL_HOURS <= 168:
    raise ValueError("TOKEN_TTL_HOURS must be between 1 and 168")
