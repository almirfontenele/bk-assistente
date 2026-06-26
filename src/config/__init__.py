"""Configuration package – initialises environment and exposes shared settings."""

from dotenv import load_dotenv

# Load .env.local when present (overrides system env for local development).
load_dotenv(".env.local", override=False)
load_dotenv(".env", override=False)
