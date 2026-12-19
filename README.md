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

## How it was made

I built this with AI tools (Claude Code) for my own job search. I decided what it should do, set the rules and use it. The AI wrote the code, and I am still learning Python. The version I use at home has more sources and is tailored to me. This one was written anew to share.

## Tests

```sh
python3 -m unittest discover -s tests
```

## License

MIT
