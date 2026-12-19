# Job Scout

Job Scout collects job ads from company job boards, rates them from 0 to 5 stars by your own rules, and keeps track of your applications. It runs on your own computer or home server.

![List of rated ads next to the opened ad](docs/desktop.png)

*All companies and ads in the screenshots are invented.*

## What it does

- Reads the public job board APIs of Greenhouse, Lever, Ashby and SmartRecruiters.
- Rates every ad and shows the reasons, for example "+2.5 title: Linux" or "too far away: at most 3 stars".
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
cp config.example.toml config.toml   # then enter job boards, places and words
python3 -m jobscout fetch            # read the job boards
python3 -m jobscout serve            # start the web page
```

After a change to the rating rules, run `python3 -m jobscout rate`. To search in the terminal, run `python3 -m jobscout search linux --stars 3`.

### With Docker

```sh
mkdir -p data && cp config.example.toml data/config.toml
docker compose up -d --build
docker compose exec jobscout python -m jobscout --config /data/config.toml --db /data/jobs.db fetch
```

The container runs as user 1000, which needs write access to `data`. Use cron or a systemd timer to run `fetch` regularly. Once or twice a day is enough.

### Why TOML for the settings?

`config.toml` holds your job boards, places and rating rules. TOML is a plain text format for settings.

- **Instead of JSON:** TOML allows comments, so the example file can explain every setting. JSON has no comments, and one extra comma makes the whole file invalid.
- **Instead of YAML:** Python 3.11 and newer can read TOML without extra packages. YAML needs one, and a wrong indentation can break the file or change its meaning.

## How the crawler works

It is a small API reader rather than a classic web crawler. It does not follow links, read HTML pages, log in or get around any blocks. It only asks the job boards you entered in `config.toml`, through the public JSON addresses the providers offer for this.

`python3 -m jobscout fetch` does this for each board, one after another:

1. **Read the list of ads.** Every provider names its fields differently, so each one has its own small reader in [`jobscout/sources.py`](jobscout/sources.py).
2. **Bring them into one form:** title, company, location, link, date, full text, remote or not, and salary if given. HTML becomes plain text.
3. **Store them** in a SQLite database. Each ad has a fixed key made of provider, board and ad number, so a known ad is updated and not stored twice.
4. **Mark missing ads as closed.** This happens only if the board was read completely. An error never closes ads by mistake.

At the end, all ads are rated with your rules.

| Provider | Requests per run | Details |
|---|---|---|
| Greenhouse | 1 per board | The date is the last update, not the first publication |
| Lever (global and EU) | 1 per board | Also gives the yearly salary, if the company entered one |
| Ashby | 1 per board | Says directly whether a job is remote |
| SmartRecruiters | 1 per 100 ads, plus 1 per matching ad | The full text is read only if the title matches one of your rules with positive points and no excluded word |

**Being polite:** It sends one request at a time, waits half a second between boards and between SmartRecruiters requests, and identifies itself as `job-scout (personal job search tool)`.

**When something fails:** A request may wait up to 30 seconds for an answer, and answers over 60 MB are rejected. If a board fails, the error is shown, its stored ads stay as they are, and the next board follows. There is no automatic retry. `fetch` then ends with exit code 1, so cron or a script can notice it.

**Limits:** It does not find companies for you, and it cannot read LinkedIn, Indeed, StepStone or companies' own career pages. Remote jobs are partly recognised by words such as "remote" or "home office" in the title or location, which can be wrong.

**Adding a provider:** Write a reader in `jobscout/sources.py`, add it to `READERS` there and to `SOURCE_TYPES` in `jobscout/config.py`.

## Good to know

- **There is no login.** The page is reachable only from your own computer by default. Do not open it to the internet.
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

Keep the database on a local disk too, for example with `--db ~/jobs.db`. SQLite [advises against network drives](https://www.sqlite.org/useovernet.html), because unreliable file locking can damage the database.

## Other tools you can host yourself

Many other projects do more than this one. The table is based on their own descriptions as of 19 December 2026. I have not installed them for this comparison, so check their pages before you decide.

| Project | Where the ads come from | How ads are rated | Runs with | Strong at |
|---|---|---|---|---|
| **Job Scout** | Greenhouse, Lever, Ashby, SmartRecruiters | Your own word rules, with reasons | Python only, SQLite | Small, easy to read, no AI needed |
| [boardwatch](https://github.com/mit112/boardwatch) | 10 providers, including Workday and Workable, plus Amazon, Apple and TikTok | Match with your profile, with reasons; AI optional | Python or Docker, SQLite | Quotes hard requirements such as visa or degree, sends notifications |
| [jobHunt](https://github.com/xcarolan/jobhunt) | Greenhouse, Lever, Ashby, Workday | Formula based on skills and experience | Docker, PostgreSQL | Finds a company's job board, email and Slack alerts, contacts |
| [JobSync](https://github.com/Gsync/jobsync) | Greenhouse, Lever, Ashby, with a company directory | Local score first, then AI | Docker, PostgreSQL | Tracking applications, interviews, contacts and resumes |
| [JobOps](https://github.com/DaKheera47/job-ops) | LinkedIn, Indeed, Glassdoor and more than 10 others | AI, 0 to 100 | Docker | Many large job sites, tailored CVs, reads replies from Gmail |
| [JobSentinel](https://github.com/cboyd0319/JobSentinel) | Public feeds, career pages, regional boards | On your computer; external AI optional | Desktop app | Signs of fake or outdated ads, salary, alerts |
| [career-ops](https://github.com/career-ops-hq/career-ops) | Ashby, Greenhouse, Lever and a shared map of companies | AI, 1 to 5 | AI tools such as Claude Code | CVs, cover letters and interview preparation |

**Job Scout fits if** you already know which companies interest you, want to see exactly why an ad got its stars, and do not want to set up AI, accounts or a database server.

**Another tool fits better if** you want to search LinkedIn or Indeed, get alerts, or have CVs and cover letters written.

### What is still missing here

These are gaps, not promises:

- **Alerts:** no message by email, Discord or similar when a good new ad appears.
- **More sources:** Workday, Workable, Personio and Recruitee, for example.
- **Finding boards:** you have to look up each board name yourself. Pasting the address of a careers page is not enough.
- **Built-in schedule:** regular runs need cron or a systemd timer.
- **Settings in the browser:** boards and rules can only be changed in `config.toml`.
- **Duplicates:** the same job posted once per city appears several times.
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
