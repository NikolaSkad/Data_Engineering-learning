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

# kolone za log, bez opisa i cene
cols = [
    "Invoice",
    "StockCode",
    "Quantity",
    "InvoiceDate",
    "Customer ID",
    "Country",
]


def read_state():
    # prvo pokretanje
    if not STATE_PATH.exists():
        return datetime(2010, 12, 1, 8)
    text = STATE_PATH.read_text().strip()
    return datetime.strptime(text, "%Y-%m-%d %H")


def write_state(next_hour):
    # pamti sledeci sat
    STATE_PATH.write_text(next_hour.strftime("%Y-%m-%d %H"))


def load_countries():
    # za ime iz csv-a kod i pravo ime zemlje
    countries = {}
    with open(COUNTRIES_PATH, newline="") as f:
        for row in csv.DictReader(f):
            countries[row["csv_name"]] = row
    return countries


def text_to_number(text):
    # isti tekst uvek daje isti broj
    return int(hashlib.md5(text.encode()).hexdigest(), 16)


def get_region(customer, invoice):
    # bez kupca region ide po fakturi
    region = text_to_number(customer or invoice) % 6 + 1
    # oko 5% faktura je iz drugog regiona
    if text_to_number(invoice) % 100 < 5:
        region = region % 6 + 1
    return region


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


def write_log(rows, start, countries):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    # ime fajla npr 2010-12-01_08.log
    name = start.strftime("%Y-%m-%d_%H") + ".log"

    with open(LOGS_DIR / name, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for row in rows:
            # datum kao u zadatku
            date = datetime.strptime(row["InvoiceDate"], "%Y-%m-%d %H:%M:%S")
            row["InvoiceDate"] = date.strftime("%m/%d/%Y %H:%M")
            # kod zemlje i region, npr 1001-3
            region = get_region(row["Customer ID"], row["Invoice"])
            code = countries[row["Country"]]["code"]
            row["Country"] = f"{code}-{region}"
            writer.writerow([row[col] for col in cols])


def find_new_countries(day):
    # datum prve kupovine za svaku zemlju
    first_days = {}
    with open(CSV_PATH, newline="") as f:
        for row in csv.DictReader(f):
            date = datetime.strptime(row["InvoiceDate"], "%Y-%m-%d %H:%M:%S").date()
            if date > day:
                break
            if row["Country"] not in first_days:
                first_days[row["Country"]] = date
    return [name for name, first_day in first_days.items() if first_day == day]


def write_countries(names, day, countries):
    COUNTRIES_DIR.mkdir(parents=True, exist_ok=True)
    with open(COUNTRIES_DIR / f"{day}.txt", "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for name in names:
            country = countries[name]
            # bez imena nije prava zemlja
            if country["name"]:
                writer.writerow([country["code"], country["name"]])


def collect_products(day_start):
    # kupovine tog dana po sifri proizvoda
    by_code = {}
    for row in read_rows(day_start, day_start + timedelta(days=1)):
        by_code.setdefault(row["StockCode"], []).append(row)

    products = []
    for code, rows in by_code.items():
        # cena 0 samo ako nema druge
        rows = [row for row in rows if float(row["Price"]) > 0] or rows
        # najcesca cena
        price = Counter(row["Price"] for row in rows).most_common(1)[0][0]
        # prvi opis koji nije prazan
        description = next(
            (row["Description"] for row in rows if row["Description"]), ""
        )
        products.append([code, description, price, day_start.date()])
    return products


def write_products(products, day):
    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(PRODUCTS_DIR / f"{day}.txt", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(products)


def main():
    # --hours 24 za ceo dan
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=1)
    args = parser.parse_args()

    countries = load_countries()
    for _ in range(args.hours):
        start = read_state()
        day = start.date()
        # nove zemlje jednom dnevno
        if not (COUNTRIES_DIR / f"{day}.txt").exists():
            write_countries(find_new_countries(day), day, countries)
        # cene jednom dnevno
        if not (PRODUCTS_DIR / f"{day}.txt").exists():
            write_products(collect_products(start.replace(hour=0)), day)
        rows = read_rows(start, start + timedelta(hours=1))
        write_log(rows, start, countries)
        # sledeci sat, tek posle loga
        write_state(start + timedelta(hours=1))
        print(start, len(rows))


if __name__ == "__main__":
    main()
