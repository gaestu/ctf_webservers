"""Creates two binary logs of a museum database and the matching answers from a seed.

A temporary MariaDB server writes the logs. The same seed always gives the same
changes and answers.
"""
import random
import shutil
import struct
import subprocess
import tempfile
import time
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIRST_FILE = 41
EMPTY_SERVER = "/opt/mariadb"  # created by the Dockerfile
# Events that the server stamps with its own clock instead of the time of the session
STOP, ROTATE, FORMAT, CHECKPOINT, GTID_LIST = 3, 4, 15, 161, 163

ADJECTIVES = ["Quiet", "Golden", "Northern", "Broken", "Silent", "Early", "Distant", "Green", "Frozen", "Late"]
SUBJECTS = ["Harbour", "Orchard", "Bridge", "Ferry", "Chapel", "Garden", "Mill", "Quarry", "Lighthouse", "Market"]
ENDINGS = ["at Dusk", "in Winter", "after Rain", "with Birds", "in Fog", "by Night", "in Spring", "before the Storm"]
ARTISTS = ["Aurel Brandt", "Cosima Veit", "Edgar Lund", "Henrike Moll", "Ivo Tarnow", "Lotte Ahrens", "Matteo Rusk",
           "Nora Seidl", "Oskar Wendt", "Selma Kroon"]
FAMILIES = ["Ahlborn", "Brack", "Corvin", "Dassel", "Eschen", "Falkner", "Gernot", "Hallberg", "Isenbeck", "Jarnsen",
            "Kolberg", "Lindau", "Morvan", "Nordahl", "Overbeck", "Pallas"]
ROOMS = ["Hall A", "Hall B", "Gallery 1", "Gallery 2", "Gallery 3", "Cabinet", "Depot East", "Depot West"]
STAFF = ["mira.holt", "jonas.reiter", "elif.aydin", "tomas.krug", "ines.maurer", "ruben.sand", "paula.wirth"]
CITIES = ["Altmark", "Birkfeld", "Dornau", "Kranzhafen", "Lindwerder", "Rothsee"]

SCHEMA = """
CREATE TABLE artworks (
  id int(10) unsigned NOT NULL,
  inventory_no varchar(12) NOT NULL,
  title varchar(120) NOT NULL,
  artist varchar(80) NOT NULL,
  painted smallint(5) unsigned DEFAULT NULL,
  owner varchar(80) NOT NULL,
  lender varchar(80) DEFAULT NULL,
  room varchar(20) NOT NULL,
  insured_value decimal(12,2) NOT NULL,
  edited_by varchar(32) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY inventory_no (inventory_no)
);
CREATE TABLE loans (
  id int(10) unsigned NOT NULL,
  artwork_id int(10) unsigned NOT NULL,
  borrower varchar(80) NOT NULL,
  due date NOT NULL,
  status varchar(16) NOT NULL,
  PRIMARY KEY (id),
  KEY artwork_id (artwork_id)
);
CREATE TABLE climate (
  id int(10) unsigned NOT NULL AUTO_INCREMENT,
  room varchar(20) NOT NULL,
  measured_at datetime NOT NULL,
  temperature decimal(4,1) NOT NULL,
  humidity tinyint(3) unsigned NOT NULL,
  PRIMARY KEY (id)
);
"""
CHANGE_OF_STRUCTURE = "ALTER TABLE artworks DROP COLUMN lender, ADD COLUMN donor varchar(80) DEFAULT NULL AFTER painted"


def quote(value):
    return "NULL" if value is None else str(value) if isinstance(value, int) else f"'{value}'"


class Week:
    """Collects the transactions of seven days as SQL."""

    def __init__(self, seed):
        rng = self.rng = random.Random(f"paper-trail:{seed}")
        self.start = datetime(2026, rng.randint(1, 12), rng.randint(1, 21), tzinfo=timezone.utc)
        self.names = ([f"{family} Foundation" for family in FAMILIES] + [f"Estate of {family}" for family in FAMILIES]
                      + [f"{family} Collection" for family in FAMILIES])
        rng.shuffle(self.names)
        titles = [f"{first} {subject} {end}" for first in ADJECTIVES for subject in SUBJECTS for end in ENDINGS]
        numbers = sorted(rng.sample(range(1000, 9999), 140))
        self.inventory = {index + 1: f"KM-{number}" for index, number in enumerate(numbers)}
        self.paintings = {
            key: (key, number, rng.choice(titles), rng.choice(ARTISTS), rng.randint(1780, 1965) if rng.random() < 0.9 else None,
                  rng.choice(self.names), rng.choice(self.names) if rng.random() < 0.5 else None, rng.choice(ROOMS),
                  f"{rng.randint(8, 900) * 500}.00", rng.choice(STAFF))
            for key, number in self.inventory.items()}
        self.loans = {key: (key, rng.choice(list(self.inventory)), f"City Museum {rng.choice(CITIES)}",
                            f"{self.start + timedelta(days=rng.randint(10, 300)):%Y-%m-%d}",
                            rng.choice(["open", "open", "returned"])) for key in range(1, 61)}
        self.transactions = []

    def add(self, second, *statements):
        """Each statement is its SQL text, or (seconds after the start, SQL text)."""
        steps = [step if isinstance(step, tuple) else (0, step) for step in statements]
        self.transactions.append((int(second), len(self.transactions), steps))

    def update(self, keys, **values):
        fields = ", ".join(f"{name} = {quote(value)}" for name, value in values.items())
        where = f"= {keys[0]}" if len(keys) == 1 else f"IN ({', '.join(map(str, keys))})"
        return f"UPDATE artworks SET {fields} WHERE id {where}"

    def working_hours(self):
        return self.rng.randint(0, 6) * 86400 + self.rng.randint(8 * 3600, 18 * 3600)

    def add_routine(self, target):
        """Work of the staff, which never changes the owner of the painting in question."""
        rng, others = self.rng, [key for key in self.inventory if key != target]
        for second in range(rng.randint(0, 600), 7 * 86400, 1800):
            time = self.start + timedelta(seconds=second)
            values = ", ".join(f"('{room}', '{time:%Y-%m-%d %H:%M:%S}', {rng.uniform(18, 22):.1f}, {rng.randint(44, 56)})"
                               for room in ROOMS)
            self.add(second, f"INSERT INTO climate (room, measured_at, temperature, humidity) VALUES {values}")
        for _ in range(70):
            keys = rng.sample(list(self.inventory), rng.choice((1, 1, 2, 3)))
            self.add(self.working_hours(), self.update(keys, room=rng.choice(ROOMS), edited_by=rng.choice(STAFF)))
        for _ in range(40):
            keys = rng.sample(list(self.inventory), rng.choice((1, 2, 4)))
            self.add(self.working_hours(), self.update(keys, insured_value=rng.randint(8, 900) * 500,
                                                       edited_by=rng.choice(STAFF)))
        for _ in range(14):
            self.add(self.working_hours(), self.update([rng.choice(others)], owner=rng.choice(self.names),
                                                       edited_by=rng.choice(STAFF)))
        for _ in range(40):
            self.add(self.working_hours(), f"UPDATE loans SET status = '{rng.choice(['open', 'returned', 'overdue'])}' "
                                           f"WHERE id = {rng.randint(1, 60)}")


def compose(seed):
    """Returns (week, the time when the second file starts, the time of the new structure, facts, answers)."""
    week = Week(seed)
    rng = week.rng
    lent = [key for key, row in week.paintings.items() if row[6]]
    target = rng.choice(lent)
    known = week.paintings[target][5], week.paintings[target][6]
    names = rng.sample([name for name in week.names if name not in known], 4)
    first_editor, editor = rng.sample([name for name in STAFF if name != week.paintings[target][9]], 2)
    others = rng.sample([key for key in week.inventory if key != target], 8)
    week.add_routine(target)

    # The owner changes twice, just before and just after the change of the file.
    first = 4 * 86400 + rng.randint(10 * 3600, 16 * 3600)
    turn, second = first + 2, first + rng.randint(4, 8)
    extra = sorted(others[:rng.randint(3, 5)])
    half = rng.randint(1, len(extra) - 1)
    moment = second + rng.randint(2, 4)
    week.add(first, week.update([target], owner=names[0], lender=names[1], edited_by=first_editor))
    loans = rng.sample(range(1, 61), 3)
    week.add(second, week.update(extra[:half], room="Depot West", insured_value=250, edited_by=editor),
             (moment - second, week.update([target], owner=names[2], lender=names[3], edited_by=editor)),
             (moment - second + 2, f"UPDATE loans SET status = 'cancelled' WHERE id IN ({', '.join(map(str, loans))})"),
             (moment - second + 5, week.update(extra[half:], room="Depot East", insured_value=250, edited_by=editor)),
             (moment - second + 6, None))
    # Ordinary work right before and after, on other paintings
    week.add(first - rng.randint(20, 90), week.update(others[5:7], room="Cabinet", edited_by=first_editor))
    week.add(moment + rng.randint(15, 60), week.update([others[7]], insured_value=12500, edited_by=editor))
    # Later changes of the same row do not touch the owner.
    structure = 5 * 86400 + rng.randint(19 * 3600, 21 * 3600)
    week.add(first + 86400, week.update([target], room="Hall B", edited_by=rng.choice(STAFF)))
    week.add(6 * 86400 + rng.randint(9 * 3600, 17 * 3600), week.update([target], room="Gallery 2", edited_by=rng.choice(STAFF)))

    answers = {
        "previous": week.paintings[target][5],
        "interim": names[0],
        "time": f"{week.start + timedelta(seconds=moment):%Y-%m-%d %H:%M:%S}",
        "others": ", ".join(week.inventory[key] for key in extra),
        "editor": editor,
    }
    return week, turn, structure, {"number": week.inventory[target]}, answers


def script(seed):
    """Returns the SQL that creates the evidence."""
    week, turn, structure, _, _ = compose(seed)
    rows = lambda table: ",\n".join("(" + ", ".join(map(quote, row)) + ")" for row in table.values())  # noqa: E731
    lines = ["SET sql_log_bin = 0;", "CREATE DATABASE museum CHARACTER SET utf8mb4;", "USE museum;", SCHEMA,
             f"INSERT INTO artworks VALUES {rows(week.paintings)};", f"INSERT INTO loans VALUES {rows(week.loans)};",
             "ALTER TABLE climate AUTO_INCREMENT = 81345;", f"RESET MASTER TO {FIRST_FILE};",
             "SET sql_log_bin = 1;", f"SET gtid_seq_no = {20000 + week.rng.randint(0, 40000)};"]
    turned = changed = False
    for second, _, steps in sorted(week.transactions, key=lambda entry: entry[:2]):
        if second >= turn and not turned:
            lines.append("FLUSH BINARY LOGS;")
            turned = True
        if second >= structure and not changed:
            lines.append(f"SET timestamp = {int(week.start.timestamp()) + structure}; {CHANGE_OF_STRUCTURE};")
            changed = True
        begin = int(week.start.timestamp()) + second
        lines.append(f"SET timestamp = {begin}; BEGIN;")
        for offset, text in steps:
            lines.append(f"SET timestamp = {begin + offset};" + (f" {text};" if text else ""))
        lines.append("COMMIT;")
    return "\n".join(lines + ["FLUSH BINARY LOGS;"])


def fix_clock(data, latest=None):
    """Gives events about the file itself the time of the event before. Returns (data, time of the last event)."""
    events, position, result = [], 4, bytearray(data)
    while position < len(data):
        stamp, kind, _, size = struct.unpack_from("<IBII", data, position)
        events.append([position, size, kind, stamp])
        position += size
    real = [event[3] for event in events if event[2] not in (STOP, ROTATE, FORMAT, CHECKPOINT, GTID_LIST)]
    latest = latest or real[0] - 1
    for position, size, kind, stamp in events:
        if kind in (STOP, ROTATE, FORMAT, CHECKPOINT, GTID_LIST):
            struct.pack_into("<I", result, position, latest)
            if kind == FORMAT and any(result[position + 71:position + 75]):
                struct.pack_into("<I", result, position + 71, latest)
            struct.pack_into("<I", result, position + size - 4, zlib.crc32(result[position:position + size - 4]))
        else:
            latest = stamp
    return bytes(result), latest


def run(*command, text=""):
    """Returns the output of a command, and shows its messages if it fails."""
    result = subprocess.run(command, input=text.encode(), capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"{command[0]}: {result.stderr.decode(errors='replace')}")
    return result.stdout


def record(seed):
    """Runs a server with the changes of the week and returns its files."""
    with tempfile.TemporaryDirectory(prefix="museum-") as folder:
        data, socket = f"{folder}/data", f"{folder}/server.sock"
        shutil.copytree(EMPTY_SERVER, data)
        with open(f"{folder}/server.log", "w") as log:
            server = subprocess.Popen(
                ["mariadbd", "--no-defaults", f"--datadir={data}", f"--socket={socket}", "--skip-networking", f"--tmpdir={folder}",
                 f"--pid-file={folder}/pid", f"--log-bin={data}/museum-bin", "--binlog-format=ROW", "--binlog-annotate-row-events=OFF",
                 "--server-id=3", "--performance-schema=OFF", "--character-set-server=utf8mb4",
                 "--innodb-log-file-size=8M", "--innodb-buffer-pool-size=16M", "--innodb-use-native-aio=OFF",
                 "--innodb-flush-log-at-trx-commit=0"],
                stdout=log, stderr=log)
        try:
            client = ["--no-defaults", f"--socket={socket}", "--user=root"]
            while subprocess.run(["mariadb-admin", *client, "ping"], capture_output=True).returncode != 0:
                if server.poll() is not None:
                    raise RuntimeError("mariadbd: " + Path(folder, "server.log").read_text()[-2000:])
                time.sleep(0.1)
            run("mariadb", *client, text=script(seed))
            schema = run("mariadb-dump", *client, "--no-data", "--skip-dump-date", "museum")
        finally:
            server.terminate()
            server.wait(timeout=30)
        files, latest = {"museum-schema.sql": schema}, None
        for number in (FIRST_FILE, FIRST_FILE + 1):
            name = f"museum-bin.{number:06}"
            files[name], latest = fix_clock(Path(data, name).read_bytes(), latest)
    return files


def create(seed):
    """Returns (files, answers)."""
    for attempt in range(3):
        try:
            return record(seed), compose(seed)[4]
        except (RuntimeError, OSError):
            # On a very busy computer, the temporary server sometimes stops too early.
            if attempt == 2:
                raise


def subject(seed):
    """The painting that the questions are about."""
    return compose(seed)[3]
