# Authenticated loopback-only BAND NODE sharing instance.
import argparse
import hashlib
import hmac
import json
import secrets
from pathlib import Path

from flask import Response, request
import app as score

BASE = Path(__file__).resolve().parent
AUTH = BASE / "data" / "band-auth.json"
SHARED = BASE / "data" / "band-projects"

def digest(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()

def initialize():
    if AUTH.exists():
        raise SystemExit("Credentials already exist; refusing to overwrite.")
    accounts = {name: secrets.token_urlsafe(24) for name in ("owner", "node")}
    AUTH.parent.mkdir(exist_ok=True)
    with AUTH.open("x", encoding="utf-8") as f:
        json.dump({k: digest(v) for k,v in accounts.items()}, f)
    print(json.dumps(accounts))

def configure(hosts=(), workspace=SHARED, auth_path=AUTH):
    # This process must not serve the personal projects tree.
    data = BASE / "data"
    workspace = Path(workspace).resolve()
    private = (data / "projects").resolve()
    if workspace == private or private in workspace.parents or workspace in private.parents:
        raise ValueError("Shared workspace must be separate from personal projects.")
    account_hashes = json.loads(Path(auth_path).read_text(encoding="utf-8"))
    if set(account_hashes) != {"owner", "node"} or any(
        not isinstance(v, str) or len(v) != 64 for v in account_hashes.values()
    ):
        raise ValueError("Invalid account configuration.")
    workspace.mkdir(parents=True, exist_ok=True)
    score.root = workspace
    score.app.config.update(TRUSTED_HOSTS=["localhost", "127.0.0.1", *hosts],
                            MAX_CONTENT_LENGTH=100*1024**2)
    @score.app.before_request
    def authenticate():
        creds = request.authorization
        supplied = creds.password if creds and creds.type == "basic" and isinstance(creds.password, str) else ""
        user = creds.username if creds and creds.type == "basic" else ""
        expected = account_hashes.get(user, "0"*64)
        if user not in account_hashes or not hmac.compare_digest(digest(supplied), expected):
            return Response("BAND NODE login required.", 401,
                           {"WWW-Authenticate": 'Basic realm="BAND NODE Score", charset="UTF-8"'})
        if request.method == "DELETE" and user != "owner":
            return Response("Only the owner can delete shared projects.",403)
        if request.method not in ("GET","HEAD","OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and origin not in ("https://"+request.host, "http://"+request.host):
                return Response("Origin rejected.",403)
            # Bound concurrent heavy jobs and the overall number of stored projects.
            if request.method == "POST" and (request.path in ("/projects","/keyboard","/drumAI") or request.path.endswith("/sheets")):
                with score.lock:
                    if len(score.active) >= 2:
                        return Response("Analysis queue busy; try again after completion.",429)
                    if sum(1 for _ in score.root.glob("*/state.json")) >= 50:
                        return Response("Shared project limit reached; contact owner.",507)
    @score.app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
    return score.app

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--init", action="store_true")
    p.add_argument("--host", action="append", default=[])
    p.add_argument("--port", type=int, default=5081)
    args=p.parse_args()
    if args.init:
        initialize()
        return
    from waitress import serve
    app=configure(args.host)
    serve(app, host="127.0.0.1", port=args.port, threads=4,
          max_request_body_size=100*1024**2, channel_timeout=120,
          clear_untrusted_proxy_headers=True)

if __name__ == "__main__":
    main()
