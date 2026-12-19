# Job Scout

Job Scout collects job ads from company job boards, rates them from 0 to 5 stars by your own rules, and keeps track of your applications. It runs on your own computer or home server.

![List of rated ads next to the opened ad](docs/desktop.png)

*All companies and ads in the screenshots are invented.*

## What it does

- Reads the public job feeds of Greenhouse, Lever, Ashby, SmartRecruiters, Personio, Recruitee, Workable and Workday.
- Finds the job board of a company when you paste the address of its careers page.
- Rates every ad and shows the reasons, for example "+2.5 title: Linux" or "too far away: at most 3 stars".
- Shows a job that is open in several places only once.
- Sends a message to Discord or by email when a good new ad appears.
- Searches the full text of all ads.
- Stores a status, a note and your own rating for each ad.
- Marks ads as closed when they disappear from the job board. Ads you saved or applied for stay visible.

It needs Python 3.11 or newer and no other packages.

## Try it

```sh
python3 -m jobscout demo
```

Then open http://127.0.0.1:8080. The demo uses invented data and forgets everything when you stop it.

## Use it

```sh
cp config.example.toml config.toml                       # then remove the example company
python3 -m jobscout add https://jobs.lever.co/company    # add a company by its careers page
python3 -m jobscout serve                                # start the web page
python3 -m jobscout fetch                                # read the job boards, in a second terminal
```

Set your words, places and companies under **Settings** on the web page, or edit `config.toml` by hand. Both change the same file. When the page saves for the first time, it keeps your hand-written file with its comments as `config.toml.bak`.

![Settings page with companies and rating rules](docs/settings.png)

After a change by hand, run `python3 -m jobscout rate`. To search in the terminal, run `python3 -m jobscout search linux --stars 3`.

The database is stored in `~/.local/share/job-scout/jobs.db`. A `jobs.db` in the current folder is used instead if there is one, and `--db` sets any other place.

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

Run `python3 -m jobscout test-message` to try it. After that, every `fetch` reports new ads once. The first run of a company is only the starting point and sends nothing.

### With Docker

```sh
mkdir -p data && cp config.example.toml data/config.toml
docker compose up -d --build
docker compose exec jobscout python -m jobscout --config /data/config.toml --db /data/jobs.db fetch
```

The container runs as user 1000, which needs write access to `data`. Use cron or a systemd timer to run `fetch` regularly. Once or twice a day is enough. Secrets for messages belong in `data` too.

### Why TOML for the settings?

`config.toml` holds your job boards, places and rating rules. TOML is a plain text format for settings.

- **Instead of JSON:** TOML allows comments, so the example file can explain every setting. JSON has no comments, and one extra comma makes the whole file invalid.
- **Instead of YAML:** Python 3.11 and newer can read TOML without extra packages. YAML needs one, and a wrong indentation can break the file or change its meaning.

## How the crawler works

It is a small API reader rather than a classic web crawler. It does not follow links, log in or get around any blocks. It only asks the job boards you entered, through feeds that anyone can read. Workday does not document its feed officially: it is the one its own career pages use.

The only web page it ever reads is the careers page you paste when you add a company. It looks there for a link to a supported job board.

`python3 -m jobscout fetch` does this for each board, one after another:

1. **Read the list of ads.** Every provider names its fields differently, so each one has its own small reader in [`jobscout/sources.py`](jobscout/sources.py).
2. **Bring them into one form:** title, company, location, link, date, full text, remote or not, and salary if given. HTML becomes plain text.
3. **Store them** in a SQLite database. Each ad has a fixed key made of provider, board and ad number, so a known ad is updated and not stored twice.
4. **Mark missing ads as closed.** This happens only if the board was read completely. An error never closes ads by mistake. Ads of companies you removed are closed too.

At the end, all ads are rated with your rules and messages are sent.

| Provider | Requests per run | Details |
|---|---|---|
| Greenhouse | 1 per board | The date is the last update, not the first publication |
| Lever (global and EU) | 1 per board | Also gives the yearly salary, if the company entered one |
| Ashby | 1 per board | Says directly whether a job is remote |
| SmartRecruiters | 1 per 100 ads, plus 1 per matching ad | The full text is read only if the title matches one of your rules with positive points and no excluded word |
| Personio | 1 or 2 per board | Asks for the English version if an ad has no text otherwise |
| Recruitee | 1 per board | Also gives the yearly salary, if the company entered one |
| Workable | 1 per board | Says directly whether a job is remote |
| Workday | 1 per 20 ads, plus 1 per matching ad | At most 1000 ads per board. For larger companies, set `search` to read only ads with these words |

**Being polite:** It sends one request at a time, waits half a second between boards and between several requests to the same board, and identifies itself as `job-scout (personal job search tool)`.

**When something fails:** A request may wait up to 30 seconds for an answer, and answers over 60 MB are rejected. If a board fails, the error is shown, its stored ads stay as they are, and the next board follows. There is no automatic retry. `fetch` then ends with exit code 1, so cron or a script can notice it.

**Same job in several places:** Ads of one company are grouped if their titles are the same apart from the place and additions such as "(m/f/d)". Two different jobs with exactly the same title are grouped as well. You can open each of them from the ad.

**Limits:** It does not find companies for you, and it cannot read LinkedIn, Indeed, StepStone or career pages without a supported job board behind them. Remote jobs are partly recognised by words such as "remote" or "home office" in the title or location, which can be wrong.

**Adding a provider:** Write a reader in `jobscout/sources.py`, add it to `READERS` there and to `SOURCE_TYPES` in `jobscout/config.py`. To recognise its addresses, extend `detect` in `jobscout/boards.py`.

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

For any other studio, open its careers page and try `python3 -m jobscout add ADDRESS`.

### Sources that need a new reader

- **Teamtailor:** many careers pages with this provider offer a feed under `/jobs.rss`, for example [Paradox Interactive](https://career.paradoxplaza.com/jobs.rss).
- **Studios with their own careers page:** [Electronic Arts](https://jobs.ea.com), [Blizzard](https://careers.blizzard.com) and [Valve](https://www.valvesoftware.com/en/jobs), for example. No supported board was found there, so each needs a reader of its own.
- **Job sites with a public API:** [Arbeitnow](https://www.arbeitnow.com/api/job-board-api) (many jobs in Germany), [Remotive](https://remotive.com/api/remote-jobs) and [Remote OK](https://remoteok.com/api) (remote jobs). Read their terms first. Remote OK, for example, asks for a link back to its site.

Suggestions are welcome as an [issue](https://github.com/thomas-feldmann/job-scout/issues).

## Good to know

- **There is no login.** The page is reachable only from your own computer by default. Do not open it to the internet.
- On a home server, the page opens under an IP address or `localhost`. For any other name, start it with `serve --hostname jobs.lan`. This protects you from websites that try to reach the page through your browser.
- `config.toml` and the database stay out of git, because they contain your job search.
- The rating is a filter, not a judgement. Read the ads yourself.
- Salary counts only if the job board gives it as a separate yearly value. At the moment only Lever does.

### Project folder on a network drive (NFS)

I keep this folder on an NFS share. Now and then, Git stops there with this message:

```
fatal: Unable to read current working directory: No such file or directory
```

This comes from Git and the network drive, not from Job Scout. I have not found the exact cause. Two things helped me:

- Run Git from a local folder: `git -C /path/to/job-scout status`
- Or work in a clone on a local disk.

The database is on your local disk unless you choose another place. Leave it there: SQLite [advises against network drives](https://www.sqlite.org/useovernet.html), because unreliable file locking can damage the database.

## Other tools you can host yourself

Many other projects do more than this one. The table is based on their own descriptions as of 19 December 2026. I have not installed them for this comparison, so check their pages before you decide.

| Project | Where the ads come from | How ads are rated | Runs with | Strong at |
|---|---|---|---|---|
| **Job Scout** | 8 providers, including Personio and Workday | Your own word rules, with reasons | Python only, SQLite | Small, easy to read, no AI needed |
| [boardwatch](https://github.com/mit112/boardwatch) | 10 providers, including Workday and Workable, plus Amazon, Apple and TikTok | Match with your profile, with reasons; AI optional | Python or Docker, SQLite | Quotes hard requirements such as visa or degree, sends notifications |
| [jobHunt](https://github.com/xcarolan/jobhunt) | Greenhouse, Lever, Ashby, Workday | Formula based on skills and experience | Docker, PostgreSQL | Finds a company's job board, email and Slack alerts, contacts |
| [JobSync](https://github.com/Gsync/jobsync) | Greenhouse, Lever, Ashby, with a company directory | Local score first, then AI | Docker, PostgreSQL | Tracking applications, interviews, contacts and resumes |
| [JobOps](https://github.com/DaKheera47/job-ops) | LinkedIn, Indeed, Glassdoor and more than 10 others | AI, 0 to 100 | Docker | Many large job sites, tailored CVs, reads replies from Gmail |
| [JobSentinel](https://github.com/cboyd0319/JobSentinel) | Public feeds, career pages, regional boards | On your computer; external AI optional | Desktop app | Signs of fake or outdated ads, salary, alerts |
| [career-ops](https://github.com/career-ops-hq/career-ops) | Ashby, Greenhouse, Lever and a shared map of companies | AI, 1 to 5 | AI tools such as Claude Code | CVs, cover letters and interview preparation |

**Job Scout fits if** you already know which companies interest you, want to see exactly why an ad got its stars, and do not want to set up AI, accounts or a database server.

**Another tool fits better if** you want to search LinkedIn or Indeed, keep track of interviews and contacts, or have CVs and cover letters written.

### What is still missing here

These are gaps, not promises:

- **More sources:** see [Ideas for more sources](#ideas-for-more-sources).
- **Built-in schedule:** regular runs need cron or a systemd timer, and the web page has no button to read the boards.
- **More about applications:** no dates for interviews or reminders, no contacts, no files and no statistics.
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

## License

MIT
