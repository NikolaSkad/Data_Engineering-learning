import argparse
import csv
import hashlib
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# da radi iz bilo kog foldera
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
OUT_DIR = DATA_DIR / "out"

CSV_PATH = DATA_DIR / "online_retail_2010_2011.csv"
COUNTRIES_PATH = PROJECT_DIR / "generator" / "countries.csv"
LOGS_DIR = OUT_DIR / "logs"
COUNTRIES_DIR = OUT_DIR / "countries"
PRODUCTS_DIR = OUT_DIR / "products"
STATE_PATH = OUT_DIR / "state.txt"

# kolone koje idu u log
cols = [
    "Invoice",
    "StockCode",
    "Quantity",
    "InvoiceDate",
    "Customer ID",
    "Country",
]


# cita iz state.txt koji je sat na redu
def read_state():
    # ako nema state.txt, krece od pocetka
    if not STATE_PATH.exists():
        return datetime(2010, 12, 1, 8)
    text = STATE_PATH.read_text().strip()
    return datetime.strptime(text, "%Y-%m-%d %H")


# pise u state.txt koji je sat sledeci
def write_state(next_hour):
    STATE_PATH.write_text(next_hour.strftime("%Y-%m-%d %H"))


# cita countries.csv, da za ime zemlje nadje kod
def load_countries():
    countries = {}
    with open(COUNTRIES_PATH, newline="") as f:
        for row in csv.DictReader(f):
            countries[row["csv_name"]] = row
    return countries


# pravi broj od teksta, za isti tekst uvek isti broj
def text_to_number(text):
    return int(hashlib.md5(text.encode()).hexdigest(), 16)


# daje kupcu region od 1 do 6
def get_region(customer, invoice):
    # ako nema kupca, region ide po fakturi
    region = text_to_number(customer or invoice) % 6 + 1
    # oko 5% faktura ide u drugi region, npr poklon
    if text_to_number(invoice) % 100 < 5:
        region = region % 6 + 1
    return region


# vraca kupovine od start do end
def read_rows(start, end):
    rows = []
    with open(CSV_PATH, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            date = datetime.strptime(row["InvoiceDate"], "%Y-%m-%d %H:%M:%S")
            if date >= end:
                break
            if date >= start:
                rows.append(row)
    return rows


# pise kupovine u log za taj sat
def write_log(rows, start, countries):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    # ime fajla npr 2010-12-01_08.log
    name = start.strftime("%Y-%m-%d_%H") + ".log"

    with open(LOGS_DIR / name, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for row in rows:
            # datum u formatu iz zadatka
            date = datetime.strptime(row["InvoiceDate"], "%Y-%m-%d %H:%M:%S")
            row["InvoiceDate"] = date.strftime("%m/%d/%Y %H:%M")
            # kod zemlje i region, npr 1001-3
            region = get_region(row["Customer ID"], row["Invoice"])
            code = countries[row["Country"]]["code"]
            row["Country"] = f"{code}-{region}"
            writer.writerow([row[col] for col in cols])


# vraca zemlje koje tog dana prvi put kupuju
def find_new_countries(day):
    # pamti kad je koja zemlja prvi put kupila
    first_days = {}
    with open(CSV_PATH, newline="") as f:
        for row in csv.DictReader(f):
            date = datetime.strptime(row["InvoiceDate"], "%Y-%m-%d %H:%M:%S").date()
            if date > day:
                break
            if row["Country"] not in first_days:
                first_days[row["Country"]] = date
    return [name for name, first_day in first_days.items() if first_day == day]


# pise nove zemlje u fajl za taj dan
def write_countries(names, day, countries):
    COUNTRIES_DIR.mkdir(parents=True, exist_ok=True)
    with open(COUNTRIES_DIR / f"{day}.txt", "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for name in names:
            country = countries[name]
            # preskace ako nema ime, npr Unspecified
            if country["name"]:
                writer.writerow([country["code"], country["name"]])


# vraca proizvode kupljene tog dana, sa najcescom cenom
def collect_products(day_start):
    # skuplja kupovine po sifri proizvoda
    by_code = {}
    for row in read_rows(day_start, day_start + timedelta(days=1)):
        by_code.setdefault(row["StockCode"], []).append(row)

    products = []
    for code, rows in by_code.items():
        # izbacuje cenu 0, osim ako nema druge
        rows = [row for row in rows if float(row["Price"]) > 0] or rows
        # uzima najcescu cenu
        price = Counter(row["Price"] for row in rows).most_common(1)[0][0]
        # uzima prvi opis koji nije prazan
        description = next(
            (row["Description"] for row in rows if row["Description"]), ""
        )
        products.append([code, description, price, day_start.date()])
    return products


# pise proizvode i cene u fajl za taj dan
def write_products(products, day):
    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(PRODUCTS_DIR / f"{day}.txt", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(products)


# pise dnevne fajlove: nove zemlje i cene proizvoda
def run_day(day, countries):
    write_countries(find_new_countries(day), day, countries)
    write_products(collect_products(datetime(day.year, day.month, day.day)), day)


# pise log za jedan sat
def run_hour(start, countries):
    rows = read_rows(start, start + timedelta(hours=1))
    write_log(rows, start, countries)
    print(start, len(rows))


# nastavlja od sata iz state.txt, pa pamti sledeci
def run_from_state(countries):
    start = read_state()
    # dnevne fajlove pise jednom dnevno, ako ne postoje
    if not (PRODUCTS_DIR / f"{start.date()}.txt").exists():
        run_day(start.date(), countries)
    run_hour(start, countries)
    # pamti sledeci sat, da zna odakle nastavlja
    write_state(start + timedelta(hours=1))


# bez --start i --day nastavlja gde je stao, a airflow mu kaze tacan sat ili dan
def main():
    parser = argparse.ArgumentParser()
    # --hours 24 za ceo dan
    parser.add_argument("--hours", type=int, default=1)
    # --start "2010-12-01 08" pravi logove od tog sata
    parser.add_argument("--start")
    # --day 2010-12-01 pravi samo dnevne fajlove
    parser.add_argument("--day")
    args = parser.parse_args()

    countries = load_countries()
    if args.day:
        run_day(datetime.strptime(args.day, "%Y-%m-%d").date(), countries)
    elif args.start:
        start = datetime.strptime(args.start, "%Y-%m-%d %H")
        for i in range(args.hours):
            run_hour(start + timedelta(hours=i), countries)
    else:
        for _ in range(args.hours):
            run_from_state(countries)


if __name__ == "__main__":
    main()
