# job-checker

Checks companies' public job feeds every day and picks out new US internships for Summer 2027 in software, AI/ML, data and quant.

## How it works

1. GitHub Actions runs `checker.py` every morning.
2. It reads each company in `companies.json` from the Greenhouse or Ashby job feed.
3. It keeps US internships for the right summer, and drops graduate-only roles and unrelated jobs such as marketing.
4. Results go to the `results` branch: `latest.md` shows what is new, and `jobs.json` holds every match, including when each role was found and closed.

If one feed fails, the others still run and that company's saved roles stay as they were.

## Run it yourself

Python 3.9 or later, nothing to install.

```
python3 checker.py
python3 -m unittest
```

## Add a company

Open its jobs page. If the address is `job-boards.greenhouse.io/NAME` or `jobs.ashbyhq.com/NAME`, add a line to `companies.json`:

```json
{"name": "Example", "source": "greenhouse", "board": "NAME", "tags": ["Startup"]}
```

To change which roles count, edit the patterns at the top of `checker.py`.
