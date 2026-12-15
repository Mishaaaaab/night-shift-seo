"""Saves the Google token from the clipboard to .env and checks that it works.

Copy the line GOOGLE_WEBHOOK_TOKEN=... from the Apps Script log, then run: python set_token.py
The token is never printed.
"""
import json
import pathlib
import re
import subprocess
import urllib.request

ENV = pathlib.Path(__file__).resolve().parent / ".env"
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def clipboard_token():
    text = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                          capture_output=True, text=True).stdout
    found = re.search(UUID + UUID, re.sub(r"\s", "", text))
    return found.group() if found else None


def main():
    settings = ENV.read_text(encoding="utf-8-sig")
    url = re.search(r"^GOOGLE_WEBHOOK_URL=(\S+)", settings, re.M)
    if not url:
        raise SystemExit("First put GOOGLE_WEBHOOK_URL into .env")
    while True:
        input("Copy the token in the browser, then press Enter here... ")
        token = clipboard_token()
        if not token:
            print("No token in the clipboard. Copy the whole value after GOOGLE_WEBHOOK_TOKEN= and try again.")
            continue
        body = json.dumps({"token": token, "rows": []}).encode()  # empty rows: checks the token, writes nothing
        request = urllib.request.Request(url.group(1), data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as r:
            error = json.loads(r.read()).get("error")
        if error == "Wrong token":
            print("Google did not accept this token. Copy it again.")
            continue
        ENV.write_text(re.sub(r"^GOOGLE_WEBHOOK_TOKEN=.*$", f"GOOGLE_WEBHOOK_TOKEN={token}", settings, flags=re.M),
                       encoding="utf-8")
        print("Token works and is saved to .env")
        return


if __name__ == "__main__":
    main()
