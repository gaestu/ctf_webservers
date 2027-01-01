"""Creates the data of the three databases and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import random
from datetime import date, datetime, timedelta, timezone

ESTATES = ["Bodega", "Castello", "Domaine", "Quinta", "Tenuta", "Weingut"]
NAMES = ["Almorin", "Berlok", "Cadressa", "Dunvarel", "Estimor", "Falbrun", "Gorlane", "Hestrava", "Ilmenor",
         "Jorvento", "Kaltrona", "Lumbrise", "Morvanel", "Nestrello", "Ostrelin", "Pelvaro", "Quendras",
         "Rovinello", "Selvarin", "Tormelle", "Ulvento", "Vandresse", "Wolkrain", "Zermolin"]
WINES = ["Blackbird", "Blanc de Noirs", "Chapel Hill", "Evening Bell", "Grande Cuvee", "Late Harvest", "Long Barrel",
         "Morning Fog", "North Slope", "Old Vines", "Red Letter", "Reserva", "River Terrace", "Silver Birch",
         "Stone Garden", "Winter Gate"]
VINTAGES = range(2006, 2024)
GRAPES = ["Riesling", "Pinot Noir", "Syrah", "Merlot", "Chardonnay", "Silvaner", "Tempranillo", "Sangiovese"]
PEOPLE = ["Agnes Holm", "Bruno Keller", "Clara Weiss", "David Lorenz", "Edda Brandt", "Felix Arnold", "Greta Sommer",
          "Hugo Lindner", "Irma Vogt", "Jakob Reuter", "Karla Stein", "Leo Winkler", "Marta Busch", "Nils Hansen",
          "Olga Petersen", "Paul Richter", "Rosa Engel", "Simon Falk", "Tilda Krause", "Viktor Maurer"]
TOWNS = ["Altenfurt", "Brunnstedt", "Eichwalde", "Grünthal", "Lindenau", "Moorhausen", "Seeburg", "Talheim"]

SCHEMAS = ["annex", "attic", "barn", "depot", "loft", "pantry", "shed", "vault"]
CONTAINERS = ["baskets", "boxes", "chests", "crates", "pallets"]
GOODS = ["brass funnels", "cork stoppers", "glass decanters", "gift ribbons", "linen napkins", "oak coasters",
         "port glasses", "tasting spoons", "wax seals", "wicker carriers"]

# Tables of the same shape, so that only the rights tell them apart.
EXTRAS = ["bonuses", "complaints", "contracts", "discounts", "invoices", "margins", "repairs", "wages"]
KEYS = ["basket:held", "cache:prices", "code:door", "label:draft", "lock:inventory", "offer:week", "session:till",
        "ticket:tasting", "voucher:spring"]
TYPES = ["string", "list", "set", "zset", "hash"]


def choose_stock(rng):
    """Returns the three cellars as {(winery, wine, vintage): bottles} and the wine that all of them have."""
    pairs = [(f"{estate} {name}", wine) for estate, name in
             rng.sample([(estate, name) for estate in ESTATES for name in NAMES], 44) for wine in WINES]
    rng.shuffle(pairs)
    cellars = [{}, {}, {}]

    def add(cellar, pair, vintage, bottles=None):
        cellars[cellar][(*pair, vintage)] = rng.randint(1, 48) if bottles is None else bottles

    bottle = (*pairs.pop(), rng.choice(VINTAGES))
    for cellar in range(3):
        add(cellar, bottle[:2], bottle[2])
    # Listed everywhere, but sold out in one cellar.
    for index in range(rng.randint(12, 18)):
        pair, vintage = pairs.pop(), rng.choice(VINTAGES)
        for cellar in range(3):
            add(cellar, pair, vintage, 0 if cellar == index % 3 else None)
    # In stock everywhere, but not of the same year.
    for _ in range(rng.randint(8, 14)):
        pair, vintages = pairs.pop(), rng.sample(VINTAGES, 2)
        vintages.append(rng.choice(vintages))
        for cellar, vintage in enumerate(rng.sample(vintages, 3)):
            add(cellar, pair, vintage)
    for left, right in ((0, 1), (0, 2), (1, 2)):
        for _ in range(rng.randint(35, 50)):
            pair, vintage = pairs.pop(), rng.choice(VINTAGES)
            add(left, pair, vintage)
            add(right, pair, vintage)
    for cellar in range(3):
        for _ in range(rng.randint(110, 140)):
            add(cellar, pairs.pop(), rng.choice(VINTAGES), 0 if rng.random() < 0.15 else None)
    for index, cellar in enumerate(cellars):
        wines = list(cellar.items())
        rng.shuffle(wines)
        cellars[index] = dict(wines)
    return cellars, bottle


def split(rng, number, parts):
    """Splits a number of bottles into some positive parts."""
    cuts = sorted(rng.sample(range(1, number), min(parts, number) - 1)) if number > 1 else []
    return [end - start for start, end in zip([0, *cuts], [*cuts, number])]


def some_day(rng):
    return date(2025, 1, 1) + timedelta(days=rng.randrange(600))


def quote(value):
    return str(value) if isinstance(value, (int, float)) else "'" + str(value).replace("'", "''") + "'"


def insert(table, rows):
    lines = ",\n".join("  (" + ", ".join(map(quote, row)) + ")" for row in rows)
    return f"INSERT INTO {table} VALUES\n{lines};\n"


def write_postgres(rng, stock, schema, table, goods):
    """The northern cellar: wines and shelves in separate tables and several schemas."""
    wines, shelves = [], []
    for number, ((winery, wine, vintage), bottles) in enumerate(stock.items(), 1):
        wines.append((number, winery, wine, vintage, rng.choice(GRAPES)))
        parts = split(rng, bottles, rng.randint(1, 3)) if bottles else [0]
        shelves += [(shelf, number, part) for shelf, part in
                    zip(rng.sample([f"{row}{level}" for row in "ABCDEF" for level in range(1, 9)], len(parts)), parts)]
    rng.shuffle(shelves)
    customers = [(number, name, rng.choice(TOWNS)) for number, name in enumerate(rng.sample(PEOPLE, 16), 1)]
    orders = [(number, rng.randint(1, 16), rng.randint(1, len(wines)), rng.randint(1, 12), some_day(rng))
              for number in range(3001, 3001 + rng.randint(60, 90))]
    packed = [(number, goods, rng.randint(2, 60), some_day(rng)) for number in range(1, rng.randint(25, 45))]
    path = rng.sample(["cellar", "sales"], 2)
    return f"""CREATE SCHEMA cellar;
CREATE TABLE cellar.wines (wine_id integer PRIMARY KEY, winery text NOT NULL, name text NOT NULL,
  vintage smallint NOT NULL, grape text NOT NULL);
CREATE TABLE cellar.shelves (shelf char(2) NOT NULL, wine_id integer NOT NULL REFERENCES cellar.wines,
  bottles integer NOT NULL CHECK (bottles >= 0), PRIMARY KEY (shelf, wine_id));
CREATE SCHEMA sales;
CREATE TABLE sales.customers (customer_id integer PRIMARY KEY, name text NOT NULL, town text NOT NULL);
CREATE TABLE sales.orders (order_id integer PRIMARY KEY, customer_id integer NOT NULL REFERENCES sales.customers,
  wine_id integer NOT NULL REFERENCES cellar.wines, bottles integer NOT NULL, ordered_on date NOT NULL);
CREATE SCHEMA {schema};
CREATE TABLE {schema}.{table} (number integer PRIMARY KEY, contents text NOT NULL, pieces integer NOT NULL,
  packed_on date NOT NULL);
DROP SCHEMA public;
{insert("cellar.wines", wines)}{insert("cellar.shelves", shelves)}{insert("sales.customers", customers)}\
{insert("sales.orders", orders)}{insert(f"{schema}.{table}", packed)}
CREATE ROLE guest LOGIN CONNECTION LIMIT 40;
ALTER ROLE guest SET search_path = {", ".join(path)};
GRANT USAGE ON SCHEMA cellar, sales, {schema} TO guest;
GRANT SELECT ON ALL TABLES IN SCHEMA cellar, sales, {schema} TO guest;
"""


def write_mariadb(rng, stock, extras):
    """The harbour cellar: the stock is the sum of all movements."""
    articles, movements = [], []
    numbers = rng.sample(range(10000, 99999), len(stock))
    for number, ((winery, wine, vintage), bottles) in zip(numbers, stock.items()):
        articles.append((f"W{number}", winery.upper(), wine, vintage))
        sold = split(rng, rng.randint(6, 30), rng.randint(1, 4))
        day = some_day(rng)
        movements.append((f"W{number}", day, bottles + sum(sold)))
        for part in sold:
            day += timedelta(days=rng.randint(1, 30))
            movements.append((f"W{number}", day, -part))
    movements.sort(key=lambda row: (row[1], -row[2], row[0]))
    movements = [(number, *row) for number, row in enumerate(movements, 1)]
    hidden, partial, *readable = extras
    text = """CREATE TABLE articles (article_no char(6) PRIMARY KEY, producer varchar(60) NOT NULL,
  label varchar(60) NOT NULL, vintage year NOT NULL);
CREATE TABLE movements (movement_id int PRIMARY KEY, article_no char(6) NOT NULL, moved_on date NOT NULL,
  quantity int NOT NULL, FOREIGN KEY (article_no) REFERENCES articles (article_no));
"""
    for table in sorted(extras):
        rows = [(number, rng.choice(PEOPLE), rng.randint(20, 900), some_day(rng))
                for number in range(1, rng.randint(15, 40))]
        text += (f"CREATE TABLE {table} (id int PRIMARY KEY, name varchar(60) NOT NULL, amount int NOT NULL, "
                 f"noted_on date NOT NULL);\n{insert(table, rows)}")
    text += insert("articles", articles) + insert("movements", movements)
    text += ("CREATE USER guest@'%' IDENTIFIED BY 'cellar' WITH MAX_USER_CONNECTIONS 40 MAX_STATEMENT_TIME 10;\n"
             f"GRANT REFERENCES ON {hidden} TO guest@'%';\n"
             f"GRANT SELECT (id, name, noted_on) ON {partial} TO guest@'%';\n")
    return text + "".join(f"GRANT SELECT ON {table} TO guest@'%';\n" for table in ["articles", "movements", *readable])


def slug(text):
    return text.lower().replace(" ", "-")


def write_redis(rng, stock, kinds, expiring):
    """The hill cellar: one sorted set per rack, with the number of bottles as the score."""
    lines = ["FLUSHALL"]
    racks = {f"rack:{number:02}": [] for number in range(1, 13)}
    for (winery, wine, vintage), bottles in stock.items():
        name = f"{slug(winery)}:{slug(wine)}:{vintage}"
        parts = split(rng, bottles, rng.randint(1, 2)) if bottles else [0]
        for rack, part in zip(rng.sample(list(racks), len(parts)), parts):
            racks[rack].append(f"{part} {name}")
    lines += [f"ZADD {rack} {' '.join(members)}" for rack, members in racks.items()]
    for number in rng.sample(range(100, 1000), 40):
        lines.append(f'HSET customer:{number} name "{rng.choice(PEOPLE)}" town "{rng.choice(TOWNS)}" '
                     f"orders {rng.randint(1, 40)}")
    moment = datetime(2026, 1, 1, 9, tzinfo=timezone.utc) + timedelta(days=rng.randrange(200))
    for _ in range(30):
        moment += timedelta(minutes=rng.randint(20, 2000))
        lines.append(f'XADD log:doors {int(moment.timestamp()) * 1000}-0 door {rng.choice(["yard", "stairs", "lift"])} '
                     f'person "{rng.choice(PEOPLE)}"')
    lines += ['SET opening:hours "Tue-Sat 10:00-18:00"', "INCRBY counter:visitors " + str(rng.randint(900, 9000))]
    for key, kind in kinds.items():
        names, numbers = rng.sample(PEOPLE, 3), rng.sample(range(10, 99), 3)
        lines.append({
            "string": f"SET {key} {rng.randrange(16 ** 8):08x}",
            "list": f"RPUSH {key} " + " ".join(f'"{name}"' for name in names),
            "set": f"SADD {key} " + " ".join(f'"{name}"' for name in names),
            "zset": f"ZADD {key} " + " ".join(f'{number} "{name}"' for name, number in zip(names, numbers)),
            "hash": f'HSET {key} person "{names[0]}" amount {numbers[0]} valid_until {some_day(rng)}',
        }[kind])
    # Renewed by the health check, see redis/check.sh.
    lines.append(f"EXPIRE {expiring} 90000")
    return "\n".join(lines) + "\n"


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"three-cellars:{seed}")
    (north, harbour, hill), bottle = choose_stock(rng)
    schema, table, goods = rng.choice(SCHEMAS), rng.choice(CONTAINERS), rng.choice(GOODS)
    extras = rng.sample(EXTRAS, 6)
    # Every type occurs, so neither the name nor the type of a key gives it away.
    kinds = dict(zip(rng.sample(KEYS, 7), rng.sample(TYPES + rng.sample(TYPES, 2), 7)))
    expiring = rng.choice(list(kinds))

    files = {
        "postgres.sql": write_postgres(rng, north, schema, table, goods),
        "mariadb.sql": write_mariadb(rng, harbour, extras),
        "redis.txt": write_redis(rng, hill, kinds, expiring),
    }
    answers = {"bottle": " ".join(map(str, bottle)), "schema": schema, "goods": goods, "table": extras[0],
               "key": expiring, "type": kinds[expiring]}
    return files, answers
