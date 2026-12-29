"""Load development settings once. Cloud deployments receive their environment directly."""

import os
from pathlib import Path

from dotenv import load_dotenv

env = os.environ
cloud = bool(env.get("VERCEL")) and env.get("VERCEL_ENV") != "development"
if not cloud and env.get("APP_ENV", "development") == "development":
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
local = env.get("APP_ENV") == "development" and not cloud
origin = env.get("APP_ORIGIN", "")
prefix = "" if local else "__Host-"
