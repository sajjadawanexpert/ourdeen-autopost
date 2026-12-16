# Apna auto-posting system: setup guide

Yeh system aap ki sheet (`schedule.csv`) dekhta hai aur har reel apne waqt par Instagram (ourdeen_journey) aur YouTube par khud post kar deta hai. GitHub har ghante ise free mein chalata hai, aap ka computer on hona zaroori nahi.

Ek dafa ki setup mein taqreeban 1 se 2 ghante lagenge. Computer par karein, phone par mushkil hoga.

**Zaroori baat:** sheet ki 30 reels mein status "skip" likha hai, kyunke yeh series Metricool aur YouTube Studio se ja rahi hai. System in mein se kuch post nahi karega. Nayi series mein status khali chhorein.

---

## Kya kya chahiye

- **Instagram:** ourdeen_journey Professional account (Business ya Creator). Metricool jura hai, is liye shayad pehle se hai.
- **Facebook account:** Meta developer banne ke liye ek aam Facebook account (personal) chahiye. **Facebook Page zaroori nahi.** Is tareeqe (Instagram Login) mein Page ki zaroorat nahi, Page sirf purane Facebook Login wale tareeqe mein chahiye.
- **Google account:** woh Google account jis par YouTube channel hai.
- **GitHub account:** free.

Sab free hai. Kahin card nahi lagta.

---

## Hissa 1: GitHub (videos aur script ka ghar)

1. github.com par free account banayein aur email confirm karein.
2. Upar **+** > **New repository**.
   - Naam: `ourdeen-autopost`
   - **Public** chunein. Instagram ko video ka public link chahiye, private repo ka link Instagram nahi khol sakta. Is ka matlab hai ke koi bhi aap ki aane wali videos aur captions dekh sakta hai. Keys (tokens) phir bhi chhupi rehti hain.
   - **Create repository**.
3. Files daalein. Repo mein **Add file** > **Upload files**, aur yeh files khench kar daalein:
   - `autopost.py`
   - `schedule.csv`
   - `GUIDE.md` (yeh guide, chahein to)
   
   Neeche **Commit changes**.
4. Timer wali file: **Add file** > **Create new file**. Naam ke dabbe mein bilkul yeh likhein: `.github/workflows/autopost.yml` (slash likhte hi folder ban jayega). Neeche `autopost.yml` ka poora text copy kar ke paste karein. **Commit changes**.
5. Videos: **Add file** > **Create new file**, naam `videos/README.md`, andar kuch bhi likh dein, commit. Ab `videos` folder khol kar **Add file** > **Upload files** se mp4 files daalein. Naam wahi hon jo sheet ke `video_file` column mein hain (jaise `reel01.mp4`). Ek file 25 MB tak web se upload hoti hai, hamari reels 11 se 18 MB hain.

---

## Hissa 2: Instagram token (Meta)

1. **Professional account check:** Instagram app > Settings > "Account type and tools". Agar "Switch to professional account" likha ho to Creator ya Business chun lein. Account **Public** hona chahiye.
2. **Meta developer banna:** developers.facebook.com par apne Facebook account se login karein, **Get Started** / **Register**. Phone aur email par code aayega, daal dein.
3. **App banana:** **Create App**.
   - Business portfolio poochhe to abhi skip kar dein.
   - Use case: **Other** > Next.
   - App type: **Business** > Next.
   - Naam: `ourdeen autopost`, apna email > **Create app**.
4. **Instagram jorna:** app ke dashboard mein **Instagram** dhoondein > **Set up**. Phir baen menu mein **API setup with Instagram login**.
5. **Permissions:** wahan "Add all required permissions" dabayein. Phir "Permissions and features" mein dekhein ke yeh do on hain:
   - `instagram_business_basic`
   - `instagram_business_content_publish` (yahi post karne ki ijazat hai, zaroor on karein)
6. **Account jorna:** "Generate access tokens" hisse mein **Add account** > Continue > ourdeen_journey se login > Save.
   - Agar Meta kahe ke account ko "Instagram Tester" invite qubool karna hai: Instagram app > Settings > "Website permissions" > "Apps and websites" > "Tester invites" > Accept. Phir dashboard par wapas aa kar dobara try karein.
7. **Token:** ourdeen_journey ke saamne **Generate token** > Instagram login > ijazat dein. Lamba sa token aayega. **Copy** kar ke Notepad mein rakh lein. Yeh 60 din chalta hai.

App ko "Live" ya "Publish" karna zaroori nahi. Apne hi account ke liye development mode kaafi hai, Meta ka review bhi nahi chahiye.

**Token kisi ko na dikhayein**, yeh password jaisa hai.

---

## Hissa 3: YouTube keys (Google)

**A. Project aur API**
1. console.cloud.google.com par usi Google account se login karein jis par YouTube channel hai. Terms maange to padh kar qubool karein.
2. Upar project list > **New project** > naam `ourdeen-autopost` > Create. Upar check karein ke yahi project chuna hua hai.
3. Upar search mein "YouTube Data API v3" > khol kar **Enable**.

**B. Ijazat wali screen (OAuth)**
1. Search mein "Google Auth Platform" (ya "OAuth consent screen") kholein > **Get started**.
   - App name: `ourdeen autopost`, support email: apna email.
   - Audience: **External**.
   - Contact email: apna email > agree > **Create**.
2. **Audience** wale page par **Publish app** dabayein, taake status **In production** ho jaye.
   - **Yeh step bohot zaroori hai.** "Testing" mein rahe to YouTube ki ijazat har 7 din baad khatam ho jati hai aur posting ruk jati hai. Publish karna free hai.
   - Google kahe ke verification nahi hui, koi baat nahi. Sirf aap khud is app ko istemal karenge, is liye verification ki zaroorat nahi.

**C. Client ID aur Secret**
1. **Clients** > **Create client**.
   - Application type: **Web application**.
   - Naam: `autopost`.
   - "Authorized redirect URIs" mein **Add URI** > bilkul yeh likhein: `https://developers.google.com/oauthplayground`
   - **Create**.
2. **Client ID** aur **Client secret** dono copy kar ke Notepad mein rakh lein.

**D. Refresh token (ek dafa ijazat)**
1. developers.google.com/oauthplayground kholein.
2. Daen upar **gear (settings)** > **Use your own OAuth credentials** par tick > Client ID aur Client secret paste karein > Close.
3. Baen "Step 1" mein neeche wale dabbe mein yeh likhein: `https://www.googleapis.com/auth/youtube.upload` > **Authorize APIs**.
4. Channel wala Google account chunein. Agar channel "Brand account" hai to channel ka naam chunein.
5. "Google hasn't verified this app" aaye to: **Advanced** > **Go to ourdeen autopost (unsafe)** > **Continue / Allow**. Yeh aap ki apni app hai, is liye theek hai.
6. Wapas Playground mein **Step 2** > **Exchange authorization code for tokens**.
7. **Refresh token** copy kar ke Notepad mein rakh lein. (Access token ki zaroorat nahi.)

---

## Hissa 4: Keys GitHub mein daalna

Repo > **Settings** > **Secrets and variables** > **Actions**.

**Secrets** tab > **New repository secret**, char dafa. Naam bilkul yahi likhein:

| Naam | Value |
|---|---|
| `IG_ACCESS_TOKEN` | Instagram token |
| `YT_CLIENT_ID` | Google Client ID |
| `YT_CLIENT_SECRET` | Google Client secret |
| `YT_REFRESH_TOKEN` | Playground wala Refresh token |

**Variables** tab > **New repository variable**:

| Naam | Value |
|---|---|
| `IG_TOKEN_DATE` | jis din Instagram token banaya, jaise `20 Dec 2026` |

Is tareekh se system 50 din baad roz subah ek dafa GitHub se aap ko email bhijwayega ke token naya karein.

Ab Notepad wali keys mita dein.

---

## Hissa 5: Check karna (kuch post nahi hoga)

1. Repo mein **Actions** tab. Agar poochhe to "I understand my workflows, enable them" dabayein.
2. Baen **autopost** > daen **Run workflow**.
   - `dry_run`: `true` hi rehne dein.
   - `post_now`: khali.
   - **Run workflow**.
3. Ek minute baad run khol kar "Post due reels" padhein:
   - `Instagram OK: @ourdeen_journey` aur `YouTube OK: channel '...'` likha ho to keys theek hain.
   - Laal (fail) ho to neeche "MASLE" mein wajah likhi hogi. Wahi mujhe bhej dein.

---

## Hissa 6: Pehli test post (yeh aap ka faisla hai)

Sheet ke aakhir mein `test` naam ki row pehle se hai. Is ki koi tareekh nahi, is liye yeh khud kabhi post nahi hogi, sirf jab aap kahein.

- **YouTube:** test video **private** jayegi, sirf aap dekh sakenge.
- **Instagram:** API se private post ka option nahi hai, **test reel aap ke account par sab ko nazar aayegi.** Baad mein aap use delete ya archive kar sakte hain. Sirf YouTube test karna ho to sheet mein test row ka `instagram_status` "skip" kar dein.

Kaise:
1. Koi bhi chhoti reel `test.mp4` naam se `videos` folder mein upload karein.
2. Test row ka caption chahein to sheet mein badal lein (Hissa 7 dekhein).
3. **Actions** > **autopost** > **Run workflow** > `dry_run`: `false` > `post_now`: `test` > **Run workflow**.
4. 2 se 5 minute baad `schedule.csv` kholein. Test row mein `done | link` likha hoga. Link khol kar dekh lein.

Instagram kabhi video ko process karne mein der lagata hai. Status `waiting` ho to agla ghanta khud publish kar dega.

Agar Instagram kahe "Media download has failed", to Hissa 9 ka "GitHub Pages" wala hal karein.

---

## Hissa 7: Roz ka istemal aur nayi series

**Sheet kaise badlein:**
1. GitHub par `schedule.csv` kholein > **Download raw file** (taake bot ki likhi status bhi saath aaye).
2. Google Sheets > File > Import > Upload > yeh file > "Replace spreadsheet".
3. Badlein, phir File > Download > **Comma-separated values (.csv)**.
4. Naam `schedule.csv` hi rakhein aur GitHub par **Add file** > **Upload files** se daal dein (purani badal jayegi).

Excel se save karein to "CSV UTF-8" chunein, warna emoji aur ﷺ kharab ho jayenge.

Bot jab post karta hai to sheet khud badalta hai, is liye hamesha GitHub se taza file utaar kar badlein.

**Columns:**

| Column | Kya likhein |
|---|---|
| `reel` | koi chhota naam, jaise `reel31` |
| `video_file` | `videos` folder mein file ka naam, jaise `reel31.mp4` |
| `date` | Pakistan ki tareekh, is tarah: `17 Jan 2027` |
| `time` | Pakistan ka waqt, jaise `10:00 AM` ya `9:00 PM` |
| `instagram_caption` | poora caption hashtags ke saath (2200 harf aur 30 hashtags tak) |
| `youtube_title` | 100 harf tak, aakhir mein `#Shorts` |
| `youtube_description` | YouTube description |
| `youtube_privacy` | `public`, `unlisted` ya `private` |
| `instagram_status`, `youtube_status` | nayi reel ke liye **khali** chhorein |

**Status ka matlab:**

| Status | Matlab |
|---|---|
| khali | apne waqt ka intezar |
| `skip` | is platform par post nahi karni |
| `waiting` | Instagram video process kar raha hai, agla ghanta publish karega |
| `retry` | ek dafa fail, agla ghanta dobara koshish |
| `failed` | do dafa fail. Masla theek kar ke khana khali kar dein |
| `late` | waqt 12 ghante se zyada guzar gaya, post nahi ki. Post karni ho to khana khali kar dein |
| `done` | post ho gayi, link saath likha hai |

**Waqt:** GitHub har ghante ke 7 minute par chalta hai aur kabhi kabhi kuch der se. Is liye 10:00 wali reel taqreeban 10:07 se 10:30 ke beech jayegi.

**Ek run mein 3 reels tak** jati hain, taake ek saath dher na lag jaye.

---

## Hissa 8: Har 60 din (sirf yahi haath ka kaam)

Instagram token 60 din baad khatam hota hai. 50 din par GitHub email bhejega.

1. developers.facebook.com > apni app > Instagram > **API setup with Instagram login** > ourdeen_journey ke saamne **Generate token** > copy.
2. GitHub repo > Settings > Secrets and variables > Actions > `IG_ACCESS_TOKEN` > **Update** > naya token paste.
3. Variables mein `IG_TOKEN_DATE` aaj ki tareekh kar dein.

YouTube ki ijazat khud chalti rehti hai, bas Google app "In production" mein ho. Phir bhi agar kabhi `invalid_grant` likha aaye, to Hissa 3 ka D dobara kar ke naya `YT_REFRESH_TOKEN` daal dein.

---

## Hissa 9: Masle aur hal

- **GitHub email "autopost failed":** Actions mein us run ko khol kar "MASLE" padhein, ya mujhe bhej dein.
- **"Media download has failed" (Instagram):** Instagram ne GitHub ka link nahi khola. Hal, GitHub Pages:
  1. Repo > Settings > **Pages** > Source: "Deploy from a branch" > Branch: `main`, folder `/ (root)` > Save.
  2. 2 minute baad wahan link aayega, jaise `https://AAPKA-NAAM.github.io/ourdeen-autopost/`.
  3. Settings > Secrets and variables > Actions > **Variables** > `VIDEO_BASE_URL` = `https://AAPKA-NAAM.github.io/ourdeen-autopost/videos`
  4. Fail wali row ka khana khali kar ke dobara chalayein.
- **"video file nahi mili":** `videos` folder mein file ka naam sheet se bilkul milta ho, chhote bade harf samet.
- **"token khatam":** Hissa 8.
- **Status save nahi hua:** Settings > Actions > General > "Workflow permissions" > **Read and write permissions** > Save.
- **60 din tak repo mein koi kaam na ho** (series ke beech lamba waqfa) to GitHub timer band kar deta hai aur email karta hai. Actions mein ja kar "Enable workflow" dabayein.
- **Meta ke qaide badlein:** kabhi kabhi Meta apna tareeqa badalta hai. Error aaye to mujhe bhej dein, script mein chhoti si tabdeeli ho jayegi.

---

### Kis cheez ki kya zimmedari

- **autopost.py:** sheet padh kar post karta hai aur status likhta hai.
- **schedule.csv:** aap ki sheet.
- **.github/workflows/autopost.yml:** GitHub ko batata hai ke har ghante chalao.
- **videos/:** mp4 files.
