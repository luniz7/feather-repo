import json
import io
import hashlib
import plistlib
import zipfile
import urllib.request
import urllib.error
import time
import os
from pathlib import Path

APPS = {
    "com.34306.jinsb": "34306/jinsb",
    "com.roooot.lara": "Eld3rly/lara-f2",
    "com.zeroxjf.ios-cyanide1": "kolbicz/Cyanide-terminus",
    "com.hitori.samae": "Mikasa-san/Samae"
}

def fetch(url):
    headers = {
        "User-Agent": "Luniz7-Repo-Updater"
    }

    token = os.environ.get("GH_TOKEN")

    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"

    for attempt in range(5):
        try:
            request = urllib.request.Request(
                url, headers=headers
            )
            with urllib.request.urlopen(
                request, timeout=120
            ) as response:
                return response.read()

        except (urllib.error.URLError, TimeoutError) as error:
            if isinstance(error, urllib.error.HTTPError):
                if error.code not in (429, 500, 502, 503, 504):
                    raise

            if attempt == 4:
                raise

            delay = 5 * (2 ** attempt)
            print(f"Retry {attempt + 1}/4 in {delay}s: {error}")
            time.sleep(delay)


def update(app, upstream):
    releases = json.loads(fetch(
        f"https://api.github.com/repos/{upstream}/releases"
    ))

    candidates = [
        (release, asset)
        for release in releases
        if not release["draft"]
        for asset in release["assets"]
        if asset["name"].lower().endswith(".ipa")
    ]

    if not candidates:
        raise RuntimeError("No IPA releases found")

    release, asset = max(
        candidates,
        key=lambda item: item[0]["published_at"]
    )

    if (
        app["downloadURL"] == asset["browser_download_url"]
        and app["size"] == asset["size"]
        and app.get("versionDate") == release["published_at"]
    ):
        print(app["name"], "- Already up to date")
        return

    ipa = fetch(asset["browser_download_url"])

    if len(ipa) != asset["size"]:
        raise RuntimeError("IPA size mismatch")

    checksum = next(
        (a for a in release["assets"]
         if a["name"] == asset["name"] + ".sha256"),
        None
    )

    if checksum:
        expected = fetch(
            checksum["browser_download_url"]
        ).decode().split()[0].lower()

        actual = hashlib.sha256(ipa).hexdigest()

        if expected != actual:
            raise RuntimeError("SHA-256 checksum mismatch")

        print(app["name"], "- Checksum verified")

    with zipfile.ZipFile(io.BytesIO(ipa)) as z:
        plist = next(
            n for n in z.namelist()
            if n.startswith("Payload/")
            and n.endswith(".app/Info.plist")
            and n.count("/") == 2
        )

        info = plistlib.loads(z.read(plist))

    if info["CFBundleIdentifier"] != app["bundleIdentifier"]:
        raise RuntimeError("Unexpected bundle identifier")

    version = {
        "version": info["CFBundleShortVersionString"],
        "buildVersion": info["CFBundleVersion"],
        "date": release["published_at"],
        "localizedDescription": release["tag_name"],
        "downloadURL": asset["browser_download_url"],
        "size": asset["size"],
        "minOSVersion": info.get("MinimumOSVersion", "16.0")
    }

    previous = app.get("versions", [])

    app.update({
        "version": version["version"],
        "versionDate": version["date"],
        "versionDescription": version["localizedDescription"],
        "downloadURL": version["downloadURL"],
        "size": version["size"],
        "minOSVersion": version["minOSVersion"]
    })

    app["versions"] = [version] + [
        v for v in previous
        if v["downloadURL"] != version["downloadURL"]
    ]

    print(app["name"], "- Updated to", version["version"])

path = Path("apps.json")
source = json.loads(path.read_text())

for app in source["apps"]:
    upstream = APPS.get(app["bundleIdentifier"])

    if not upstream:
        continue

    try:
        update(app, upstream)
    except Exception as error:
        print(f"::warning::{app['name']}: {error}")

path.write_text(json.dumps(source, indent=2) + "\n")
