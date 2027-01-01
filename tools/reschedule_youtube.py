"""Ek upload ho chuki YouTube video ka public hone ka waqt (publishAt) badlo.
VIDEO_ID aur PUBLISH_AT (UTC, jaise 2027-01-01T08:00:00Z) env se."""
import json, os, sys, urllib.parse, urllib.request, urllib.error

def call(method, url, data=None, headers=None, body=None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    if data is not None:
        req.data = urllib.parse.urlencode(data).encode()
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")

vid, when = os.environ["VIDEO_ID"], os.environ["PUBLISH_AT"]
code, j = call("POST", "https://oauth2.googleapis.com/token", data={
    "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
    "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
if "access_token" not in j:
    sys.exit(f"login {code}: {j.get('error')}")
print("scope:", j.get("scope"))
auth = {"Authorization": f"Bearer {j['access_token']}"}
code, j = call("GET", "https://www.googleapis.com/youtube/v3/videos?" +
               urllib.parse.urlencode({"part": "status", "id": vid}), headers=auth)
if code >= 400 or not j.get("items"):
    sys.exit(f"videos.list {code}: {json.dumps(j.get('error', j))[:400]}")
status = j["items"][0]["status"]
print("pehle:", json.dumps(status))
if status.get("privacyStatus") != "private" or not status.get("publishAt"):
    sys.exit("video scheduled (private + publishAt) nahi hai, kuch nahi badla")
keep = {k: status[k] for k in ("privacyStatus", "embeddable", "license", "publicStatsViewable",
                               "selfDeclaredMadeForKids", "containsSyntheticMedia") if k in status}
keep["publishAt"] = when
code, j = call("PUT", "https://www.googleapis.com/youtube/v3/videos?part=status", headers=auth,
               body={"id": vid, "status": keep})
if code >= 400:
    sys.exit(f"videos.update {code}: {json.dumps(j.get('error', j))[:400]}")
print("baad:", json.dumps(j.get("status")))
