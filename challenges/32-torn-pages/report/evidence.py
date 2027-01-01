"""Plans the last years of an archive database and the matching answers from a seed.

The service "archive" runs the plan on a real PostgreSQL server. The same seed
always gives the same plan and answers.
"""
import hashlib
import json
import random
from decimal import Decimal
from functools import lru_cache

KINDS = {
    # kind: (three names, columns, one random row)
    "parcels": (("parcel_list", "parcel_register", "land_parcels"),
                "id integer PRIMARY KEY, built boolean, area double precision, owner text, lot smallint, taxed date",
                lambda r, i: (i, r.random() < 0.5, r.randint(100, 90000) / 4, person(r), r.randint(1, 900), day(r))),
    "maps": (("map_index", "map_catalogue", "old_maps"),
             "id integer PRIMARY KEY, scale bigint, sheet \"char\", title text, drawn date, folded boolean",
             lambda r, i: (i, r.randint(1, 200) * 500, r.choice("ABCDEF"), "Map of " + r.choice(PLACES), maybe(r, day(r)),
                           r.random() < 0.3)),
    "seals": (("seal_list", "seal_collection", "wax_seals"),
              "id integer PRIMARY KEY, diameter real, holder text, intact boolean, found timestamp with time zone",
              lambda r, i: (i, r.randint(40, 400) / 8, maybe(r, person(r)), r.random() < 0.7, day(r) + " 10:30:00+00")),
    "readers": (("reader_list", "reader_cards", "visitor_cards"),
                "id integer PRIMARY KEY, card bigint, name text, town text, born date, blocked boolean",
                lambda r, i: (i, r.randint(10 ** 9, 10 ** 11), person(r), maybe(r, r.choice(PLACES)), day(r), False)),
    "photos": (("photo_index", "photo_archive", "glass_plates"),
               "id integer PRIMARY KEY, width smallint, height smallint, subject text, taken date, negative boolean, note text",
               lambda r, i: (i, r.randint(6, 30), r.randint(6, 40), "View of " + r.choice(PLACES), maybe(r, day(r)),
                             r.random() < 0.5, maybe(r, " ".join(r.choices(WORDS, k=r.randint(4, 40)))))),
    "rooms": (("room_list", "room_plan", "store_rooms"),
              "id integer PRIMARY KEY, heated boolean, humidity numeric(5,2), name text, checked timestamp with time zone",
              lambda r, i: (i, r.random() < 0.5, Decimal(r.randint(3000, 6500)) / 100, f"Room {i}", day(r) + " 08:00:00+00")),
}
PLACES = ["Altenried", "Brückfeld", "Dornau", "Eschenbach", "Falkmühl", "Grünau", "Hohenwarth", "Kaltbrunn", "Lindwerder",
          "Mörsdorf", "Niederau", "Oberstein"]
FIRST = ["Anna", "Bernd", "Cäcilie", "Dietrich", "Elsbeth", "Franz", "Gerda", "Heinrich", "Ida", "Jörg", "Käthe", "Ludwig"]
LAST = ["Achterberg", "Böhm", "Claasen", "Drexler", "Engel", "Fürst", "Gruber", "Hölzl", "Immler", "Jäger", "Krüger", "Lößl"]
WORDS = """acre agreement alder apple assembly baker barley barrel beam bell bread brewer bridge brook bushel candle carpenter
cart cellar chapel charter church clerk cloth coin copper council courtyard cousin dike ditch door duty dyer elder farm ferry
field fine fisher flax flood forest fountain furnace garden gate glazier grain granary guild hammer harvest hay hearth hedge
herring hill honey horse iron judge key ladder lamp lease letter lime linen lock market mason meadow measure mill miller
mortar neighbour oak oath orchard oven paper parish pasture path pear pier pledge plough pound quarry rain rent road roof rope
rye salt sand saw seal seed sheep silver slate smith spring square stable stone straw street tailor tax thatch tile timber
tithe toll tower town treaty vault village vineyard wages wagon wall warden watch wax weaver well wheat wheel widow wine winter
witness wood wool yard Bürgermeister Straße Mühle Gemäuer Schöffe Zöllner Gäßchen""".split()


def person(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def day(rng):
    return f"{rng.randint(1920, 2024)}-{rng.randint(1, 12):02}-{rng.randint(1, 28):02}"


def maybe(rng, value):
    return value if rng.random() < 0.7 else None


def shelf(rng):
    return f"{rng.choice('ABCDEFGH')}{rng.randint(1, 30)}-{rng.randint(100, 999)}"


def money(rng, low, high):
    return Decimal(rng.randint(low * 20, high * 20) * 5) / 100 + Decimal("0.00")


def different(count, draw):
    """Draws values until there are enough. The order of a set would change with each start of Python."""
    values = []
    while len(values) < count:
        value = draw()
        if value not in values:
            values.append(value)
    return values


def quote(value):
    if value is None:
        return "NULL"
    if isinstance(value, (bool, int, float, Decimal)):
        return str(value)
    return "'" + value.replace("'", "''") + "'"


def insert(table, rows, columns=""):
    rows = ",\n".join("(" + ", ".join(map(quote, row)) + ")" for row in rows)
    return f"INSERT INTO {table} {columns} VALUES\n{rows}"


def ids(numbers):
    return "id IN (" + ", ".join(map(str, numbers)) + ")"


def document(rng, size):
    """A long text in paragraphs."""
    parts, length = [], 0
    while length < size:
        sentences = []
        for _ in range(rng.randint(2, 6)):
            words = rng.choices(WORDS, k=rng.randint(6, 18))
            words.insert(rng.randint(1, 5), str(rng.randint(2, 1890)))
            sentences.append(" ".join(words).capitalize() + ".")
        parts.append(" ".join(sentences))
        length += len(parts[-1]) + 1
    return "\n".join(parts)


class Plan:
    """Steps are (session, SQL). They run one after the other, but a session can keep its transaction open."""

    def __init__(self, seed):
        self.rng = random.Random(f"torn-pages:{seed}")
        self.setup, self.stories = [], []
        self.answers, self.subject = {}, {}

    def other_tables(self):
        rng = self.rng
        kinds = rng.sample(list(KINDS), len(KINDS))
        names = {kind: rng.sample(KINDS[kind][0], 3) for kind in kinds}
        for kind in kinds:
            _, columns, row = KINDS[kind]
            first = names[kind][0]
            self.setup.append(f"CREATE TABLE {first} ({columns})")
            self.setup.append(insert(first, [row(rng, number) for number in range(1, rng.randint(60, 260))]))
        asked, heir = kinds[:2]
        for kind in rng.sample(kinds, 4) + [asked]:
            # A new file, whose number is no longer the OID of the table.
            self.setup.append(f"VACUUM FULL {names[kind][0]}")
        for kind in kinds:
            first, second, third = names[kind]
            story = [("a", f"ALTER TABLE {first} RENAME TO {second}")]
            if kind == asked:
                # Another table takes over the old name.
                story += [("b", f"ALTER TABLE {names[heir][0]} RENAME TO {first}")]
            if kind == heir:
                continue
            story.append(("a", f"BEGIN; ALTER TABLE {second} RENAME TO {third}; ROLLBACK"))
            self.stories.append(story)
        self.answers["table"] = names[asked][1]
        self.subject["table"] = names[asked][1]

    def holdings(self):
        """Two columns look the same, and "shelf" was dropped and added again."""
        rng = self.rng
        self.setup.append("CREATE TABLE holdings (id integer PRIMARY KEY, sealed boolean, shelf text, title text, "
                          "pages smallint, received timestamp with time zone, former_shelf text, note text)")
        count = rng.randint(240, 330)
        rows = [(number, rng.random() < 0.2, shelf(rng), " ".join(rng.choices(WORDS, k=3)).capitalize(),
                 maybe(rng, rng.randint(1, 900)), day(rng) + " 12:00:00+00", maybe(rng, shelf(rng)),
                 maybe(rng, " ".join(rng.choices(WORDS, k=rng.randint(3, 35))))) for number in range(1, count)]
        self.setup.append(insert("holdings", rows))
        asked, *others = rng.sample(range(1, count), 26)
        one, two, three, four = different(4, lambda: shelf(rng))
        update = "UPDATE holdings SET shelf = '{}', former_shelf = '{}' WHERE id = {}"
        story = [("a", "ALTER TABLE holdings DROP COLUMN shelf"), ("a", "ALTER TABLE holdings ADD COLUMN shelf text")]
        story += [("a", update.format(shelf(rng), shelf(rng), number)) for number in others[:12]]
        story += [("a", update.format(one, shelf(rng), asked)),
                  # Session b has the lower transaction ID, but its change is the later one.
                  ("b", "BEGIN; SELECT pg_current_xact_id()"),
                  ("a", update.format(two, shelf(rng), asked)),
                  ("a", update.format(shelf(rng), shelf(rng), others[12])),
                  ("b", update.format(three, shelf(rng), asked) + "; COMMIT"),
                  ("a", f"BEGIN; {update.format(four, shelf(rng), asked)}; ROLLBACK")]
        for number in others[13:]:
            change = update.format(shelf(rng), shelf(rng), number)
            story.append(("a", change if rng.random() < 0.6 else f"BEGIN; {change}; ROLLBACK"))
        self.stories.append(story)
        self.answers["shelf"] = two
        self.subject["holding"] = asked

    def payments(self):
        rng = self.rng
        # A unique index would compare new versions with those that were rolled back, and mark them.
        self.setup.append("CREATE TABLE payments (id integer NOT NULL, settled boolean, receipt bigint, payer text, "
                          "amount numeric(10,2), booked date, remark text, method \"char\")")
        count = rng.randint(260, 380)
        self.setup.append(insert("payments", [
            (number, rng.random() < 0.8, rng.randint(10 ** 10, 10 ** 12), person(rng), money(rng, 2, 4000), day(rng),
             maybe(rng, " ".join(rng.choices(WORDS, k=rng.randint(2, 30)))), rng.choice("CBT"))
            for number in range(1, count)]))
        self.setup.append("CREATE INDEX payments_id ON payments (id)")
        asked, *others = rng.sample(range(1, count), 30)
        undone, final, early = different(3, lambda: money(rng, 20, 4000))
        update = "UPDATE payments SET amount = {} WHERE id = {}"
        story = []
        for number in others:
            change = update.format(money(rng, 2, 4000), number)
            story.append(("a", rng.choice([change, change, f"BEGIN; {change}; ROLLBACK",
                                           f"BEGIN; SELECT id FROM payments WHERE id = {number} FOR UPDATE; COMMIT"])))
        # The row is addressed by its position, so that nobody looks at the version that was rolled back. Otherwise
        # the server would note the result of the transaction in the row.
        position = len(story) // 2
        story[position:position] = [
            ("a", update.format(early, asked)),
            ("a", f"SELECT ctid AS place FROM payments WHERE id = {asked} \\gset\n"
                  f"BEGIN; {update.format(undone, asked)}; ROLLBACK"),
            ("a", f"UPDATE payments SET amount = {final}, settled = true WHERE ctid = :'place'")]
        self.stories.append(story)
        self.answers["amount"] = str(undone)
        self.subject["payment"] = asked

    def documents(self):
        rng = self.rng
        self.setup.append("CREATE TABLE documents (id integer PRIMARY KEY, kind \"char\", title text, pages smallint, "
                          "summary text, body text, added timestamp with time zone)")
        self.setup.append("ALTER TABLE documents ALTER COLUMN summary SET STORAGE EXTERNAL")
        count = rng.randint(14, 20)

        def row(number, size):
            return (number, rng.choice("LCD"), " ".join(rng.choices(WORDS, k=4)).capitalize(), rng.randint(1, 90),
                    maybe(rng, document(rng, rng.choice((90, 400, 5000)))), document(rng, size), day(rng) + " 09:00:00+00")

        sizes = [rng.choice((60, 900, 3000, 9000, 24000)) for _ in range(count)]
        self.setup.append(insert("documents", [row(number + 1, size) for number, size in enumerate(sizes)]))
        # Deleted documents leave gaps in the files.
        self.setup.append(f"DELETE FROM documents WHERE {ids(rng.sample(range(1, count), 5))}")
        self.setup.append("VACUUM documents")
        asked = count + rng.randint(1, 30)
        first = document(rng, rng.randint(42000, 64000)).split("\n")
        second, third = list(first), list(first)
        for text in (second, third):
            for _ in range(rng.randint(3, 6)):
                text[rng.randrange(2, len(text))] = document(rng, 200).replace("\n", " ")
        first, second, third = ("\n".join(text) for text in (first, second, third))
        new = list(row(asked, 100))
        new[5] = first
        self.stories.append([
            ("a", insert("documents", [new])),
            ("a", insert("documents", [row(asked + 1, 12000)])),
            ("a", f"UPDATE documents SET body = {quote(second)} WHERE id = {asked}"),
            ("a", f"BEGIN; {insert('documents', [row(asked + 2, 9000)])}; ROLLBACK"),
            ("a", f"UPDATE documents SET pages = {rng.randint(91, 400)} WHERE id = {asked}"),
            ("a", f"BEGIN; UPDATE documents SET body = {quote(third)}, pages = {rng.randint(401, 900)} "
                  f"WHERE id = {asked}; ROLLBACK")])
        self.answers["digest"] = hashlib.sha256(second.encode()).hexdigest()
        self.subject["document"] = asked

    def loans(self):
        """Many ways to change rows. The column "fee" was added later, so old rows do not contain it."""
        rng = self.rng
        self.setup.append("CREATE TABLE loans (id integer PRIMARY KEY, urgent boolean, reader bigint, item text, lent date, "
                          "returned date, renewals smallint)")
        columns = "(id, urgent, reader, item, lent, returned, renewals{})"

        def row(number, *more):
            return (number, rng.random() < 0.1, rng.randint(1, 10 ** 10), " ".join(rng.choices(WORDS, k=rng.randint(2, 9))),
                    day(rng), maybe(rng, day(rng)), maybe(rng, rng.randint(0, 5)), *more)

        old, late = rng.randint(170, 240), rng.randint(40, 80)
        self.setup.append(insert("loans", [row(number) for number in range(1, old)]))
        self.setup.append("VACUUM (FREEZE) loans")
        self.setup.append(insert("loans", [row(number) for number in range(old, old + late)]))
        default = Decimal(rng.randint(3, 19)) / 4 + Decimal("0.00")
        later = default + rng.choice((Decimal("0.75"), Decimal("1.25")))
        fees, following, story = dict.fromkeys(range(1, old + late), default), old + late, []
        fresh = rng.sample(list(fees), len(fees))

        def take(low, high):
            """Each existing row takes part in one change only, apart from the locks."""
            return [fresh.pop() for _ in range(rng.randint(low, high))]

        def numbers(low, high):
            nonlocal following
            start, following = following, following + rng.randint(low, high)
            return range(start, following)

        def delete(chosen):
            for number in chosen:
                del fees[number]
            return f"DELETE FROM loans WHERE {ids(chosen)}"

        # Before the column was added
        # Fewer rows are added than deleted by transactions that were rolled back. With equal numbers, two mistakes
        # would cancel each other out.
        kept, lost, nested = numbers(9, 16), numbers(5, 9), numbers(3, 6)
        released, gone = numbers(3, 7), take(8, 15)
        shared = take(5, 8)
        story += [
            ("a", insert("loans", [row(number) for number in kept])),
            ("a", f"BEGIN; {insert('loans', [row(number) for number in lost])}; ROLLBACK"),
            ("a", delete(gone)),
            ("a", f"BEGIN; DELETE FROM loans WHERE {ids(take(10, 15))}; ROLLBACK"),
            ("a", f"BEGIN; SELECT id FROM loans WHERE {ids(take(8, 12))} FOR UPDATE; COMMIT"),
            ("a", f"BEGIN; SELECT id FROM loans WHERE {ids(shared)} FOR SHARE"),
            ("b", f"BEGIN; SELECT id FROM loans WHERE {ids(shared)} FOR SHARE; COMMIT"),
            ("a", "COMMIT"),
            ("a", f"BEGIN; SAVEPOINT one; {insert('loans', [row(number) for number in nested])}; "
                  f"DELETE FROM loans WHERE {ids(take(4, 7))}; ROLLBACK TO SAVEPOINT one; SAVEPOINT two; "
                  f"{insert('loans', [row(number) for number in released])}; RELEASE SAVEPOINT two; COMMIT"),
            ("a", f"UPDATE loans SET renewals = {rng.randint(6, 9)} WHERE {ids(take(7, 14))}"),
        ]
        fees.update(dict.fromkeys([*kept, *released], default))
        # The column and a new default, which only counts for new rows
        story += [("a", f"ALTER TABLE loans ADD COLUMN fee numeric(6,2) NOT NULL DEFAULT {default}"),
                  ("a", f"ALTER TABLE loans ALTER COLUMN fee SET DEFAULT {later}")]
        plain, priced, undone = numbers(6, 12), numbers(9, 15), numbers(3, 6)
        prices = {number: money(rng, 1, 90) for number in priced}
        changed = {number: money(rng, 1, 60) for number in take(9, 14)}
        gone = take(4, 8) + rng.sample(list(kept), 2)
        story += [
            ("a", insert("loans", [row(number) for number in plain], columns.format(""))),
            ("a", insert("loans", [row(number, prices[number]) for number in priced], columns.format(", fee"))),
            ("a", f"BEGIN; {insert('loans', [row(number, money(rng, 1, 90)) for number in undone], columns.format(', fee'))}; "
                  "ROLLBACK"),
            *(("a", f"UPDATE loans SET fee = {fee} WHERE id = {number}") for number, fee in changed.items()),
            ("a", f"BEGIN; UPDATE loans SET fee = {money(rng, 1, 60)} WHERE {ids(take(6, 11))}; ROLLBACK"),
            ("a", f"UPDATE loans SET returned = '2025-01-07' WHERE {ids(take(7, 12))}"),
            ("a", delete(gone)),
        ]
        fees.update(dict.fromkeys(plain, later))
        fees.update(prices)
        fees.update(changed)
        self.stories.append(story)
        self.answers["rows"] = str(len(fees))
        self.answers["fees"] = str(sum(fees.values()))

    def steps(self):
        """Mixes the stories. Nothing gets in between while a transaction stays open."""
        mixed, waiting = [], [list(story) for story in self.stories]
        busy, story = set(), None
        while waiting:
            if not busy:
                story = self.rng.choice(waiting)
            session, text = story.pop(0)
            mixed.append((session, text))
            if text.endswith(("COMMIT", "ROLLBACK")):
                busy.discard(session)
            elif text.startswith("BEGIN"):
                busy.add(session)
            waiting = [story for story in waiting if story]
        assert not busy
        return mixed


@lru_cache(maxsize=1)
def compose(seed):
    plan = Plan(seed)
    rng = plan.rng
    tables = [plan.other_tables, plan.holdings, plan.payments, plan.documents, plan.loans]
    rng.shuffle(tables)
    for table in tables:
        # Objects that no longer exist, so that the file numbers differ
        plan.setup += [f"CREATE TABLE old_{index} (id integer); DROP TABLE old_{index}" for index in range(rng.randint(1, 9))]
        table()
    order = ("table", "shelf", "amount", "digest", "rows", "fees")
    answers = {key: plan.answers[key] for key in order}
    content = {"next_xid": rng.randint(2, 40) * 1048576 + rng.randint(5000, 900000), "setup": plan.setup,
               "steps": plan.steps(), "subject": plan.subject, "answers": answers}
    return content, answers


def create(seed):
    """Returns (files, answers)."""
    content, answers = compose(seed)
    return {"plan.json": json.dumps(content)}, answers


def subject(seed):
    """The records that the questions are about."""
    return compose(seed)[0]["subject"]
