"""Extends the Instagram token's life by another 60 days and saves it for the workflow."""
import os
import sys

import requests

resp = requests.get(
    "https://graph.instagram.com/refresh_access_token",
    params={"grant_type": "ig_refresh_token", "access_token": os.environ["IG_TOKEN"]},
    timeout=30,
)
if not resp.ok:
    sys.exit(f"Refresh failed {resp.status_code}: {resp.text}")

data = resp.json()
token = data["access_token"]
print(f"::add-mask::{token}")  # keep it out of the logs
print("Refreshed. Expires in (seconds):", data.get("expires_in"))

with open("new_token.txt", "w", encoding="utf-8") as f:
    f.write(token)
