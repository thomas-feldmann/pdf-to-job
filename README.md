# PDF-to-Job

PDF-to-Job collects job ads from job sites and company job boards worldwide, rates them from 0 to 5 stars by your own rules, and keeps track of your applications. It runs on your own computer or home server.

**Upload your CV as a PDF, choose your country, and PDF-to-Job finds the jobs that fit.**

### [Try it online with your own CV](https://feldmannthomas.de/pdf-to-job/?ref=github)

Nothing to install, no account. Your CV is not stored: it stays in your browser tab and is deleted as soon as you close the page. The test page finds jobs for your title and shows your CV in eight designs.

[Run it yourself](#run-it-yourself-with-your-cv) · [Download the Android app](#android-app) · [iPhone app](#iphone-app) · Formerly called Job Scout

![Upload of a CV: job titles and skills that were found, ready to check](docs/upload.png)

*All people, companies and ads in the screenshots are invented.*

## Run it yourself with your CV

You need Python 3.11 or newer and `pdftotext` (package `poppler-utils`). Then run:

```sh
git clone https://github.com/thomas-feldmann/pdf-to-job
cd pdf-to-job
python3 -m pdftojob serve
```

1. Open http://127.0.0.1:8080/cv and choose your CV as a PDF, or paste its text.
2. Check what was found: current and earlier job titles, skills and places you can reach. Correct what is wrong.
3. Choose the country you want to work from and press **Use this CV and find jobs**. PDF-to-Job searches the [job sites](#job-sites) that have jobs for this country, and the job boards you added.
4. Under **Settings**, you can add companies by the address of their careers page, or copy some from the [list below](#ideas-for-more-sources).

![List of rated ads next to the opened ad](docs/desktop.png)

**Rating:** Ads with exactly your current title get the most points, similar and earlier titles fewer, and every skill named in the ad adds a little. Your exclusions and minimum salary stay as they are. The previous settings are kept in `config.toml.before-cv`.

**Privacy:** The CV is read with plain rules, without AI, and stays on your computer. Only the job title and the country are sent, to the [job sites](#job-sites) that search for a title. Columns and unusual layouts can be misread, and a scanned CV contains no text.

### Choose a design

PDF-to-Job shows your CV in eight designs right after the upload. Click one to use it, then change colour, font, size and margins as you like.

![The same CV in eight designs](docs/designs.png)

### Adapt your CV to a job

![CV editor with a preview of the page](docs/cv.png)

"Adapt your CV to this job" makes a copy for this ad. It marks the skills that the ad mentions, moves them to the top if you like, and names words from your rules that are missing. Hide what does not matter, then press **Save as PDF** and choose "Save as PDF" in the print window, without margins or headers.

### Fill in application forms

The CV page has a button **Fill in with PDF-to-Job**. Drag it to the bookmarks bar of your browser. On the application page of a company, click the bookmark: it fills in the empty fields it recognises with name, e-mail, phone, address, LinkedIn, GitHub, XING, website and your current job and employer, and marks them in green. It reads labels in English, German, French, Spanish and Dutch.

You check the fields, attach your CV and send the form yourself. The bookmark never sends anything, and it sends your details nowhere: they are part of the bookmark itself, so drag the button again after you change them. It leaves alone fields that already have a value, lists that suggest while you type, file uploads, check boxes and questions it does not know. A form that a page loads from another site in a frame cannot be reached by a bookmark.

## Android app

<p>
<img src="docs/android-list.png" width="30%" alt="Android app: list of rated ads">
<img src="docs/android-detail.png" width="30%" alt="Android app: an opened ad with the Apply button">
<img src="docs/android-notification.png" width="30%" alt="Android app: notification about a new ad with four stars">
</p>

[![Video: the Android app explained in two minutes, with sound](docs/android-video.png)](https://thomas-feldmann.github.io/pdf-to-job/android-app.mp4)

**[Watch the video](https://thomas-feldmann.github.io/pdf-to-job/android-app.mp4)** (2 minutes, spoken in English, with the text on the screen). It shows every step in version 1.4, with invented demo data.

**[Download PDF-to-Job.apk](https://github.com/thomas-feldmann/pdf-to-job/releases/latest/download/PDF-to-Job.apk)** (Android 8 or newer, about 3.6 MB)

Open the APK on your phone and allow the installation from your browser. The app is not in the Play Store. Then choose one of two ways:

**Without a server:** Tap **Use your CV** and choose your PDF. The app reads it on the phone and shows what it found: job title, earlier titles and skills. Correct it if needed, choose the country you want to work from, and tap **Find jobs**. The app asks the [job sites](#job-sites) directly and rates the ads with the same rules as the server. One search loads up to about 5 MB for Germany and more for Spain or all countries, so use WiFi if your data plan is small. Your CV does not leave the phone and the PDF is not stored. Only the job title and the country are sent: to the job sites and, for the broad search on Adzuna, to the public PDF-to-Job server at feldmann-thomas.de. It holds the Adzuna key, passes both on to Adzuna and stores neither.

Under **Settings → Choose companies**, you can also add up to 50 companies by the address of their careers page. The phone then reads their job boards directly, with the same [eleven providers](#how-the-crawler-works) as the server. Only Workday gets your job title, to search for it.

**With your own server:** You also get your own word rules and the CV editor on the web page.

1. Start the server so that your home network can reach it: `python3 -m pdftojob serve --host 0.0.0.0`. There is no login, so do this only in a network you trust.
2. Tap **Connect to your own server** and enter its address, for example `192.168.1.5:8080`.

Both ways have search, filters, status, rating, note, notifications about new ads, and "Apply" with one click. For notifications, tap **Settings** and choose from how many stars on you want to hear about a new ad.

**Notifications:** Without a server, the app looks for new ads about twice a day. With a server, the app asks your server every three hours, as long as it can reach it. No push service and no other company is involved. Android decides the exact moment and may wait longer to save battery. The server must read the job boards itself, for example with a daily `python3 -m pdftojob fetch`.

The app has no ads and no tracking. Without a server, it stores the job title, skills, places, ads and notes on the phone, and **Delete everything** in the settings removes them. With a server, it stores only its address and your choice for notifications. Reading PDF files uses [PdfBox-Android](https://github.com/TomRoush/PdfBox-Android) (Apache 2.0), and the typeface is [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk) (SIL Open Font License). The source code of the app is in [`android`](android). Every release is signed with the same key, SHA-256 `cd4c6281 27162c58 081abd91 8c90070d e659cf6c ef7e37a1 cafe849f 01ae2a9f`.

## iPhone app

<p>
<img src="docs/iphone-list.png" width="30%" alt="iPhone app: list of rated ads">
<img src="docs/iphone-ad.png" width="30%" alt="iPhone app: an opened ad with the Apply button">
</p>

The iPhone app can do the same as the Android app, with or without a server. It is not in the App Store. There are three ways:

**Install it with TestFlight:** Install Apple's free [TestFlight](https://apps.apple.com/app/testflight/id899247664) app, then open **[testflight.apple.com/join/9763a12a](https://testflight.apple.com/join/9763a12a)** on your iPhone and tap **Accept** and **Install**. No computer and no own Apple developer account are needed. Apple checks every new beta first; until version 1.5 is approved, the link may say that the beta is not open yet. TestFlight builds run for 90 days and are then replaced by the next version.

**Install the finished file:** iPhones only start apps that are signed with an Apple account. A free account is enough.

**[Download PDF-to-Job.ipa](https://github.com/thomas-feldmann/pdf-to-job/releases/latest/download/PDF-to-Job.ipa)** (iOS 17 or newer, about 0.8 MB)

The file has no signature yet. A program on your computer, for example [Sideloadly](https://sideloadly.io/) or [AltStore Classic](https://faq.altstore.io/), signs it with your own Apple account and installs it. These programs are made by others and ask for your Apple account.

**Build it yourself** with a Mac and Xcode 16 or newer:

1. Open [`ios/PDFtoJob.xcodeproj`](ios) in Xcode.
2. Under **Signing & Capabilities**, choose your own team.
3. Connect your iPhone and press **Run**.

With a free account, Apple lets the app run for seven days. After that, install it again. [`ios/build-ipa.sh`](ios/build-ipa.sh) builds the IPA file.

The app was tested in the iPhone simulator, not yet on a real iPhone, and the IPA file was not yet installed with these programs. iOS decides when the app may look for new ads in the background, which can take much longer than on Android.

## What it does

- **Starts with your CV:** looks for jobs with your current job title and rates every ad by your skills.
- **Searches job sites worldwide** by job title and country, see [Job sites](#job-sites).
- **CV editor:** choose one of eight designs, shown with your own CV, change the content, make an adapted version for each job and save it as a PDF.
- **Start an application with one click:** opens the application page of the company. A bookmark fills in your contact details there, see [Fill in application forms](#fill-in-application-forms). You check the form and send it yourself, and one more click marks the job as applied.
- Reads the public job feeds of Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Recruitee, Workable, Workday, BambooHR, softgarden and Teamtailor.
- Finds the job board of a company when you paste the address of its careers page.
- Rates every ad and shows the reasons, for example "+2.5 title: Linux" or "too far away: at most 3 stars".
- Shows a job that is open in several places only once.
- Sends a message to Discord or by email when a good new ad appears.
- Searches the full text of all ads.
- Stores a status, a note and your own rating for each ad.
- Marks ads as closed when they disappear from the job board. Ads you saved or applied for stay visible.

It needs Python 3.11 or newer and no other packages. Only the upload of a PDF also needs `pdftotext` (package `poppler-utils`) or the Python package `pypdf`. The Docker image contains it.

## Try it without your own data

```sh
python3 -m pdftojob demo
```

Then open http://127.0.0.1:8080. The demo uses invented data and forgets everything when you stop it.

## Use it

```sh
cp config.example.toml config.toml                       # then remove the example company
python3 -m pdftojob add https://jobs.lever.co/company    # add a company by its careers page
python3 -m pdftojob serve                                # start the web page
python3 -m pdftojob fetch                                # read the job boards, or press "Look for new ads" on the page
```

Set your words, places and companies under **Settings** on the web page, or edit `config.toml` by hand. Both change the same file. When the page saves for the first time, it keeps your hand-written file with its comments as `config.toml.bak`.

![Settings page with companies and rating rules](docs/settings.png)

After a change by hand, run `python3 -m pdftojob rate`. To search in the terminal, run `python3 -m pdftojob search linux --stars 3`.

The database is stored in `~/.local/share/pdf-to-job/jobs.db`. A `jobs.db` in the current folder is used instead if there is one, and `--db` sets any other place.

### Messages about new ads

Add the channels you want to `config.toml`:

```toml
[notify]
min_stars = 4
discord_webhook_file = "discord-webhook.txt"

# Email works as well, alone or together with Discord.
smtp_host = "smtp.example.com"
smtp_port = 587
smtp_user = "me@example.com"
smtp_password_file = "smtp-password.txt"
mail_from = "me@example.com"
mail_to = "me@example.com"
```

Webhook address and password are kept in files of their own, next to `config.toml`, so they do not end up in a screenshot or on GitHub with it. Make them readable only for you (`chmod 600`). In Discord, you find the address under *Server settings → Integrations → Webhooks*.

Run `python3 -m pdftojob test-message` to try it. After that, every `fetch` reports new ads once. The first run of a company is only the starting point and sends nothing.

### The public test page

`python3 -m pdftojob online` starts the version behind the link at the top. It has no database and does not store CVs or searches:

- The server reads a PDF in its memory, returns the result and forgets it.
- The CV lives only in JavaScript variables of the open page, without cookies or browser storage.
- For the search, it sends only the job title and the country to the job sites that search for a title. These answers are never kept. Feeds that are the same for everybody are kept in memory for an hour.
- Error messages never quote what was sent.
- With `--counts FILE`, it counts per day how many CVs were read, how many could not be read and how many searches ran. These three numbers are all it writes. Open the page with `?test` at the end to leave out your own tests.

For a page that strangers can reach, read the PDF files in a second process without access to your network (`--reader ADDRESS`), and limit the number of requests in the web server in front. That web server must not write uploads to its disk either: with nginx, set `proxy_request_buffering off` and `proxy_buffering off`.

### With Docker

```sh
mkdir -p data && cp config.example.toml data/config.toml
docker compose up -d --build
docker compose exec pdftojob python -m pdftojob --config /data/config.toml --db /data/jobs.db fetch
```

The container runs as user 1000, which needs write access to `data`. Use cron or a systemd timer to run `fetch` regularly. Once or twice a day is enough. Secrets for messages belong in `data` too.

### Why TOML for the settings?

`config.toml` holds your job boards, places and rating rules. TOML is a plain text format for settings.

- **Instead of JSON:** TOML allows comments, so the example file can explain every setting. JSON has no comments, and one extra comma makes the whole file invalid.
- **Instead of YAML:** Python 3.11 and newer can read TOML without extra packages. YAML needs one, and a wrong indentation can break the file or change its meaning.

## Job sites

The search by job title uses sites whose terms I read on 19 December 2026. Every ad names its site and links to it, because most of them ask for that.

| Site (`type`) | Covers | Permission |
|---|---|---|
| [Adzuna](https://www.adzuna.de) (`adzuna`) | All kinds of jobs in Germany and many countries, by title and country | The [API](https://developer.adzuna.com/) is free; it asks for the credit "Jobs by Adzuna" and a link back, and every ad links to its Adzuna page. Needs ADZUNA_APP_ID and ADZUNA_APP_KEY in the environment |
| [Himalayas](https://himalayas.app) (`himalayas`) | Remote jobs worldwide, by title and country | The [API terms](https://himalayas.app/terms) allow showing the jobs in an own app without asking first |
| [Jobicy](https://jobicy.com) (`jobicy`) | Remote jobs worldwide of the last seven days, by title and country | The [API page](https://jobicy.com/jobs-rss-feed) allows use in own products with credit |
| [Remote OK](https://remoteok.com) (`remoteok`) | The newest 100 remote jobs worldwide | The [API](https://remoteok.com/api) allows it with a link and the name of the site |
| [Arbetsförmedlingen](https://arbetsformedlingen.se) (`arbetsformedlingen`) | All kinds of jobs in Sweden | [Open data](https://data.arbetsformedlingen.se) of the Swedish Public Employment Service |
| [GermanTechJobs](https://germantechjobs.de) (`germantechjobs`) | IT jobs in Germany, also on site | Public [RSS feed](https://germantechjobs.de/rss) of the site, no terms of use found |
| [SwissDevJobs](https://swissdevjobs.ch) (`swissdevjobs`), DevITjobs [UK](https://devitjobs.uk) (`devitjobs-uk`), [US](https://devitjobs.com) (`devitjobs-us`), [FR](https://devitjobs.fr) (`devitjobs-fr`) and [NL](https://devitjobs.nl) (`devitjobs-nl`) | IT jobs in Switzerland, the UK, the USA, France and the Netherlands, also on site | Public RSS feeds (`/rss`) by the makers of GermanTechJobs, no terms of use found |
| [Feina Activa](https://feinaactiva.gencat.cat) (`feinaactiva`) | All kinds of jobs in Catalonia, Spain | Open data of the Generalitat de Catalunya, its [legal notice](https://web.gencat.cat/ca/avis-legal) allows reuse with the source |
| [Berlin Startup Jobs](https://berlinstartupjobs.com) (`berlinstartupjobs`) | The newest jobs at start-ups in Berlin | Public [RSS feed](https://berlinstartupjobs.com/feed/) of the site, no terms of use for readers found |
| [Working Nomads](https://www.workingnomads.com) (`workingnomads`) | The newest remote jobs worldwide | Public [API](https://www.workingnomads.com/api/exposed_jobs/) linked on the site, its [terms](https://www.workingnomads.com/terms-and-conditions) do not mention it |

BambooHR (`<board>.bamboohr.com/careers/list`), softgarden (`<board>.career.softgarden.de/jobs.feed.json`) and Teamtailor (`<board>.teamtailor.com/jobs.json`) are read from the public career-site feeds these systems expose, checked on 23 December 2026, with no login and no key; a company can turn its public feed off.

"No terms found" is not a permission. If you run one of these sites and do not want this, please open an [issue](https://github.com/thomas-feldmann/pdf-to-job/issues) and I will remove it. Terms can change, so check them yourself before you use PDF-to-Job for more than your own search.

**Not used, and why:** [Landing.jobs](https://landing.jobs/tos) and [We Work Remotely](https://weworkremotely.com) forbid copying their ads. [Remotive](https://remotive.com) offers only a few ads without a contract. The public feed of The Muse no longer answers. Arbeitsagentur and Arbeitnow gave no permission that I could find, so version 1.2 removed them.

The upload of a CV adds these sites for you. By hand, an entry in `config.toml` looks like this:

```toml
[[sources]]
type = "himalayas"
board = "linux-admin"            # any name of your choice
name = "Himalayas"
search = "Linux Administrator"   # for himalayas, jobicy and arbetsformedlingen
country = "DE"                   # optional, for himalayas, jobicy, remoteok and workingnomads
```

## How the crawler works

It is a small API reader rather than a classic web crawler. It does not follow links, log in or get around any blocks. It only asks the job boards you entered, through feeds that anyone can read. Workday does not document its feed officially: it is the one its own career pages use.

The only web page it ever reads is the careers page you paste when you add a company. It looks there for a link to a supported job board.

`python3 -m pdftojob fetch` does this for each board, one after another:

1. **Read the list of ads.** Every provider names its fields differently, so each one has its own small reader in [`pdftojob/sources.py`](pdftojob/sources.py).
2. **Bring them into one form:** title, company, location, link, date, full text, remote or not, and salary if given. HTML becomes plain text.
3. **Store them** in a SQLite database. Each ad has a fixed key made of provider, board and ad number, so a known ad is updated and not stored twice.
4. **Mark missing ads as closed.** This happens only if the board was read completely. Job sites show only a part of their ads, so there an ad is closed after four days without being seen. An error never closes ads by mistake. Ads of companies you removed are closed too.

At the end, all ads are rated with your rules and messages are sent.

| Provider | Requests per run | Details |
|---|---|---|
| Himalayas | Up to 3 | The best 60 hits, with the yearly salary if given. Ads past their end date are skipped |
| Jobicy, Remote OK, Working Nomads, Arbetsförmedlingen | 1 | Only ads with a wanted title are stored |
| GermanTechJobs, SwissDevJobs, DevITjobs | 1 | Feeds of 0.2 to 2 MB (compressed) with the yearly salary. They do not name the place |
| Feina Activa | 1 | One file with all ads (7 MB). The salary is mostly monthly, so it is not used |
| Berlin Startup Jobs | 3 | Only the first sentences of each ad |
| Greenhouse | 1 per board | The date is the last update, not the first publication |
| Lever (global and EU) | 1 per board | Also gives the yearly salary, if the company entered one |
| Ashby | 1 per board | Says directly whether a job is remote |
| SmartRecruiters | 1 per 100 ads, plus 1 per matching ad | The full text is read only if the title matches one of your rules with positive points and no excluded word |
| Personio | 1 or 2 per board | Asks for the English version if an ad has no text otherwise |
| Recruitee | 1 per board | Also gives the yearly salary, if the company entered one |
| Workable | 1 per board | Says directly whether a job is remote |
| Workday | 1 per 20 ads, plus 1 per matching ad | At most 1000 ads per board. For larger companies, set `search` to read only ads with these words |

**Being polite:** It sends one request at a time, waits half a second between boards and between several requests to the same board, and identifies itself as `pdf-to-job (personal job search tool)`.

**When something fails:** A request may wait up to 30 seconds for an answer, and answers over 60 MB are rejected. If a board fails, the error is shown, its stored ads stay as they are, and the next board follows. There is no automatic retry. `fetch` then ends with exit code 1, so cron or a script can notice it.

**Same job in several places:** Ads of one company are grouped if their titles are the same apart from the place and additions such as "(m/f/d)". Two different jobs with exactly the same title are grouped as well. You can open each of them from the ad.

**Limits:** It does not find companies on its own, you add them. The job sites mainly have remote jobs; jobs on site come from the eight countries with own sites in the table above and from the companies you add. It cannot read LinkedIn, Indeed, StepStone or career pages without a supported job board behind them. Remote jobs are partly recognised by words such as "remote" or "home office" in the title or location, which can be wrong.

**Adding a provider:** Write a reader in `pdftojob/sources.py`, add it to `READERS` there and to `SOURCE_TYPES` in `pdftojob/config.py`. To recognise its addresses, extend `detect` in `pdftojob/boards.py`.

## Ideas for more sources

### Game studios that work right away

These boards answered on 19 December 2026. Studios change their provider now and then, so an entry can stop working.

| `type` | Studio and `board` |
|---|---|
| `greenhouse` | Epic Games `epicgames`, Riot Games `riotgames`, Rockstar Games `rockstargames`, 2K `2k`, Bungie `bungie`, Firaxis `firaxis`, Naughty Dog `naughtydog`, Sony Interactive Entertainment `sonyinteractiveentertainmentglobal`, Roblox `roblox`, Scopely `scopely`, Wargaming `wargamingen` |
| `lever` | Larian Studios `larian`, Kabam `kabam`, Jam City `jamcity` |
| `ashby` | Supercell `supercell`, thatgamecompany `thatgamecompany` |
| `smartrecruiters` | CD PROJEKT RED `CDPROJEKTRED`, Ubisoft `Ubisoft2`, GOG `GOGcom`, People Can Fly `PeopleCanFly`, Techland `TechlandSA` |
| `personio` | Bigpoint `bigpoint`, DECK13 `deck13` |
| `recruitee` | 11 bit studios `11bitstudios`, Huuuge Games `huuuge` |
| `workable` | Rebellion `rebellion` |

Copy one into `config.toml`, for example:

```toml
[[sources]]
type = "lever"
board = "larian"
name = "Larian Studios"
```

For any other studio, open its careers page and try `python3 -m pdftojob add ADDRESS`.

### German companies

Companies that use **Personio**, which is common in Germany, work with `pdftojob add ADDRESS`.

### Sources that need a new reader

- **Teamtailor:** many careers pages with this provider offer a feed under `/jobs.rss`, for example [Paradox Interactive](https://career.paradoxplaza.com/jobs.rss).
- **Studios with their own careers page:** [Electronic Arts](https://jobs.ea.com), [Blizzard](https://careers.blizzard.com) and [Valve](https://www.valvesoftware.com/en/jobs), for example. No supported board was found there, so each needs a reader of its own.
- **German public sector:** [service.bund.de](https://www.service.bund.de) offers feeds, but they did not answer in a test. For [Interamt](https://www.interamt.de), no open feed was found.

Suggestions are welcome as an [issue](https://github.com/thomas-feldmann/pdf-to-job/issues).

## Good to know

- **There is no login.** The page is reachable only from your own computer by default. Do not open it to the internet.
- On a home server, the page opens under an IP address or `localhost`. For any other name, start it with `serve --hostname jobs.lan`. This protects you from websites that try to reach the page through your browser.
- `config.toml` and the database stay out of git, because they contain your job search.
- The rating is a filter, not a judgement. Read the ads yourself.
- Salary counts only if the job board gives it as a separate yearly value. Lever, Recruitee, Himalayas, Jobicy, Remote OK, GermanTechJobs, SwissDevJobs and DevITjobs do.

### Project folder on a network drive (NFS)

I keep this folder on an NFS share. Now and then, Git stops there with this message:

```
fatal: Unable to read current working directory: No such file or directory
```

This comes from Git and the network drive, not from PDF-to-Job. I have not found the exact cause. Two things helped me:

- Run Git from a local folder: `git -C /path/to/pdf-to-job status`
- Or work in a clone on a local disk.

The database is on your local disk unless you choose another place. Leave it there: SQLite [advises against network drives](https://www.sqlite.org/useovernet.html), because unreliable file locking can damage the database.

## Other tools you can host yourself

Many other projects do more than this one. The table is based on their own descriptions as of 19 December 2026. I have not installed them for this comparison, so check their pages before you decide.

| Project | Where the ads come from | How ads are rated | Runs with | Strong at |
|---|---|---|---|---|
| **PDF-to-Job** | 8 providers, including Personio and Workday, and 13 job sites | Your CV and your own word rules, with reasons | Python only, SQLite | Small, easy to read, no AI needed, CV editor, Android app |
| [boardwatch](https://github.com/mit112/boardwatch) | 10 providers, including Workday and Workable, plus Amazon, Apple and TikTok | Match with your profile, with reasons; AI optional | Python or Docker, SQLite | Quotes hard requirements such as visa or degree, sends notifications |
| [jobHunt](https://github.com/xcarolan/jobhunt) | Greenhouse, Lever, Ashby, Workday | Formula based on skills and experience | Docker, PostgreSQL | Finds a company's job board, email and Slack alerts, contacts |
| [JobSync](https://github.com/Gsync/jobsync) | Greenhouse, Lever, Ashby, with a company directory | Local score first, then AI | Docker, PostgreSQL | Tracking applications, interviews, contacts and resumes |
| [JobOps](https://github.com/DaKheera47/job-ops) | LinkedIn, Indeed, Glassdoor and more than 10 others | AI, 0 to 100 | Docker | Many large job sites, tailored CVs, reads replies from Gmail |
| [JobSentinel](https://github.com/cboyd0319/JobSentinel) | Public feeds, career pages, regional boards | On your computer; external AI optional | Desktop app | Signs of fake or outdated ads, salary, alerts |
| [career-ops](https://github.com/career-ops-hq/career-ops) | Ashby, Greenhouse, Lever and a shared map of companies | AI, 1 to 5 | AI tools such as Claude Code | CVs, cover letters and interview preparation |

**PDF-to-Job fits if** you already know which companies interest you, want to see exactly why an ad got its stars, and do not want to set up AI, accounts or a database server.

**Another tool fits better if** you want to search LinkedIn or Indeed, keep track of interviews and contacts, or have AI write CVs and cover letters.

### What is still missing here

These are gaps, not promises:

- **More sources:** see [Ideas for more sources](#ideas-for-more-sources).
- **Built-in schedule:** regular runs need cron or a systemd timer.
- **More about applications:** no dates for interviews or reminders, no contacts and no statistics.
- **Cover letters:** there is an editor for the CV only.
- **Sending applications:** the bookmark fills in contact details only. Questions, uploads and sending stay with you. This is on purpose.
- **Autofill in the phone apps:** the bookmark works in desktop browsers. The apps open the application page in the browser of the phone.
- **Export and backup:** there is no button for it. To back up, stop the program and copy the database file.
- **Login:** there is none, so the page is not meant for several people or the open internet.
- **Easy installation:** no package on PyPI and no ready-made Docker image.
- **Retries:** a board that fails is read again only on the next run.

## How it was made

I built this with AI tools (Claude Code) for my own job search. I decided what it should do, set the rules and use it. The AI wrote the code, and I am still learning Python. The version I use at home has more sources and is tailored to me. This one was written anew to share.

## Tests

```sh
python3 -m unittest discover -s tests
```

The tests of the autofill bookmark need Node.js and are skipped without it.

## License

MIT
