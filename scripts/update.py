import json
import io
import plistlib
import zipfile
import urllib.request
from pathlib import Path

UPSTREAM = "kolbicz/Cyanide-terminus"

def fetch(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Feather-Repo-Updater"}
    )
    with urllib.request.urlopen(request, timeout=120) as r:
        return r.read()

releases = json.loads(fetch(
    f"https://api.github.com/repos/{UPSTREAM}/releases"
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

path = Path("apps.json")
source = json.loads(path.read_text())
app = source["apps"][0]

if (
    app["downloadURL"] == asset["browser_download_url"]
    and app["size"] == asset["size"]
    and app.get("versionDate") == release["published_at"]
):
    print("Already up to date")
    raise SystemExit(0)

print("Downloading:", asset["name"])

ipa = fetch(asset["browser_download_url"])

with zipfile.ZipFile(io.BytesIO(ipa)) as z:
    plist = next(
        n for n in z.namelist()
        if n.startswith("Payload/")
        and n.endswith(".app/Info.plist")
        and n.count("/") == 2
    )
    info = plistlib.loads(z.read(plist))

version = {
    "version": info["CFBundleShortVersionString"],
    "buildVersion": info["CFBundleVersion"],
    "date": release["published_at"],
    "localizedDescription": release["tag_name"],
    "downloadURL": asset["browser_download_url"],
    "size": asset["size"],
    "minOSVersion": info.get("MinimumOSVersion", "16.0")
}

app.update({
    "name": info.get("CFBundleDisplayName", "Cyanide"),
    "bundleIdentifier": info["CFBundleIdentifier"],
    "version": version["version"],
    "versionDate": version["date"],
    "versionDescription": release["tag_name"],
    "localizedDescription": "Cyanide Terminus " + release["tag_name"],
    "downloadURL": version["downloadURL"],
    "size": version["size"],
    "minOSVersion": version["minOSVersion"]
})

previous = app.get("versions", [])
app["versions"] = [version] + [
    v for v in previous
    if v["downloadURL"] != version["downloadURL"]
]

path.write_text(json.dumps(source, indent=2) + "\n")

print("Updated to:", version["version"], release["tag_name"])
