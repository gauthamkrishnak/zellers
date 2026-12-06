"""Create or remove the labeled listings for the public Zellers demo."""

import argparse
import json
import secrets
from pathlib import Path

import requests

from products import products
from constants import DEMO_LISTING_PREFIX as LABEL, DEMO_LISTING_NOTICE as NOTICE

ROOT = Path(__file__).resolve().parent.parent
API = "https://zellers-api.onrender.com"
ACCOUNT_FILE = ROOT / ".local-private" / "zellers-render-demo.json"
CATALOG = [item for item in products if item["id"] in {1, 2, 3, 4, 5, 6}]


def request(session, method, path, expected, **kwargs):
    response = session.request(method, API + path, timeout=90, allow_redirects=False, **kwargs)
    if response.status_code not in expected:
        raise SystemExit(f"{method} {path} returned HTTP {response.status_code}.")
    return response


def demo_credentials(action):
    if ACCOUNT_FILE.exists():
        return json.loads(ACCOUNT_FILE.read_text(encoding="utf-8"))
    if action == "remove":
        raise SystemExit("Demo account file is missing. No listings were removed.")
    ACCOUNT_FILE.parent.mkdir(exist_ok=True)
    account = {
        "email": f"zellers-demo-{secrets.token_hex(6)}@example.com",
        "password": secrets.token_urlsafe(32),
    }
    with ACCOUNT_FILE.open("x", encoding="utf-8") as file:
        json.dump(account, file)
    return account


def manage_listings(action):
    credentials = demo_credentials(action)
    with requests.Session() as session:
        login = request(session, "POST", "/login", (200, 401), json=credentials)
        if login.status_code == 401:
            if action == "remove":
                raise SystemExit("Could not sign in to the demo account. No listings were removed.")
            username = credentials["email"].split("@")[0]
            request(session, "POST", "/register", (200, 201), json={**credentials, "username": username})
            login = request(session, "POST", "/login", (200,), json=credentials)
        session.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

        listings = request(session, "GET", "/my-listings", (200,)).json()
        tagged = [
            listing for listing in listings
            if listing["title"].startswith(LABEL)
            and (listing.get("desc") or "").startswith(NOTICE)
        ]
        if action == "remove":
            for listing in tagged:
                request(session, "DELETE", f"/products/{int(listing['id'])}", (200, 404))
                print(f"Removed {listing['title']}")
            print(f"Demo listings removed: {len(tagged)}")
            return

        existing_titles = {listing["title"] for listing in tagged}
        for item in CATALOG:
            title = LABEL + item["title"]
            if title in existing_titles:
                continue
            fields = {key: item[key] for key in ("price", "type", "location", "brand") if item.get(key)}
            fields.update(title=title, desc=f"{NOTICE} {item['desc']}")
            image = ROOT / "client" / "src" / "assets" / item["image"]
            with image.open("rb") as file:
                request(session, "POST", "/products/", (201,), data=fields,
                        files={"image": (image.name, file, "image/jpeg")})
            print(f"Created {title}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("add", "remove"))
    manage_listings(parser.parse_args().action)
