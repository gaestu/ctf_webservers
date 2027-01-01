"""Creates a restaurant database, the slow query log of one evening and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import heapq
import random
from datetime import datetime, timedelta, timezone

FIRST = ["Agnes", "Bruno", "Clara", "David", "Edda", "Felix", "Greta", "Hugo", "Irma", "Jakob", "Karla", "Leo", "Marta",
         "Nils", "Olga", "Paul", "Rosa", "Simon", "Tilda", "Viktor"]
LAST = ["Arnold", "Brandt", "Busch", "Engel", "Falk", "Hansen", "Holm", "Keller", "Krause", "Lindner", "Lorenz",
        "Maurer", "Petersen", "Reuter", "Richter", "Sommer", "Stein", "Vogt", "Weiss", "Winkler"]
TOWNS = ["Altenfurt", "Brunnstedt", "Eichwalde", "Lindenau", "Moorhausen", "Seeburg", "Talheim"]
COURSES = ["starter", "soup", "main", "side", "dessert", "drink"]
ADJECTIVES = ["Baked", "Braised", "Chilled", "Creamy", "Crispy", "Grilled", "Pickled", "Roasted", "Smoked", "Spiced"]
FOODS = ["Beetroot", "Carrots", "Cauliflower", "Duck", "Leek", "Mushrooms", "Pears", "Pumpkin", "Salmon", "Trout"]
STATIONS = ["grill", "cold", "pastry", "stove"]
METHODS = ["cash", "card", "voucher"]
DAYS = 60

TABLES = {
    "dishes": "dish_id int PRIMARY KEY, name varchar(60) NOT NULL, course varchar(12) NOT NULL, price_cents int NOT NULL",
    "waiters": "waiter_id int PRIMARY KEY, name varchar(60) NOT NULL, hired_on date NOT NULL",
    "guests": "guest_id int PRIMARY KEY, name varchar(60) NOT NULL, phone varchar(24) NOT NULL, "
              "email varchar(80) NOT NULL, town varchar(40) NOT NULL",
    "reservations": "reservation_id int PRIMARY KEY, guest_id int NOT NULL, code varchar(12) NOT NULL, "
                    "starts_at datetime NOT NULL, party_size int NOT NULL",
    "orders": "order_id int PRIMARY KEY, table_no int NOT NULL, waiter_id int NOT NULL, status varchar(10) NOT NULL, "
              "opened_at datetime NOT NULL, closed_at datetime NULL",
    "order_lines": "line_id int PRIMARY KEY, order_id int NOT NULL, dish_id int NOT NULL, quantity int NOT NULL, "
                   "remark varchar(40) NOT NULL",
    "tickets": "ticket_id int PRIMARY KEY, order_id int NOT NULL, station varchar(10) NOT NULL, "
               "state varchar(10) NOT NULL, printed_at datetime NOT NULL",
    "payments": "payment_id int PRIMARY KEY, order_id int NOT NULL, receipt_no varchar(16) NOT NULL, "
                "method varchar(10) NOT NULL, amount_cents int NOT NULL, paid_at datetime NOT NULL",
}
INDEXES = [
    ("guests", "name"), ("guests", "phone"), ("guests", "email"), ("reservations", "guest_id"), ("reservations", "code"),
    ("reservations", "starts_at"), ("orders", "table_no"), ("orders", "waiter_id"), ("orders", "opened_at"),
    ("order_lines", "order_id"), ("order_lines", "dish_id"), ("tickets", "order_id"), ("tickets", "printed_at"),
    ("payments", "order_id"), ("payments", "receipt_no"), ("payments", "paid_at"),
]
INDEX_NAMES = ["idx_{table}_{column}", "ix_{column}_{table}", "{table}_{column}_idx", "{table}_by_{column}", "k_{table}_{column}"]

# One of these joins has lost the index on its second table: table, column, query.
JOINS = {
    "board": ("tickets", "order_id", "SELECT o.table_no, t.ticket_id, t.station, t.state, t.printed_at FROM orders o "
              "JOIN tickets t ON t.order_id = o.order_id WHERE o.table_no = {table_no} AND o.status = 'open' "
              "ORDER BY t.printed_at"),
    "bill": ("order_lines", "order_id", "SELECT o.table_no, l.line_id, l.dish_id, l.quantity, l.remark FROM orders o "
             "JOIN order_lines l ON l.order_id = o.order_id WHERE o.order_id = {order_id} ORDER BY l.line_id"),
    "till": ("payments", "order_id", "SELECT o.order_id, o.table_no, p.method, p.amount_cents FROM orders o "
             "LEFT JOIN payments p ON p.order_id = o.order_id WHERE o.waiter_id = {waiter_id} AND o.status = 'open' "
             "ORDER BY o.opened_at"),
    "visits": ("reservations", "guest_id", "SELECT g.name, r.code, r.starts_at, r.party_size FROM guests g "
               "JOIN reservations r ON r.guest_id = g.guest_id WHERE g.guest_id = {guest_id} "
               "ORDER BY r.starts_at DESC"),
}
# Rows that the filters below find.
FOUND = {"phone": (1, 1), "email": (1, 1), "code": (1, 1), "day": (120, 170), "receipt": (1, 1)}
# One of these filters wraps the indexed column in a function: table, column, function, slow form, fast form.
FILTERS = {
    "phone": ("guests", "phone", "REPLACE", "SELECT guest_id, UPPER(name) AS name, town FROM guests "
              "WHERE REPLACE(phone, ' ', '') = '{digits}' LIMIT 20",
              "SELECT guest_id, UPPER(name) AS name, town FROM guests WHERE phone = '{phone}' LIMIT 20"),
    "email": ("guests", "email", "LOWER", "SELECT guest_id, TRIM(name) AS name, phone FROM guests "
              "WHERE LOWER(email) = '{email}' LIMIT 20",
              "SELECT guest_id, TRIM(name) AS name, phone FROM guests WHERE email = '{email}' LIMIT 20"),
    "code": ("reservations", "code", "TRIM", "SELECT reservation_id, guest_id, DATE(starts_at) AS day, party_size "
             "FROM reservations WHERE TRIM(code) = '{code}'",
             "SELECT reservation_id, guest_id, DATE(starts_at) AS day, party_size FROM reservations WHERE code = '{code}'"),
    "day": ("orders", "opened_at", "DATE_FORMAT", "SELECT order_id, table_no, TIMEDIFF(closed_at, opened_at) AS stay "
            "FROM orders WHERE DATE_FORMAT(opened_at, '%Y-%m-%d') = '{day}' AND status = 'closed'",
            "SELECT order_id, table_no, TIMEDIFF(closed_at, opened_at) AS stay FROM orders "
            "WHERE opened_at >= '{day}' AND opened_at < '{day}' + INTERVAL 1 DAY AND status = 'closed'"),
    "receipt": ("payments", "receipt_no", "SUBSTRING_INDEX", "SELECT payment_id, ROUND(amount_cents / 100, 2) AS amount, "
                "paid_at FROM payments WHERE SUBSTRING_INDEX(receipt_no, '/', 1) = '{receipt}'",
                "SELECT payment_id, ROUND(amount_cents / 100, 2) AS amount, paid_at FROM payments "
                "WHERE receipt_no = '{receipt_no}'"),
}
MENU = "SELECT dish_id, name, price_cents FROM dishes WHERE course = '{course}' ORDER BY name"
CLOSE = "UPDATE orders SET status = 'closed', closed_at = '{now}' WHERE order_id = {order_id}"
ADD_LINE = ("INSERT INTO order_lines (line_id, order_id, dish_id, quantity, remark) "
            "VALUES ({new_line}, {order_id}, {dish_id}, {quantity}, '')")
REPORT = ("SELECT w.name, d.course, COUNT(DISTINCT o.order_id) AS orders, SUM(l.quantity * d.price_cents) AS cents "
          "FROM order_lines l JOIN orders o ON o.order_id = l.order_id JOIN dishes d ON d.dish_id = l.dish_id "
          "JOIN waiters w ON w.waiter_id = o.waiter_id WHERE o.opened_at >= '{month}' GROUP BY w.name, d.course "
          "ORDER BY cents DESC")


def create_rows(rng, evening):
    """Returns the rows of all tables, as they were at 22:00 on the evening."""
    people = [f"{first} {last}" for first in FIRST for last in LAST]
    start = evening - timedelta(days=DAYS)

    def moment():
        return start + timedelta(days=rng.randrange(DAYS + 1), minutes=rng.randint(-360, 270), seconds=rng.randrange(60))

    dishes = [(number, f"{adjective} {food}", rng.choice(COURSES), rng.randint(30, 320) * 10) for number, (adjective, food)
              in enumerate([(adjective, food) for adjective in ADJECTIVES for food in FOODS], 1)]
    waiters = [(number, name, (start - timedelta(days=rng.randint(30, 3000))).date())
               for number, name in enumerate(rng.sample(people, 24), 1)]
    guests = []
    for number in range(1, rng.randint(6000, 7000)):
        name = rng.choice(people)
        phone = f"0{rng.randint(20, 99)} {rng.randint(100, 999)} {rng.randint(1000, 9999)}"
        guests.append((number, name, phone, f"{name.replace(' ', '.').lower()}{number}@mail.example", rng.choice(TOWNS)))
    codes = rng.sample(range(0x10000, 0xFFFFF), 8000)
    reservations = [(number, rng.randint(1, len(guests)), f"R{codes[number]:X}", moment(), rng.randint(1, 10))
                    for number in range(1, rng.randint(7000, 7900))]

    orders, lines, tickets, payments = [], [], [], []
    for number, opened in enumerate(sorted(moment() for _ in range(rng.randint(9000, 10000))), 1):
        closed = opened + timedelta(minutes=rng.randint(25, 140))
        is_open = closed > evening + timedelta(hours=4)
        orders.append((number, rng.randint(1, 40), rng.randint(1, 24), "open" if is_open else "closed", opened,
                       None if is_open else closed))
        for _ in range(rng.choice([1, 1, 2, 2, 3])):
            lines.append((len(lines) + 1, number, rng.randint(1, 100), rng.randint(1, 4),
                          rng.choice(["", "", "", "no onions", "well done", "extra bread"])))
        if rng.random() < 0.8:
            tickets.append((len(tickets) + 1, number, rng.choice(STATIONS), "new" if is_open else "done",
                            opened + timedelta(minutes=rng.randint(1, 9))))
        if not is_open and rng.random() < 0.85:
            payments.append((len(payments) + 1, number, f"{20000 + len(payments)}/{rng.randint(1, 4)}", rng.choice(METHODS),
                             rng.randint(60, 2400) * 10, closed))
    return {"dishes": dishes, "waiters": waiters, "guests": guests, "reservations": reservations, "orders": orders,
            "order_lines": lines, "tickets": tickets, "payments": payments}


def quote(value):
    return "NULL" if value is None else str(value) if isinstance(value, int) else f"'{value}'"


def write_database(rows, indexes):
    text = []
    for table, columns in TABLES.items():
        text.append(f"CREATE TABLE {table} ({columns});\n")
        for start in range(0, len(rows[table]), 1000):
            values = ",\n".join("(" + ",".join(map(quote, row)) + ")" for row in rows[table][start:start + 1000])
            text.append(f"INSERT INTO {table} VALUES\n{values};\n")
    text += [f"CREATE INDEX {name} ON {table} ({column});\n" for (table, column), name in indexes.items()]
    text.append(f"ANALYZE TABLE {', '.join(TABLES)};\n")
    return "".join(text)


class Evening:
    """Collects queries and writes them in the format of the slow query log of MariaDB."""

    def __init__(self, rng, rows, begin):
        self.rng, self.rows, self.begin = rng, rows, begin
        self.new_line = len(rows["order_lines"])
        self.queries = []

    def values(self, second):
        """Values for the placeholders in a query, taken from the database."""
        rng, rows = self.rng, self.rows
        guest = rng.choice(rows["guests"])
        receipt = rng.choice(rows["payments"])[2]
        now = self.begin + timedelta(seconds=second)
        self.new_line += 1
        return {
            "table_no": rng.randint(1, 40), "waiter_id": rng.randint(1, 24), "guest_id": guest[0], "phone": guest[2],
            "order_id": len(rows["orders"]) - rng.randint(0, 400), "digits": guest[2].replace(" ", ""), "email": guest[3],
            "code": rng.choice(rows["reservations"])[2], "receipt_no": receipt, "receipt": receipt.split("/")[0],
            "day": f"{now - timedelta(days=rng.randint(1, DAYS - 2)):%Y-%m-%d}", "course": rng.choice(COURSES),
            "now": f"{now:%Y-%m-%d %H:%M:%S}", "new_line": self.new_line, "dish_id": rng.randint(1, 100),
            "quantity": rng.randint(1, 4), "month": f"{now:%Y-%m}-01",
        }

    def add(self, query, client, second, duration, examined, sent, changed=0):
        text = query
        for key, value in self.values(second).items():
            text = text.replace("{" + key + "}", str(value))
        self.queries.append((second, duration, client, text, examined, sent, changed))

    def write(self):
        # A connection runs one query at a time, so overlapping queries need several.
        lines, idle, busy, connection = [], {}, [], self.rng.randint(300, 900)
        for second, duration, client, text, examined, sent, changed in sorted(self.queries):
            while busy and busy[0][0] <= second:
                _, number, owner = heapq.heappop(busy)
                idle.setdefault(owner, []).append(number)
            if idle.get(client):
                number = idle[client].pop(self.rng.randrange(len(idle[client])))
            else:
                connection += self.rng.randint(1, 9)
                number = connection
            heapq.heappush(busy, (second + duration, number, client))
            lines.append((second + duration, number, second, duration, client, text, examined, sent, changed))

        out = ["mariadbd, Version: 11.8.10-MariaDB-ubu2404-log (mariadb.org binary distribution). started with:\n"
               "Tcp port: 3306  Unix socket: /run/mysqld/mysqld.sock\nTime\t\t    Id Command\tArgument\n"]
        last = None
        for end, number, second, duration, (user, address), text, examined, sent, changed in sorted(lines):
            ended, started = (self.begin + timedelta(seconds=int(value)) for value in (end, second))
            if ended != last:
                out.append(f"# Time: {ended:%y%m%d} {ended.hour:2}:{ended:%M:%S}\n")
            out.append(f"# User@Host: {user}[{user}] @  [{address}]\n"
                       f"# Thread_id: {number}  Schema: restaurant  QC_hit: No\n"
                       f"# Query_time: {duration:.6f}  Lock_time: {self.rng.uniform(0.00002, 0.0004):.6f}  "
                       f"Rows_sent: {sent}  Rows_examined: {examined}\n"
                       f"# Rows_affected: {changed}  Bytes_sent: {11 if changed else 180 + sent * self.rng.randint(38, 61)}\n"
                       + ("" if last else "use `restaurant`;\n")
                       + f"SET timestamp={int(started.timestamp())};\n{text};\n")
            last = ended
        return "".join(out)


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"slow-kitchen:{seed}")
    evening = datetime(2026, rng.randint(1, 12), rng.randint(1, 28), 18, tzinfo=timezone.utc)
    rows = create_rows(rng, evening.replace(tzinfo=None))
    join, condition = rng.choice(list(JOINS)), rng.choice(list(FILTERS))
    scanned, missing, _ = JOINS[join]
    table, column, function, *_ = FILTERS[condition]
    style = rng.choice(INDEX_NAMES)
    indexes = {index: style.format(table=index[0], column=index[1]) for index in INDEXES if index != (scanned, missing)}

    # The log covers 17:00 to 01:00. The load lasts for two to three hours.
    log = Evening(rng, rows, evening - timedelta(hours=1))
    begin = rng.uniform(2 * 3600, 3.5 * 3600)
    finish = begin + rng.uniform(2 * 3600, 2.8 * 3600)
    clients = [("orders", "10.30.0.11"), ("orders", "10.30.0.12"), ("kitchen", "10.30.0.21"), ("booking", "10.30.0.31")]

    def spread(count, low, high, query, examined, sent, *, changed=0, start=0.0, end=8 * 3600.0):
        """Adds queries that become slower while the server is under load."""
        for _ in range(count):
            second = rng.uniform(start, end)
            factor = rng.uniform(2, 3) if begin < second < finish else 1
            log.add(query, rng.choice(clients), second, rng.uniform(low, high) * factor, examined, sent() if sent else 0, changed)

    size = len(rows[scanned])
    log.add(JOINS[join][2], clients[2], begin, rng.uniform(1.5, 3), size + 1, 1)
    spread(rng.randint(430, 620), 0.8, 2.2, JOINS[join][2], size + rng.randint(1, 9), lambda: rng.randint(0, 4),
           start=begin + 1, end=finish)
    spread(rng.randint(150, 210), 0.9, 1.5, FILTERS[condition][3], len(rows[table]),
           lambda: rng.randint(*FOUND[condition]))
    for name, (_, _, query) in JOINS.items():
        if name != join:
            spread(rng.randint(60, 130), 0.1, 0.25, query, rng.randint(5, 400), lambda: rng.randint(0, 5))
    for name, (*_, query) in FILTERS.items():
        if name != condition:
            spread(rng.randint(30, 90), 0.1, 0.25, query, FOUND[name][1], lambda: rng.randint(*FOUND[name]))
    # The most frequent query is short, and the longest one is the report of the night.
    spread(rng.randint(900, 1100), 0.1, 0.13, MENU, 100, lambda: rng.randint(10, 24))
    spread(rng.randint(150, 250), 0.1, 0.2, CLOSE, 1, None, changed=1)
    spread(rng.randint(250, 400), 0.1, 0.16, ADD_LINE, 0, None, changed=1)
    log.add(REPORT, ("report", "10.30.0.40"), 6.5 * 3600.0 + rng.randint(0, 1) * 900 + rng.uniform(0, 2),
            rng.uniform(70, 140), 3 * len(rows["order_lines"]), 144)

    answers = {
        "entries": str(sum(query[3].startswith(JOINS[join][2].split("{")[0]) for query in log.queries)),
        "table": scanned,
        "index": indexes[table, column],
        "function": function,
        "time": f"{log.begin + timedelta(seconds=int(begin)):%H:%M:%S}",
    }
    return {"evidence/slow.log": log.write(), "data/restaurant.sql": write_database(rows, indexes)}, answers
