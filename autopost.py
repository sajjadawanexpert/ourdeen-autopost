#!/usr/bin/env python3
"""
ourdeen_journey auto-poster.

Reads schedule.csv, finds reels whose time (Pakistan time) has come, posts them
to Instagram (Instagram API with Instagram Login) and YouTube (Data API v3, as a
Short), and writes the result into the instagram_status / youtube_status columns.

Runs on GitHub Actions every hour (see .github/workflows/autopost.yml).
Only the Python standard library is used, so nothing needs to be installed.

Status values (one column per platform):
  (blank)            waiting for its time
  skip               never post this one on this platform
  waiting | <id>     Instagram is still processing the video; next run publishes it
  retry | <error>    failed once; the next run tries once more
  failed | <error>   failed twice; fix the problem, then clear the cell to try again
  late | ...         its time passed more than MAX_LATE_HOURS ago; clear the cell to post it
  done | <link> | <time>   posted
  scheduled | <link> | <publish time> | <time>
                     YouTube only: uploaded early as private; YouTube itself makes it
                     public at its time (status.publishAt). Never uploaded again.

Environment (GitHub secrets / variables):
  IG_ACCESS_TOKEN                      Instagram long-lived token (60 days)
  YT_CLIENT_ID, YT_CLIENT_SECRET,
  YT_REFRESH_TOKEN                     YouTube OAuth keys
  VIDEO_BASE_URL     (optional)        public folder URL for the videos; default is the
                                       raw.githubusercontent.com link of this repo's videos/ folder
  MAX_LATE_HOURS     (optional, 12)    don't post anything more than this many hours late
  MAX_POSTS_PER_RUN  (optional, 3)
  YT_AHEAD_HOURS     (optional, 30)    upload a public YouTube reel this many hours early,
                                       scheduled with YouTube's own publish time (0 = off)
  IG_TOKEN_DATE      (optional)        date the Instagram token was made, e.g. 2026-12-20;
                                       from day 50 one run a day fails, so GitHub emails a reminder
  DRY_RUN=1                            check keys, files and links; post nothing, change nothing
  POST_NOW=<reel>                      post this one row now, whatever its date (for tests)

Instagram:
  instagram_time     (column, optional)  Instagram ka apna waqt, jaise 9:00 PM. Khali ho to `time` wala waqt.
                                         YouTube hamesha `time` par chalta hai.
  Cover: covers/<reel>_cover.jpg ho to Instagram par bhi wahi cover lagta hai (cover_url).
  AI label: har reel par Instagram ka "AI info" label lagta hai (is_ai_generated). IG_AI_LABEL=false se band.
  Facebook Login: variable IG_USER_ID (Instagram business account id) ho to graph.facebook.com istemal
  hota hai, aur IG_ACCESS_TOKEN mein Facebook Page ka long-lived token hona chahiye (yeh khatam nahi hota).
  Token (sirf Instagram Login): har asli run mein Instagram token 60 din ke liye naya kiya jata hai (refresh_access_token). Agar
  Instagram naya token de aur secret GH_SECRETS_TOKEN (GitHub token, "Secrets: Read and write") ho, to
  naya token khud IG_ACCESS_TOKEN secret mein likh diya jata hai.
  Make.com raat 9 baje workflow_dispatch (dry_run=false) se yeh script chalata hai, kyunke GitHub ka apna
  schedule ghanton der se chalta hai aur Instagram pehle se schedule nahi karne deta.

Cover: agar covers/<reel>_cover.jpg mojood ho (jaise covers/reel08_cover.jpg), to YouTube upload ke
foran baad wohi thumbnail laga diya jata hai, aur upload ke 40 minute se 30 ghante tak har run mein dobara bhi,
kyunke YouTube video process hone ke baad foran wala cover hata kar video ki tasveer laga deta hai. Cover na lage to upload phir bhi "done/scheduled" rehti hai,
sirf log mein likha aata hai.
"""

import csv
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEDULE = os.environ.get("SCHEDULE_FILE", os.path.join(HERE, "schedule.csv"))
VIDEO_DIR = os.environ.get("VIDEO_DIR", os.path.join(HERE, "videos"))
# Agar videos galti se .github/workflows/videos mein upload hui hon, to wahan se le lo.
_ALT_DIR = os.path.join(HERE, ".github", "workflows", "videos")
if "VIDEO_DIR" not in os.environ and not os.path.isdir(VIDEO_DIR) and os.path.isdir(_ALT_DIR):
    VIDEO_DIR = _ALT_DIR
COVER_DIR = os.environ.get("COVER_DIR", os.path.join(HERE, "covers"))
PKT = ZoneInfo("Asia/Karachi")
# Do tareeqe: IG_USER_ID (variable) ho to Facebook Login (graph.facebook.com, Page token, kabhi khatam
# nahi hota); na ho to Instagram Login (graph.instagram.com, 60 din ka token jo har run mein naya hota hai).
IG_USER_ID = os.environ.get("IG_USER_ID", "").strip()
FB_MODE = bool(IG_USER_ID)
IG_HOST = "https://graph.facebook.com" if FB_MODE else "https://graph.instagram.com"
IG_VERSION = os.environ.get("IG_API_VERSION", "v25.0")
IG_AI_LABEL = os.environ.get("IG_AI_LABEL", "true").strip().lower() not in ("0", "false", "no")
UA = "ourdeen-autopost/1.0"

ENV = os.environ


def env_int(name, default):
    try:
        return int(ENV.get(name, "") or default)
    except ValueError:
        return default


MAX_LATE_HOURS = env_int("MAX_LATE_HOURS", 12)
MAX_POSTS_PER_RUN = env_int("MAX_POSTS_PER_RUN", 3)
YT_AHEAD_HOURS = env_int("YT_AHEAD_HOURS", 30)
DRY_RUN = ENV.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes")
POST_NOW = ENV.get("POST_NOW", "").strip()

problems = []  # anything here makes the run fail, so GitHub sends an email


def log(msg):
    print(msg, flush=True)


def now_pkt():
    return dt.datetime.now(PKT)


def stamp():
    return now_pkt().strftime("%d %b %Y %I:%M %p")


# ---------------------------------------------------------------- date / time

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(text):
    s = text.strip().replace(",", " ")
    if not s:
        return None
    parts = s.replace("-", " ").replace("/", " ").replace(".", " ").split()
    # drop a weekday word in front, e.g. "Juma 18 Dec 2026"
    while parts and not parts[0].isdigit() and parts[0][:3].lower() not in MONTHS:
        parts = parts[1:]
    if len(parts) != 3:
        raise ValueError(f"date samajh nahi aayi: {text!r} (likhein jaise 17 Dec 2026)")
    a, b, c = parts
    if a.isdigit() and len(a) == 4:  # 2026-12-17
        return dt.date(int(a), int(b), int(c))
    if not b.isdigit():  # 17 Dec 2026
        return dt.date(int(c), MONTHS[b[:3].lower()], int(a))
    if not a.isdigit():  # Dec 17 2026
        return dt.date(int(c), MONTHS[a[:3].lower()], int(b))
    d, m, y = int(a), int(b), int(c)
    if m > 12 and d <= 12:  # 12/17/2026 written month-first
        d, m = m, d
    if y < 100:
        y += 2000
    return dt.date(y, m, d)


def parse_time(text):
    s = text.strip().upper().replace(".", "")
    if not s:
        raise ValueError("waqt khali hai")
    ampm = None
    for tag in ("AM", "PM"):
        if s.endswith(tag):
            ampm, s = tag, s[:-2].strip()
    if ":" in s:
        h, m = s.split(":")[:2]
    else:
        h, m = s, "0"
    h, m = int(h), int(m)
    if ampm == "PM" and h != 12:
        h += 12
    if ampm == "AM" and h == 12:
        h = 0
    return dt.time(h, m)


# ---------------------------------------------------------------- http helpers

class ApiError(Exception):
    pass


def http(method, url, params=None, data=None, headers=None, body=None, timeout=120):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    hdrs = {"User-Agent": UA}
    hdrs.update(headers or {})
    payload = body
    if data is not None:
        payload = urllib.parse.urlencode(data).encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=payload, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, dict(r.headers), raw
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, dict(e.headers), raw


def as_json(raw):
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        return {"raw": raw[:300].decode("utf-8", "replace")}


def short(text, n=180):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


# ---------------------------------------------------------------- Instagram

class Instagram:
    def __init__(self, token):
        self.token = token
        self.user_id = None
        self.username = None

    def call(self, method, path, **params):
        params["access_token"] = self.token
        url = f"{IG_HOST}/{IG_VERSION}/{path}"
        if method == "GET":
            code, _, raw = http("GET", url, params=params)
        else:
            code, _, raw = http("POST", url, data=params)
        j = as_json(raw)
        if code >= 400 or "error" in j:
            err = j.get("error", j)
            msg = err.get("error_user_msg") or err.get("message") or str(err)
            if err.get("code") == 190:
                msg = ("Instagram token khatam ya ghalat hai, naya " + ("Page token" if FB_MODE else "token")
                       + " GitHub secret IG_ACCESS_TOKEN mein daalein. (" + msg + ")")
            raise ApiError(f"Instagram {code}: {short(msg)}")
        return j

    def login(self):
        if FB_MODE:
            me = self.call("GET", IG_USER_ID, fields="id,username")
            self.user_id = me.get("id") or IG_USER_ID
            self.username = me.get("username")
            return self.username
        me = self.call("GET", "me", fields="user_id,username")
        self.user_id = me.get("user_id") or me.get("id")
        self.username = me.get("username")
        if not self.user_id:
            raise ApiError(f"Instagram: account id nahi mila: {short(me)}")
        return self.username

    def quota(self):
        try:
            j = self.call("GET", f"{self.user_id}/content_publishing_limit", fields="quota_usage,config")
            return short(j)
        except ApiError as e:
            return str(e)

    def create(self, video_url, caption, cover_url=None, ai_label=False):
        params = dict(media_type="REELS", video_url=video_url, caption=caption, share_to_feed="true")
        if cover_url:
            params["cover_url"] = cover_url
        if ai_label:
            params["is_ai_generated"] = "true"
        j = self.call("POST", f"{self.user_id}/media", **params)
        return j["id"]

    def refresh(self):
        """Long-lived token ko 60 din ke liye naya karta hai. Naya token string lautata hai."""
        code, _, raw = http("GET", f"{IG_HOST}/refresh_access_token",
                            params={"grant_type": "ig_refresh_token", "access_token": self.token})
        j = as_json(raw)
        if code >= 400 or "access_token" not in j:
            err = j.get("error", j)
            raise ApiError(f"Instagram token refresh {code}: {short(err.get('message') if isinstance(err, dict) else err)}")
        days = int(j.get("expires_in", 0)) // 86400
        return j["access_token"], days

    def status(self, container_id):
        j = self.call("GET", container_id, fields="status_code,status")
        return j.get("status_code"), j.get("status", "")

    def publish(self, container_id):
        j = self.call("POST", f"{self.user_id}/media_publish", creation_id=container_id)
        media_id = j["id"]
        link = media_id
        try:
            link = self.call("GET", media_id, fields="permalink").get("permalink") or media_id
        except ApiError:
            pass
        return link

    def wait(self, container_id, max_seconds=480):
        start = time.time()
        while True:
            code, detail = self.status(container_id)
            log(f"    Instagram processing: {code}")
            if code in ("FINISHED", "PUBLISHED"):
                return code
            if code in ("ERROR", "EXPIRED"):
                raise ApiError(f"Instagram ne video process nahi ki ({code}): {short(detail)}")
            if time.time() - start > max_seconds:
                return "IN_PROGRESS"
            time.sleep(20)


# ---------------------------------------------------------------- YouTube

# YouTube settings for every upload (YouTube Data API v3, videos.insert):
#   categoryId 27 = Education, Urdu text and audio, made for kids = no,
#   containsSyntheticMedia = yes (AI voice: "altered or synthetic content" label).
YT_CATEGORY = os.environ.get("YT_CATEGORY_ID", "27")
YT_LANGUAGE = os.environ.get("YT_LANGUAGE", "ur")


def youtube_tags(r):
    """Tags: the youtube_tags column if the sheet has one, else the hashtags in the description."""
    raw = (r.get("youtube_tags") or "").strip()
    if raw:
        words = [t.strip().lstrip("#") for t in raw.split(",")]
    else:
        words = re.findall(r"#(\w+)", r.get("youtube_description") or "")
    tags, total = [], 0
    for t in words:
        if len(t) < 2 or len(t) > 100 or t.lower() in (x.lower() for x in tags):
            continue
        cost = len(t) + (2 if " " in t else 0) + (1 if tags else 0)
        if total + cost > 450:  # YouTube allows 500 in total; keep a margin
            break
        tags.append(t)
        total += cost
    return tags


def youtube_meta(title, description, privacy, tags=None, publish_at=None):
    snippet = {"title": title, "description": description, "categoryId": YT_CATEGORY,
               "defaultLanguage": YT_LANGUAGE, "defaultAudioLanguage": YT_LANGUAGE}
    if tags:
        snippet["tags"] = tags
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True}
    if publish_at:
        # YouTube makes the video public by itself at this time; it must be uploaded as private.
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"snippet": snippet, "status": status}


class YouTube:
    def __init__(self, client_id, client_secret, refresh_token):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.access = None

    def login(self):
        code, _, raw = http("POST", "https://oauth2.googleapis.com/token", data={
            "client_id": self.client_id, "client_secret": self.client_secret,
            "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        j = as_json(raw)
        if code >= 400 or "access_token" not in j:
            msg = j.get("error_description") or j.get("error") or short(j)
            if j.get("error") == "invalid_grant":
                msg = ("YouTube ki ijazat khatam ho gayi (invalid_grant). Agar Google app abhi 'Testing' mein hai to "
                       "use 'In production' karein, phir naya refresh token bana kar YT_REFRESH_TOKEN mein daalein.")
            raise ApiError(f"YouTube login {code}: {msg}")
        self.access = j["access_token"]
        code, _, raw = http("GET", "https://www.googleapis.com/youtube/v3/channels",
                            params={"part": "snippet", "mine": "true"},
                            headers={"Authorization": f"Bearer {self.access}"})
        j = as_json(raw)
        items = j.get("items") or []
        if code == 403:
            # Sirf youtube.upload ki ijazat ho to Google channel ka naam nahi batata. Upload phir bhi chalta hai.
            return "(login theek, sirf upload ki ijazat hai)"
        if code >= 400:
            raise ApiError(f"YouTube channel check {code}: {short(j)}")
        return items[0]["snippet"]["title"] if items else "(channel ka naam nahi mila)"

    def upload(self, path, title, description, privacy, tags=None, publish_at=None):
        meta = youtube_meta(title, description, privacy, tags, publish_at)
        size = os.path.getsize(path)
        code, hdrs, raw = http(
            "POST",
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            headers={"Authorization": f"Bearer {self.access}",
                     "Content-Type": "application/json; charset=UTF-8",
                     "X-Upload-Content-Length": str(size),
                     "X-Upload-Content-Type": "video/mp4"},
            body=json.dumps(meta).encode("utf-8"))
        location = {k.lower(): v for k, v in hdrs.items()}.get("location")
        if code >= 400 or not location:
            raise ApiError(f"YouTube upload start {code}: {short(as_json(raw))}")
        with open(path, "rb") as f:
            data = f.read()
        code, _, raw = http("PUT", location, body=data,
                            headers={"Authorization": f"Bearer {self.access}",
                                     "Content-Type": "video/mp4"}, timeout=900)
        j = as_json(raw)
        if code >= 400 or "id" not in j:
            raise ApiError(f"YouTube upload {code}: {short(j)}")
        return f"https://youtube.com/shorts/{j['id']}"

    def set_thumbnail(self, video_id, path):
        with open(path, "rb") as f:
            data = f.read()
        ctype = "image/png" if path.lower().endswith(".png") else "image/jpeg"
        code, _, raw = http("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set",
                            params={"videoId": video_id}, body=data,
                            headers={"Authorization": f"Bearer {self.access}", "Content-Type": ctype})
        if code >= 400:
            raise ApiError(f"YouTube cover {code}: {short(as_json(raw))}")


# ---------------------------------------------------------------- schedule

def load():
    with open(SCHEDULE, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    for col in ("instagram_status", "youtube_status"):
        if col not in fields:
            fields.append(col)
    for r in rows:
        for k in fields:
            if r.get(k) is None:
                r[k] = ""
    return fields, rows


def save(fields, rows):
    tmp = SCHEDULE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, SCHEDULE)


def video_url(filename):
    base = ENV.get("VIDEO_BASE_URL", "").strip()
    if not base:
        repo = ENV.get("GITHUB_REPOSITORY", "")
        branch = ENV.get("GITHUB_REF_NAME", "main")
        if not repo:
            return None
        sub = os.path.relpath(VIDEO_DIR, ENV.get("GITHUB_WORKSPACE", HERE)).replace(os.sep, "/")
        base = f"https://raw.githubusercontent.com/{repo}/{branch}/{sub}"
    return base.rstrip("/") + "/" + urllib.parse.quote(filename)


def check_public(url):
    """Make sure Instagram will be able to download the video."""
    code, hdrs, raw = http("GET", url, headers={"Range": "bytes=0-1023"}, timeout=60)
    if code not in (200, 206) or not raw:
        raise ApiError(f"video ka public link nahi khula ({code}): {url}. Kya repo Public hai aur video videos/ folder mein hai?")


def first_word(status):
    return status.split("|")[0].strip().lower()


def cover_url(r):
    """Cover ka public link (Instagram cover_url ke liye), agar covers/ mein file ho."""
    f = cover_file(r)
    if not f:
        return None
    base = ENV.get("COVER_BASE_URL", "").strip()
    if not base:
        repo = ENV.get("GITHUB_REPOSITORY", "")
        branch = ENV.get("GITHUB_REF_NAME", "main")
        if not repo:
            return None
        sub = os.path.relpath(COVER_DIR, ENV.get("GITHUB_WORKSPACE", HERE)).replace(os.sep, "/")
        base = f"https://raw.githubusercontent.com/{repo}/{branch}/{sub}"
    return base.rstrip("/") + "/" + urllib.parse.quote(os.path.basename(f))


def save_secret(name, value):
    """GitHub secret ko naye value se badlo (GH_SECRETS_TOKEN chahiye, aur PyNaCl)."""
    gh = ENV.get("GH_SECRETS_TOKEN", "").strip()
    repo = ENV.get("GITHUB_REPOSITORY", "")
    if not gh or not repo:
        raise ApiError("GH_SECRETS_TOKEN secret nahi hai")
    from base64 import b64decode, b64encode
    from nacl import encoding, public  # workflow mein pip install pynacl
    hdr = {"Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json",
           "X-GitHub-Api-Version": "2022-11-28"}
    code, _, raw = http("GET", f"https://api.github.com/repos/{repo}/actions/secrets/public-key", headers=hdr)
    j = as_json(raw)
    if code >= 400:
        raise ApiError(f"GitHub secret key {code}: {short(j)}")
    box = public.SealedBox(public.PublicKey(j["key"].encode(), encoding.Base64Encoder()))
    sealed = b64encode(box.encrypt(value.encode())).decode()
    code, _, raw = http("PUT", f"https://api.github.com/repos/{repo}/actions/secrets/{name}",
                        headers=dict(hdr, **{"Content-Type": "application/json"}),
                        body=json.dumps({"encrypted_value": sealed, "key_id": j["key_id"]}).encode())
    if code >= 300:
        raise ApiError(f"GitHub secret save {code}: {short(as_json(raw))}")


def refresh_token(ig):
    """Token ko naya karo. True = token theek hai (naya ho gaya)."""
    if FB_MODE:
        return True  # Facebook Login ka Page token khatam nahi hota, naya karne ki zaroorat nahi
    try:
        new, days = ig.refresh()
    except ApiError as e:
        # naye token (24 ghante se kam purane) par Instagram refresh nahi karta; yeh masla nahi
        log(f"Instagram token refresh nahi hua: {e}")
        return False
    if new != ig.token:
        try:
            save_secret("IG_ACCESS_TOKEN", new)
            log(f"Instagram token naya hua ({days} din) aur IG_ACCESS_TOKEN secret mein save ho gaya.")
        except Exception as e:
            log(f"Instagram ne naya token diya ({days} din) lekin secret mein save nahi hua: {e}. "
                "Purana token apni muddat tak chalta rahega.")
            return False
        ig.token = new
    else:
        log(f"Instagram token naya ho gaya, ab {days} din chalega.")
    return True


def mark_error(row, col, err):
    prev = first_word(row[col])
    word = "failed" if prev == "retry" else "retry"
    row[col] = f"{word} | {short(err, 300)} | {stamp()}"
    problems.append(f"{row['reel']} {col}: {err}")
    log(f"  !! {col}: {word}: {err}")


# ---------------------------------------------------------------- main

def main():
    fields, rows = load()
    now = now_pkt()
    log(f"Waqt (Pakistan): {now:%d %b %Y %I:%M %p}  | dry run: {DRY_RUN} | post now: {POST_NOW or '-'}")

    def token_reminder():
        tdate = ENV.get("IG_TOKEN_DATE", "").strip()
        if not tdate:
            return
        try:
            age = (now.date() - parse_date(tdate)).days
            log(f"Instagram token {age} din purana hai (60 din tak chalta hai, agar refresh na ho).")
            if age >= 50:
                problems.append(f"Yaad dahani: Instagram token {age} din purana hai aur khud naya nahi ho saka. "
                                f"60 din se pehle naya token IG_ACCESS_TOKEN mein daalein aur IG_TOKEN_DATE badlein.")
        except ValueError as e:
            log(f"IG_TOKEN_DATE: {e}")

    # what is due?
    due = []
    for r in rows:
        name = (r.get("reel") or "").strip()
        if not name:
            continue
        if POST_NOW:
            if name == POST_NOW:
                due.append(r)
            continue
        try:
            d = parse_date(r.get("date", ""))
        except ValueError as e:
            log(f"{name}: {e}")
            problems.append(f"{name}: {e}")
            continue
        if d is None:
            # a test row (no date) that was started with POST_NOW is finished by the hourly runs
            if any(first_word(r.get(c, "")) in ("waiting", "retry") for c in ("instagram_status", "youtube_status")):
                due.append(r)
            continue
        try:
            t = parse_time(r.get("time", ""))
        except ValueError as e:
            log(f"{name}: {e}")
            problems.append(f"{name}: {e}")
            continue
        when = dt.datetime.combine(d, t, tzinfo=PKT)
        r["_when"] = when
        r["_when_ig"] = when
        if (r.get("instagram_time") or "").strip():
            try:
                r["_when_ig"] = dt.datetime.combine(d, parse_time(r["instagram_time"]), tzinfo=PKT)
            except ValueError as e:
                log(f"{name} instagram_time: {e}")
                problems.append(f"{name} instagram_time: {e}")
                r["_when_ig"] = None
        if when <= now or (r["_when_ig"] and r["_when_ig"] <= now):
            due.append(r)
        elif youtube_ahead(r, now):
            r["_ahead"] = True
            due.append(r)

    if POST_NOW and not due:
        problems.append(f"POST_NOW: '{POST_NOW}' naam ki row sheet mein nahi mili")

    ig_token = ENV.get("IG_ACCESS_TOKEN", "").strip()
    yt_keys = [ENV.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")]
    ig = Instagram(ig_token) if ig_token else None
    yt = YouTube(*yt_keys) if all(yt_keys) else None
    if not ig:
        log("Instagram keys nahi hain: Instagram chhor diya (status nahi badla).")
    if not yt:
        log("YouTube keys nahi hain: YouTube chhor diya (status nahi badla).")

    if DRY_RUN:
        return dry_run(rows, ig, yt)

    ig_ready = False
    if ig and any(first_word(r["instagram_status"]) not in ("done", "failed", "late", "skip", "scheduled")
                  or POST_NOW for r in due):
        try:
            log(f"Instagram account: @{ig.login()}")
            ig_ready = True
            if not refresh_token(ig):
                token_reminder()
        except ApiError as e:
            problems.append(str(e))
            log(f"Instagram: {e}")
    elif ig:
        token_reminder()

    yt_ready = False
    posted = 0
    changed = False
    for r in due:
        name = r["reel"].strip()
        jobs = []
        for col, client in (("instagram_status", ig), ("youtube_status", yt)):
            word = first_word(r[col])
            if word in ("done", "failed", "late", "scheduled"):
                continue
            if r.get("_ahead") and col != "youtube_status":
                continue  # only YouTube is uploaded early; Instagram waits for its time
            if word == "skip" and not POST_NOW:
                continue
            if client is None:
                continue
            when = r.get("_when_ig") if col == "instagram_status" else r.get("_when")
            if not POST_NOW and not r.get("_ahead") and (when is None or when > now) and word not in ("waiting", "retry"):
                continue  # is platform ka waqt abhi nahi aaya
            if word == "" and when and not POST_NOW and now - when > dt.timedelta(hours=MAX_LATE_HOURS):
                hours = int((now - when).total_seconds() // 3600)
                r[col] = f"late | {hours} ghante der ho gayi, post nahi kiya. Post karna ho to yeh khana khali kar dein."
                changed = True
                log(f"{name} {col}: late ({hours}h)")
                continue
            jobs.append((col, word))
        if not jobs:
            continue
        if posted >= MAX_POSTS_PER_RUN:
            log(f"{name}: is run ki had ({MAX_POSTS_PER_RUN}) poori, agle ghante.")
            break
        posted += 1
        log(f"\n== {name} ({r.get('video_file')}) ==")
        path = os.path.join(VIDEO_DIR, (r.get("video_file") or "").strip())
        for col, word in jobs:
            changed = True
            try:
                if not os.path.isfile(path):
                    raise ApiError(f"video file nahi mili: videos/{r.get('video_file')}")
                if col == "instagram_status":
                    if not ig_ready:
                        log(f"  Instagram account: @{ig.login()}")
                        ig_ready = True
                    post_instagram(ig, r, word)
                else:
                    if not yt_ready:
                        log(f"  YouTube channel: {yt.login()}")
                        yt_ready = True
                    post_youtube(yt, r, path, r.get("_when") if r.get("_ahead") else None)
            except ApiError as e:
                mark_error(r, col, str(e))
            except Exception as e:  # network trouble etc.
                mark_error(r, col, f"{type(e).__name__}: {e}")
            save(fields, rows)  # save after every step, so nothing is posted twice

    if yt:
        late_covers(yt, rows, now, yt_ready)

    if changed:
        save(fields, rows)
    if not due:
        log("Abhi koi reel due nahi.")
    if problems:
        log("\nMASLE:")
        for p in problems:
            log(" - " + p)
        return 1
    return 0


def post_instagram(ig, r, word):
    col = "instagram_status"
    if word == "waiting":
        container = r[col].split("|")[1].strip()
        log(f"  Instagram: pehle wali video ka intezar ({container})")
    else:
        url = video_url(r["video_file"].strip())
        if not url:
            raise ApiError("video ka link nahi ban saka (VIDEO_BASE_URL set karein)")
        check_public(url)
        caption = r.get("instagram_caption", "")
        if len(caption) > 2200:
            raise ApiError(f"caption {len(caption)} harf ka hai, Instagram 2200 tak leta hai")
        if caption.count("#") > 30:
            raise ApiError("caption mein 30 se zyada hashtags hain")
        cover = cover_url(r)
        if cover:
            try:
                check_public(cover)
            except ApiError as e:
                problems.append(f"{r['reel']}: cover ka link nahi khula, reel video ke frame wale cover se gayi: {e}")
                cover = None
        else:
            log("  Instagram cover: covers/ mein is reel ka cover nahi, Instagram video ka frame lagayega")
        try:
            container = ig.create(url, caption, cover, IG_AI_LABEL)
        except ApiError as e:
            text = str(e).lower()
            if "cover" in text and cover:
                problems.append(f"{r['reel']}: Instagram ne cover qubool nahi kiya ({e}), bina cover ke bheja")
                container = ig.create(url, caption, None, IG_AI_LABEL)
            elif "is_ai_generated" in text and IG_AI_LABEL:
                problems.append(f"{r['reel']}: Instagram ne AI label qubool nahi kiya ({e}), bina label ke bheja")
                container = ig.create(url, caption, cover, False)
            else:
                raise
        log(f"  Instagram container: {container} | cover: {'haan' if cover else 'nahi'} | AI label: {'haan' if IG_AI_LABEL else 'nahi'}")
    state = ig.wait(container)
    if state == "IN_PROGRESS":
        r[col] = f"waiting | {container} | {stamp()}"
        log("  Instagram abhi process kar raha hai, agla run publish karega.")
        return
    link = ig.publish(container)
    r[col] = f"done | {link} | {stamp()}"
    log(f"  Instagram: done {link}")


def youtube_ahead(r, now):
    """Upload this reel to YouTube now, scheduled for its own time?"""
    when = r.get("_when")
    if POST_NOW or YT_AHEAD_HOURS <= 0 or not when or when <= now:
        return False
    if (r.get("youtube_privacy") or "public").strip().lower() != "public":
        return False
    if first_word(r.get("youtube_status", "")) not in ("", "retry"):
        return False
    # leave a few minutes so YouTube has time to process before the publish time
    return dt.timedelta(minutes=10) <= when - now <= dt.timedelta(hours=YT_AHEAD_HOURS)


def cover_file(r):
    """covers/<reel>_cover.jpg (ya .png), agar mojood ho."""
    name = (r.get("reel") or "").strip()
    for ext in (".jpg", ".jpeg", ".png"):
        f = os.path.join(COVER_DIR, f"{name}_cover{ext}")
        if name and os.path.isfile(f):
            return f
    return None


def add_cover(yt, r, link):
    """Upload ke baad cover lagao. Na lage to sirf log; upload ka status wohi rehta hai."""
    f = cover_file(r)
    if not f:
        log("  YouTube cover: is reel ki cover file nahi (covers/ mein), chhor diya")
        return
    video_id = link.rstrip("/").split("/")[-1]
    try:
        yt.set_thumbnail(video_id, f)
        log(f"  YouTube cover: laga diya ({os.path.basename(f)})")
    except Exception as e:  # cover ki wajah se post fail nahi honi chahiye
        log(f"  YouTube cover nahi laga: {e}")


COVER_AGAIN_MIN = (40, 30 * 60)  # upload ke 40 minute se 30 ghante tak har run mein cover dobara lagao
# (GitHub ka schedule aksar 4-6 ghante baad chalta hai, is liye chhoti khirki kaam nahi karti)


def late_covers(yt, rows, now, logged_in):
    """Upload ke foran baad laga cover YouTube processing ke baad hata deta hai, is liye
    upload ke 40 minute se 30 ghante tak har run mein wohi cover dobara lagao. Sheet nahi badalti."""
    lo, hi = (dt.timedelta(minutes=m) for m in COVER_AGAIN_MIN)
    for r in rows:
        status = r.get("youtube_status") or ""
        if first_word(status) not in ("done", "scheduled"):
            continue
        parts = [p.strip() for p in status.split("|")]
        link = next((p for p in parts if "youtube.com/" in p), "")
        try:
            uploaded = dt.datetime.strptime(parts[-1], "%d %b %Y %I:%M %p").replace(tzinfo=PKT)
        except ValueError:
            continue
        if not link or not (lo <= now - uploaded <= hi) or not cover_file(r):
            continue
        try:
            if not logged_in:
                log(f"YouTube channel: {yt.login()}")
                logged_in = True
        except Exception as e:
            log(f"YouTube cover dobara: login nahi hua: {e}")
            return
        log(f"{r['reel'].strip()}: cover dobara (upload ko {int((now - uploaded).total_seconds() // 60)} minute hue)")
        add_cover(yt, r, link)


def post_youtube(yt, r, path, publish_at=None):
    title = (r.get("youtube_title") or "").strip() or r["reel"]
    if len(title) > 100:
        raise ApiError(f"YouTube title {len(title)} harf ka hai, 100 tak chalta hai")
    if "<" in title or ">" in title:
        raise ApiError("YouTube title mein < ya > nahi chalta")
    desc = (r.get("youtube_description") or "").replace("<", "‹").replace(">", "›")
    privacy = (r.get("youtube_privacy") or "public").strip().lower()
    if privacy not in ("public", "unlisted", "private"):
        raise ApiError(f"youtube_privacy '{privacy}' ghalat hai (public, unlisted ya private)")
    if publish_at:
        link = yt.upload(path, title, desc, privacy, youtube_tags(r), publish_at)
        r["youtube_status"] = f"scheduled | {link} | {publish_at:%d %b %Y %I:%M %p} | {stamp()}"
        log(f"  YouTube: scheduled {link} (private ab, public {publish_at:%d %b %Y %I:%M %p} par)")
        add_cover(yt, r, link)
        return
    link = yt.upload(path, title, desc, privacy, youtube_tags(r))
    r["youtube_status"] = f"done | {link} | {stamp()}"
    add_cover(yt, r, link)
    log(f"  YouTube: done {link} ({privacy})")


def dry_run(rows, ig, yt):
    log("\n--- DRY RUN: kuch post nahi hoga, sheet nahi badlegi ---")
    if ig:
        try:
            log(f"Instagram OK: @{ig.login()} (id {ig.user_id})")
            if ig.username and ig.username.lower() != "ourdeen_journey":
                problems.append(f"Instagram token @{ig.username} ka hai, ourdeen_journey ka nahi")
            log(f"Instagram post limit: {ig.quota()}")
        except ApiError as e:
            problems.append(str(e))
            log(f"Instagram: {e}")
    if yt:
        try:
            log(f"YouTube OK: channel '{yt.login()}'")
        except ApiError as e:
            problems.append(str(e))
            log(f"YouTube: {e}")
    upcoming = []
    for r in rows:
        name = (r.get("reel") or "").strip()
        if not name:
            continue
        pending = [c for c in ("instagram_status", "youtube_status") if first_word(r.get(c, "")) not in ("done", "skip", "failed", "late", "scheduled")]
        if POST_NOW and name != POST_NOW:
            continue
        if not pending and not POST_NOW:
            continue
        f = os.path.join(VIDEO_DIR, (r.get("video_file") or "").strip())
        ok_file = os.path.isfile(f)
        log(f"\n{name}: {r.get('date')} {r.get('time')} | file: {'mil gayi' if ok_file else 'NAHI MILI'} | baqi: {', '.join(pending) or '-'}")
        if not ok_file:
            problems.append(f"{name}: videos/{r.get('video_file')} nahi mili")
            continue
        url = video_url(r["video_file"].strip())
        if url:
            try:
                check_public(url)
                log(f"  public link OK: {url}")
            except ApiError as e:
                problems.append(str(e))
                log(f"  {e}")
        if "instagram_status" in pending:
            ig_time = (r.get("instagram_time") or "").strip() or r.get("time")
            cu = cover_url(r)
            log(f"  Instagram: {r.get('date')} {ig_time} | AI label: {'haan' if IG_AI_LABEL else 'nahi'}"
                f" | caption {len(r.get('instagram_caption') or '')} harf")
            if cu:
                try:
                    check_public(cu)
                    log(f"  Instagram cover link OK: {cu}")
                except ApiError as e:
                    problems.append(f"{name}: cover link: {e}")
                    log(f"  Instagram cover: {e}")
            else:
                log("  Instagram cover: nahi mili (video ka frame lagega)")
        if "youtube_status" in pending:
            m = youtube_meta((r.get("youtube_title") or "").strip() or name, "", (r.get("youtube_privacy") or "public").strip().lower(), youtube_tags(r))
            sn, st = m["snippet"], m["status"]
            log(f"  YouTube: '{sn['title']}' ({len(sn['title'])} harf) | {st['privacyStatus']} | category {sn['categoryId']} | zabaan {sn['defaultLanguage']}"
                f" | bachon ke liye: nahi | AI label: haan | tags: {', '.join(sn.get('tags', [])) or '-'}")
            if youtube_ahead(r, now_pkt()):
                log("  YouTube: abhi private upload hogi, YouTube khud waqt par public karega")
            elif r.get("_when") and (r.get("youtube_privacy") or "public").strip().lower() == "public" and YT_AHEAD_HOURS > 0:
                log(f"  YouTube: apne waqt se {YT_AHEAD_HOURS} ghante pehle private upload hogi, phir YouTube khud public karega")
            cf = cover_file(r)
            log(f"  YouTube cover: {os.path.basename(cf) if cf else 'nahi mili (bina cover ke jayegi)'}")
            if not (r.get("youtube_description") or "").strip():
                problems.append(f"{name}: youtube_description khali hai")
            if len(sn["title"]) > 100:
                problems.append(f"{name}: YouTube title 100 harf se lamba hai")
        upcoming.append(name)
        if len(upcoming) >= 5 and not POST_NOW:
            log("\n(sirf agli 5 dikhayi hain)")
            break
    if problems:
        log("\nMASLE:")
        for p in problems:
            log(" - " + p)
        return 1
    log("\nSab theek hai.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
