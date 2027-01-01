"""Creates the jobs and processes of a news site and the matching answers from a seed.

The same seed always gives the same files and answers. "plan.json" is for the
supervisor in the shell container only, participants never see it.
"""
import json
import random
from datetime import datetime, timedelta

PROGRAMS = ["feed-sync", "thumbnailer", "search-index", "comment-filter", "weather-cache", "archive-pack", "image-proxy",
            "ad-rotator", "stats-collect", "sitemap-build", "mail-digest", "poll-counter", "video-index", "podcast-feed"]
# Names of other programs: the command line, as these programs write it themselves.
DISGUISES = [["nginx: worker process"], ["nginx: cache manager process"], ["php-fpm: pool www"],
             ["crond", "-b", "-l", "8"], ["nginx: cache loader process"]]
VERBS = ["refresh", "collect", "publish", "check", "sort", "prepare", "renew", "merge"]
THINGS = ["front", "headlines", "pictures", "comments", "weather", "results", "events", "letters", "markets", "traffic"]
DESKS = ["north", "south", "harbour", "city", "culture", "sports"]
QUEUES = ["fast", "slow", "media", "text", "night", "mixed"]
EDITORS = ["lena", "marek", "yusuf", "clara", "henrik", "paula"]
LOGS = "/var/log/news"
MEGABYTE = 1024 * 1024


def choose_jobs(rng):
    """Returns (jobs, index of the job that starts the disguised process).

    A job is (desk, queue, slot). For each two of these values, other jobs have
    the same two, so only all three together lead to the right one.
    """
    desk, queue, slot = rng.choice(DESKS), rng.choice(QUEUES), rng.randint(2, 9)
    jobs = {(desk, queue, slot)}
    for _ in range(2):
        jobs.add((desk, queue, rng.choice([number for number in range(2, 10) if number != slot])))
        jobs.add((desk, rng.choice([name for name in QUEUES if name != queue]), slot))
        jobs.add((rng.choice([name for name in DESKS if name != desk]), queue, slot))
    while len(jobs) < 18:
        jobs.add((rng.choice(DESKS), rng.choice(QUEUES), rng.randint(2, 9)))
    ordered = sorted(jobs)
    rng.shuffle(ordered)
    return ordered, ordered.index((desk, queue, slot))


def schedule(rng, runs):
    """Jobs with a running process start with the server, the others at fixed times or also with the server."""
    if runs or rng.random() < 0.3:
        return "@reboot"
    return rng.choice([f"*/{rng.choice([5, 10, 15, 20])} * * * *", f"{rng.randint(0, 59)} * * * *",
                       f"{rng.randint(0, 59)} {rng.randint(0, 23)} * * *"])


def log_file(rng, program, name, size, deleted):
    time = datetime(2026, rng.randint(1, 12), rng.randint(1, 28)) + timedelta(seconds=rng.randint(0, 86399))
    number = rng.randint(10000, 99999)
    return {"path": f"{LOGS}/{name}", "first": f"{time:%Y-%m-%d %H:%M:%S} {program}: run {number} started by {rng.choice(EDITORS)}",
            "line": f"{time + timedelta(seconds=2):%Y-%m-%d %H:%M:%S} {program}: run {number} finished item",
            "size": size, "deleted": deleted}


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"quiet-process:{seed}")
    jobs, target = choose_jobs(rng)
    names = rng.sample([f"{verb}-{thing}" for verb in VERBS for thing in THINGS], len(jobs))
    # The first process is the disguised one, the second one keeps the large file.
    programs = rng.sample(PROGRAMS, 9)
    started = [target] + rng.sample([index for index in range(len(jobs)) if index != target], len(programs) - 1)
    ports = rng.sample(range(20000, 32000), 6)
    title = rng.choice(DISGUISES)

    plan = []
    for index, program in enumerate(programs):
        desk, queue, slot = jobs[started[index]]
        if index == 0:
            arguments = title
        elif index == 2:
            arguments = [f"{program}: waiting for work"]  # unusual, but it is its own name
        else:
            arguments = [f"/usr/lib/news/{program}", f"--interval={rng.choice([30, 45, 60, 90, 120, 300])}"]
        files = []
        if index == 1:
            files.append(log_file(rng, program, f"{program}.log.1", int(rng.uniform(9, 10.5) * MEGABYTE), True))
        if index in (0, 3, 4):  # small deleted files are nothing special
            files.append(log_file(rng, program, f"{program}.tmp", rng.randint(2000, 90000), True))
        if index in (1, 2, 5, 6):
            files.append(log_file(rng, program, f"{program}.log", rng.randint(20000, 200000), False))
        plan.append({
            "program": program, "arguments": arguments, "files": files,
            "port": {0: ports[0], 1: ports[1], 3: ports[2], 5: ports[3], 7: ports[4], 8: ports[5]}.get(index),
            "environment": {"SHELL": "/bin/sh", "LOGNAME": "guest", "USER": "guest", "HOME": "/srv/news",
                            "PATH": "/usr/bin:/bin", "SLOT": str(slot), "DESK": desk, "QUEUE": queue},
        })
    answers = {
        "holder": programs[1],
        "line": plan[1]["files"][0]["first"],
        "program": programs[0],
        "port": str(ports[0]),
        "job": names[target],
    }

    crontab = "# Jobs of the news site\nSHELL=/bin/sh\nPATH=/usr/bin:/bin\n\n"
    crontab += "".join(f"{schedule(rng, index in started):<16} guest SLOT={slot} /srv/news/jobs/{name}\n"
                       for index, ((_, _, slot), name) in enumerate(zip(jobs, names)))
    files = {"etc/crontab": crontab,
             "etc/news.conf": f"SITE=The Harbour Courier\nLOGS={LOGS}\nPROGRAMS=/usr/lib/news\n"
                              "ORDERS=/var/spool/news/orders\n",
             "bin/worker": "#!/bin/sh\n# Takes the next order for this desk, queue and slot, and runs its program.\n"
                           ". /srv/news/etc/news.conf\nread -r program options < \"$ORDERS/$DESK-$QUEUE-$SLOT\"\n"
                           "exec \"$PROGRAMS/$program\" $options\n",
             "html/index.html": "<!doctype html>\n<title>The Harbour Courier</title>\n<h1>The Harbour Courier</h1>\n"
                                "<p>We are working on a technical problem.</p>\n"}
    for (desk, queue, _), name in zip(jobs, names):
        verb, thing = name.split("-")
        files[f"jobs/{name}"] = (f"#!/bin/sh\n# {verb.capitalize()} {thing}\n. /srv/news/etc/news.conf\n"
                                 f"export DESK={desk} QUEUE={queue}\nexec /srv/news/bin/worker\n")
    rng.shuffle(plan)
    files["plan.json"] = json.dumps(plan, indent=1)
    return files, answers
