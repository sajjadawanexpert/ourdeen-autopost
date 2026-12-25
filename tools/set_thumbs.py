"""YouTube par pehle se upload shuda videos ka thumbnail (cover) lagata hai. Sirf thumbnail, aur kuch nahi badalta.
covers/youtube_thumbs.csv: video_id,file"""
import csv, json, os, urllib.parse, urllib.request, urllib.error

def token():
    data = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                   "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=data)) as r:
        return json.load(r)["access_token"]

tok = token()
ok = bad = 0
for row in csv.DictReader(open("covers/youtube_thumbs.csv")):
    body = open(os.path.join("covers", row["file"]), "rb").read()
    req = urllib.request.Request(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={row['video_id']}",
                                 data=body, method="POST", headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/jpeg"})
    try:
        with urllib.request.urlopen(req) as r:
            print("OK", row["video_id"], row["file"], r.status); ok += 1
    except urllib.error.HTTPError as e:
        msg = e.read().decode()[:400].replace("\n", " ")
        print("FAIL", row["video_id"], row["file"], e.code, msg); bad += 1
print(f"done ok={ok} fail={bad}")
