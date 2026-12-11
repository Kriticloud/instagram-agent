"""Daily Instagram poster (free stack: GitHub Actions + Gemini free tier + Instagram API).

Reads today's row from posts.csv, writes a caption with Gemini (unless you wrote one
yourself), then publishes the image to Instagram. Safe to re-run: each date is posted once.
"""
import csv
import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

API = "https://graph.instagram.com/v26.0"
TZ = ZoneInfo("Asia/Kolkata")

# ---- Edit these -------------------------------------------------------------
BRAND_VOICE = "warm, simple and practical"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")  # choose one your free tier allows
# -----------------------------------------------------------------------------

DRY_RUN = os.getenv("DRY_RUN", "").lower() in ("1", "true", "yes")
AI_LABEL = os.getenv("AI_LABEL", "").lower() in ("1", "true", "yes")  # set if images are AI-made


def check(resp):
    """Return JSON, or stop with Instagram's own error message."""
    if not resp.ok:
        sys.exit(f"API error {resp.status_code}: {resp.text}")
    return resp.json()


def headers():
    return {"Authorization": f"Bearer {os.environ['IG_TOKEN']}"}


def todays_row(day):
    with open("posts.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["date"].strip() == day:
                return row
    return None


def already_posted(day):
    try:
        with open("posted.txt", encoding="utf-8") as f:
            return day in f.read().split()
    except FileNotFoundError:
        return False


def mark_posted(day):
    with open("posted.txt", "a", encoding="utf-8") as f:
        f.write(day + "\n")


def make_caption(topic):
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = (
        f"Write an Instagram caption in a {BRAND_VOICE} voice about: {topic}. "
        "Maximum 100 words. Finish with 5 relevant hashtags. "
        "Return only the caption text, nothing else."
    )
    resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    return resp.text.strip()[:2200]  # Instagram caption limit


def image_url(filename):
    base = os.getenv("IMAGE_BASE_URL")  # optional: use Cloudinary/Supabase instead of GitHub
    if base:
        return f"{base.rstrip('/')}/{filename}"
    repo = os.environ["GITHUB_REPOSITORY"]  # set automatically inside GitHub Actions
    branch = os.getenv("GITHUB_REF_NAME", "main")
    return f"https://raw.githubusercontent.com/{repo}/{branch}/images/{filename}"


def ig_user_id():
    if os.getenv("IG_USER_ID"):
        return os.environ["IG_USER_ID"]
    me = check(requests.get(f"{API}/me", headers=headers(),
                            params={"fields": "user_id,username"}, timeout=30))
    item = me["data"][0] if "data" in me else me  # API may wrap the result in a list
    return str(item["user_id"])


def create_container(ig_id, url, caption):
    body = {"image_url": url, "caption": caption}
    if AI_LABEL:
        body["is_ai_generated"] = True
    resp = requests.post(f"{API}/{ig_id}/media", headers=headers(), json=body, timeout=60)
    return check(resp)["id"]


def wait_ready(container_id, tries=12):
    for _ in range(tries):
        resp = requests.get(f"{API}/{container_id}", headers=headers(),
                            params={"fields": "status_code"}, timeout=30)
        status = check(resp).get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram could not process the image (status: {status})")
        time.sleep(5)
    sys.exit("Timed out waiting for Instagram to process the image")


def publish(ig_id, container_id):
    resp = requests.post(f"{API}/{ig_id}/media_publish", headers=headers(),
                         json={"creation_id": container_id}, timeout=60)
    return check(resp)


def main():
    day = os.getenv("POST_DATE") or datetime.now(TZ).date().isoformat()

    if already_posted(day):
        print(f"{day}: already posted, nothing to do.")
        return

    row = todays_row(day)
    if not row:
        print(f"{day}: no row in posts.csv, skipping.")
        return

    caption = (row.get("caption") or "").strip() or make_caption(row["topic"])
    url = image_url(row["image"].strip())
    print(f"Date: {day}\nImage: {url}\nCaption:\n{caption}\n")

    if DRY_RUN:
        print("Dry run: nothing was posted.")
        return

    ig_id = ig_user_id()
    container_id = create_container(ig_id, url, caption)
    wait_ready(container_id)
    media = publish(ig_id, container_id)
    mark_posted(day)
    print("Published. Media id:", media.get("id"))


if __name__ == "__main__":
    main()
