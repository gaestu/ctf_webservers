"""Creates the documents of the collection and the matching answers from a seed.

The same seed always gives the same files and answers.
"""
import json
import random
from datetime import date, timedelta

SPECIES = {
    "Coleoptera": ["Carabus auratus", "Carabus coriaceus", "Carabus violaceus", "Cetonia aurata", "Lucanus cervus",
                   "Dorcus parallelipipedus", "Melolontha melolontha", "Melolontha hippocastani", "Cicindela campestris",
                   "Cicindela hybrida", "Rosalia alpina", "Cerambyx cerdo", "Cerambyx scopolii", "Oryctes nasicornis",
                   "Dytiscus marginalis", "Dytiscus latissimus", "Coccinella septempunctata", "Adalia bipunctata",
                   "Trichius fasciatus", "Chrysolina fastuosa", "Meloe proscarabaeus", "Meloe violaceus",
                   "Nicrophorus vespillo", "Nicrophorus humator"],
    "Lepidoptera": ["Papilio machaon", "Iphiclides podalirius", "Aglais io", "Aglais urticae", "Vanessa atalanta",
                    "Vanessa cardui", "Parnassius apollo", "Apatura iris", "Apatura ilia", "Gonepteryx rhamni",
                    "Anthocharis cardamines", "Saturnia pyri", "Saturnia pavonia", "Macroglossum stellatarum"],
    "Hymenoptera": ["Bombus terrestris", "Bombus lapidarius", "Bombus pascuorum", "Vespa crabro", "Vespula vulgaris",
                    "Xylocopa violacea", "Osmia bicornis", "Osmia cornuta", "Formica rufa", "Urocerus gigas"],
    "Odonata": ["Aeshna cyanea", "Aeshna grandis", "Anax imperator", "Libellula depressa", "Libellula quadrimaculata",
                "Calopteryx virgo", "Calopteryx splendens", "Sympetrum vulgatum"],
    "Diptera": ["Eristalis tenax", "Volucella zonaria", "Volucella bombylans", "Tipula maxima", "Tabanus bovinus",
                "Bombylius major"],
}
ORDER_OF = {name: order for order, names in SPECIES.items() for name in names}
ENGLISH = {"Coleoptera": "beetle", "Lepidoptera": "butterfly or moth", "Hymenoptera": "bee, wasp or ant",
           "Odonata": "dragonfly", "Diptera": "fly"}

# Some collectors share a first or a last name.
COLLECTORS = ["Ida Brandt", "Ada Brandt", "Ida Falk", "Hugo Falk", "Hugo Lindner", "Clara Lindner", "Clara Weiss",
              "Emil Weiss", "Emil Sommer", "Rosa Sommer", "Rosa Keller", "Jakob Keller"]
VOLUNTEERS = ["agnes", "bruno", "greta", "nils", "tilda"]
BORROWERS = ["Museum Lindenau", "School of Seeburg", "Talheim Academy", "Eichwalde Nature Club", "Moorhausen Museum"]
PLACES = ["Altenfurt", "Brunnstedt", "Eichwalde", "Lindenau", "Moorhausen", "Seeburg", "Talheim"]
MONTHS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
YEARS = range(1906, 1939)
ONE_OFF = ["bite_marks", "chewed_by", "dedication", "doodle", "dream", "nickname", "perfume", "poem", "recipe", "riddle",
           "rumour", "song", "weather", "wager"]


def subject(seed):
    """Returns the person and the year of the first question."""
    rng = random.Random(f"specimen-drawer:subject:{seed}")
    return rng.choice(COLLECTORS), rng.choice(YEARS)


def fill_drawers(rng):
    """Returns {drawer: [(species, volunteers), ...]} and the drawer with the most different species."""
    names = [f"{cabinet}-{number:02}" for cabinet in "ABCDEF" for number in range(1, 9)]
    variety, fullest, tidy, *others = rng.sample(names, len(names))
    everyone, mixed, simple = VOLUNTEERS, VOLUNTEERS[1:3] + VOLUNTEERS[4:], [VOLUNTEERS[0], VOLUNTEERS[3]]

    def fill(kinds, size, volunteers):
        species = rng.sample(list(ORDER_OF), kinds)
        chosen = species + rng.choices(species, k=size - kinds)
        return [(name, volunteers) for name in rng.sample(chosen, size)]

    most = rng.randint(34, 40)
    drawers = {drawer: fill(rng.randint(8, 26), rng.randint(30, 60), everyone) for drawer in others}
    drawers[variety] = fill(most, rng.randint(most + 6, 56), mixed)
    drawers[fullest] = fill(rng.randint(12, 20), rng.randint(75, 90), everyone)
    # Stands out for everyone who only knows the notation of one volunteer.
    drawers[tidy] = fill(rng.randint(27, 31), rng.randint(45, 60), simple)
    return {name: drawers[name] for name in names}, variety


def describe(rng, volunteer, species, people, day):
    """Writes a specimen in the way of one volunteer."""
    order, (genus, epithet) = ORDER_OF[species], species.split()
    place, person = rng.choice(PLACES), people[0]
    if volunteer == "agnes":
        return {"species": species, "order": order, "collector": person, "year": day.year, "place": place,
                "acquired": day.year + rng.randint(0, 6)}
    if volunteer == "bruno":
        return {"taxonomy": {"order": order, "genus": genus, "species": epithet},
                "collected": {"by": person, "on": {"$date": f"{day}T12:00:00Z"}, "at": place}}
    if volunteer == "greta":
        return {"name": species, "group": ENGLISH[order], "collectors": people,
                "date": f"{day.day}.{MONTHS[day.month - 1]}.{day.year}",
                "locality": {"town": place, "altitude_m": rng.randint(2, 90) * 10}}
    if volunteer == "nils":
        first, last = person.split()
        return {"species": species, "order": order, "collector": {"first": first, "last": last}, "year": str(day.year),
                "place": place}
    return {"scientific_name": [genus, epithet], "order": order.lower(), "finder": ", ".join(person.split()[::-1]),
            "when": {"year": day.year, "month": day.month, "day": day.day}, "where": place,
            "gift": {"from": rng.choice(COLLECTORS), "year": day.year + rng.randint(0, 6)}}


def add_extras(rng, document):
    """Adds optional fields, which every volunteer uses now and then."""
    if rng.random() < 0.45:
        document["condition"] = {"legs_missing": rng.randint(0, 3), "pin": rng.choice(["steel", "brass", "none"])}
        if rng.random() < 0.05:
            document["condition"]["repaired_by"] = rng.choice(VOLUNTEERS)
    if rng.random() < 0.4:
        document["label"] = {"ink": rng.choice(["black", "blue", "brown"]), "language": rng.choice(["de", "la", "fr"])}
        if rng.random() < 0.05:
            document["label"]["torn"] = True
    for name, value, chance in (("length_mm", rng.randint(6, 80), 0.2), ("sex", rng.choice("mf"), 0.2),
                                ("host_plant", rng.choice(["oak", "beech", "nettle", "willow"]), 0.04),
                                ("remarks", rng.choice(["faded", "left wing loose", "see notebook"]), 0.03),
                                ("doubtful", True, 0.015)):
        if rng.random() < chance:
            document[name] = value


def write(documents):
    return "".join(json.dumps(document) + "\n" for document in documents)


def create(seed):
    """Returns (files, answers)."""
    rng = random.Random(f"specimen-drawer:{seed}")
    person, year = subject(seed)
    drawers, variety = fill_drawers(rng)

    places = [(drawer, *entry) for drawer, entries in drawers.items() for entry in entries]
    numbers = sorted(rng.sample(range(1001, 1001 + len(places) + 700), len(places)))
    gaps = sorted(set(range(numbers[0], numbers[-1])) - set(numbers))
    rng.shuffle(places)
    beetles = [index for index, place in enumerate(places) if ORDER_OF[place[1]] == "Coleoptera"]
    planted = {index: VOLUNTEERS[turn % 5] for turn, index in enumerate(rng.sample(beetles, rng.randint(60, 90)))}

    specimens, contents, count = [], {drawer: [] for drawer in drawers}, 0
    for index, (number, (drawer, species, volunteers)) in enumerate(zip(numbers, places)):
        volunteer = planted.get(index)
        if volunteer not in volunteers:
            volunteer = rng.choice(volunteers)
        people = rng.sample(COLLECTORS, rng.choice([1, 1, 2, 3]) if volunteer == "greta" else 1)
        day = date(rng.choice(YEARS), 3, 1) + timedelta(days=rng.randrange(240))
        if index in planted:
            # Mostly the person and the year in question, otherwise only one of them.
            kind = rng.random()
            if kind < 0.85 and person not in people:
                people[rng.randrange(len(people))] = person
            if kind > 0.15:
                day = day.replace(year=year)
        document = {"_id": number, **describe(rng, volunteer, species, people, day)}
        add_extras(rng, document)
        document["entered_by"] = volunteer
        specimens.append(document)
        contents[drawer].append(number)
        count += ORDER_OF[species] == "Coleoptera" and person in people and day.year == year

    parts = [document[part] for document in specimens for part in ("condition", "label") if part in document]
    one_off = rng.choice(ONE_OFF)
    rng.choice(parts)[one_off] = rng.choice(["see notebook", "unknown", "yes", "as told by the finder"])

    cabinets = []
    for drawer, entries in contents.items():
        rng.shuffle(entries)
        cabinets.append({"_id": drawer, "cabinet": drawer[0], "contents": entries})
    loans, photos = [], []
    for number in range(1, rng.randint(60, 80)):
        sent = date(1950, 1, 1) + timedelta(days=rng.randrange(18000))
        chosen = rng.sample(numbers, rng.randint(2, 9))
        loans.append({"_id": f"L-{number:03}", "borrower": rng.choice(BORROWERS), "sent": {"$date": f"{sent}T12:00:00Z"},
                      "specimens": list(map(str, chosen)) if rng.random() < 0.4 else chosen})
    for number, specimen in enumerate(rng.sample(numbers, rng.randint(350, 450)), 1):
        photos.append({"_id": f"P-{number:04}", "file": f"scan_{rng.randint(100000, 999999)}.tif", "specimen": specimen})
    missing = rng.choice(gaps)
    if rng.random() < 0.5:
        broken = rng.choice(loans)
        position = rng.randrange(len(broken["specimens"]))
        broken["specimens"][position] = type(broken["specimens"][0])(missing)
    else:
        broken = rng.choice(photos)
        broken["specimen"] = missing

    files = {"specimens.json": write(specimens), "drawers.json": write(cabinets), "loans.json": write(loans),
             "photos.json": write(photos)}
    return files, {"count": str(count), "field": one_off, "drawer": variety, "document": broken["_id"]}
