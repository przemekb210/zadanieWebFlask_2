from flask import Flask, render_template, request, redirect, url_for, flash
from datetime import datetime
import json
import os

app = Flask(__name__)
app.secret_key = "dev-secret"

# ======= pliki =======
DATA_DIR = "data"
BALANCE_FILE = os.path.join(DATA_DIR, "balance.json")
STOCK_FILE = os.path.join(DATA_DIR, "stock.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")

# ======= dane w pamięci =======
balance = 1000.0

# stock:
# {
#   "długopis": {"name": "Długopis", "qty": 50, "price": 2.5},
#   "zeszyt": {"name": "Zeszyt", "qty": 20, "price": 5.0}
# }
stock = {}

# history: lista słowników
# [{"ts": "...", "kind": "...", "message": "..."}]
history = []


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def key_name(name):
    return (name or "").strip().lower()


def to_float(s):
    s = (s or "").strip().replace(",", ".")
    return float(s)


def to_int(s):
    s = (s or "").strip()
    return int(s)


def add_history(kind, message):
    history.append({
        "ts": now_str(),
        "kind": kind,
        "message": message
    })


def load_all():
    global balance, stock, history

    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)

    # saldo
    if os.path.exists(BALANCE_FILE):
        try:
            with open(BALANCE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                balance = float(data.get("balance", 1000.0))
        except:
            balance = 1000.0

    # magazyn (NAPRAWA STAREGO FORMATU!)
    if os.path.exists(STOCK_FILE):
        try:
            with open(STOCK_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            new_stock = {}

            # Oczekujemy słownika
            if isinstance(data, dict):
                for k in data:
                    val = data[k]

                    # 1) jeśli stary format: "Długopis": 50
                    if isinstance(val, int):
                        kk = key_name(k)
                        new_stock[kk] = {"name": k, "qty": val, "price": 0.0}

                    # 2) jeśli format: "Długopis": {"qty": 10, "price": 2.5} (brak "name")
                    elif isinstance(val, dict):
                        # nazwa: albo val["name"], albo klucz k
                        name = val.get("name", k)
                        qty = int(val.get("qty", 0))
                        price = float(val.get("price", 0.0))

                        kk = key_name(name)
                        new_stock[kk] = {"name": name, "qty": qty, "price": price}

            stock = new_stock
        except:
            stock = {}

    # historia
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                history = data
            else:
                history = []
        except:
            history = []


def save_all():
    if not os.path.exists(DATA_DIR):
        os.makedirs(DATA_DIR)

    with open(BALANCE_FILE, "w", encoding="utf-8") as f:
        json.dump({"balance": balance}, f, ensure_ascii=False, indent=2)

    with open(STOCK_FILE, "w", encoding="utf-8") as f:
        json.dump(stock, f, ensure_ascii=False, indent=2)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


# wczytanie danych przy starcie
load_all()


@app.get("/")
def index():
    # robimy listę elementów do wyświetlenia
    items = []
    for k in stock:
        it = stock[k]

        # dodatkowa asekuracja, gdyby brakowało pól
        if "name" not in it:
            it["name"] = k
        if "qty" not in it:
            it["qty"] = 0
        if "price" not in it:
            it["price"] = 0.0

        items.append(it)

    items.sort(key=lambda x: (x.get("name") or "").lower())
    return render_template("index.html", balance=balance, items=items)


@app.post("/zakup")
def zakup():
    global balance, stock

    name = (request.form.get("name") or "").strip()

    try:
        price = to_float(request.form.get("price"))
        qty = to_int(request.form.get("qty"))
    except:
        flash("Zakup: niepoprawne dane (cena/ilość).", "error")
        return redirect(url_for("index"))

    if name == "":
        flash("Zakup: podaj nazwę produktu.", "error")
        return redirect(url_for("index"))

    if price <= 0 or qty <= 0:
        flash("Zakup: cena i ilość muszą być > 0.", "error")
        return redirect(url_for("index"))

    cost = price * qty
    if balance < cost:
        flash(f"Zakup: brak środków. Potrzeba {cost:.2f} PLN.", "error")
        return redirect(url_for("index"))

    balance = balance - cost

    k = key_name(name)
    if k not in stock:
        stock[k] = {"name": name, "qty": 0, "price": 0.0}

    stock[k]["qty"] = int(stock[k]["qty"]) + qty
    stock[k]["price"] = price

    add_history("ZAKUP", f"{name} — {qty} szt. × {price:.2f} = {cost:.2f}. Saldo: {balance:.2f}")
    save_all()

    flash("Zakup zapisany.", "ok")
    return redirect(url_for("index"))


@app.post("/sprzedaz")
def sprzedaz():
    global balance, stock

    name = (request.form.get("name") or "").strip()

    try:
        qty = to_int(request.form.get("qty"))
    except:
        flash("Sprzedaż: niepoprawna ilość.", "error")
        return redirect(url_for("index"))

    if name == "":
        flash("Sprzedaż: podaj nazwę produktu.", "error")
        return redirect(url_for("index"))

    if qty <= 0:
        flash("Sprzedaż: ilość musi być > 0.", "error")
        return redirect(url_for("index"))

    k = key_name(name)

    if k not in stock:
        if len(stock) == 0:
            flash("Sprzedaż: magazyn jest pusty. Najpierw dodaj zakup.", "error")
        else:
            names = ", ".join([stock[x]["name"] for x in stock])
            flash("Sprzedaż: brak takiego produktu. Dostępne: " + names, "error")
        return redirect(url_for("index"))

    available = int(stock[k]["qty"])
    if available < qty:
        flash(f"Sprzedaż: brak towaru. Dostępne {available} szt.", "error")
        return redirect(url_for("index"))

    price = float(stock[k]["price"])
    if price <= 0:
        flash("Sprzedaż: brak zapisanej ceny (zrób zakup z ceną).", "error")
        return redirect(url_for("index"))

    revenue = price * qty

    stock[k]["qty"] = available - qty
    balance = balance + revenue

    if stock[k]["qty"] == 0:
        del stock[k]

    add_history("SPRZEDAŻ", f"{name} — {qty} szt. × {price:.2f} = {revenue:.2f}. Saldo: {balance:.2f}")
    save_all()

    flash("Sprzedaż zapisana.", "ok")
    return redirect(url_for("index"))


@app.post("/saldo")
def saldo_change():
    global balance

    try:
        delta = to_float(request.form.get("delta"))
    except:
        flash("Saldo: niepoprawna wartość.", "error")
        return redirect(url_for("index"))

    if delta == 0:
        flash("Saldo: zmiana nie może wynosić 0.", "error")
        return redirect(url_for("index"))

    balance = balance + delta
    sign = "+" if delta > 0 else ""
    add_history("SALDO", f"Zmiana salda: {sign}{delta:.2f}. Saldo: {balance:.2f}")
    save_all()

    flash("Zmiana salda zapisana.", "ok")
    return redirect(url_for("index"))


@app.get("/historia/")
@app.get("/historia/<int:start>/<int:end>/")
def historia_view(start=None, end=None):
    total = len(history)

    if start is None or end is None:
        entries = list(enumerate(history, start=1))
        return render_template("historia.html", entries=entries, total=total)

    if total == 0:
        flash("Historia: brak wpisów. Dostępny zakres: 0.", "error")
        return redirect(url_for("historia_view"))

    if start < 1 or end < 1 or start > end:
        flash(f"Historia: zły zakres. Możliwy zakres: 1–{total}.", "error")
        return redirect(url_for("historia_view"))

    if start > total or end > total:
        flash(f"Historia: zakres nie istnieje. Możliwy zakres: 1–{total}.", "error")
        return redirect(url_for("historia_view"))

    entries = list(enumerate(history[start - 1:end], start=start))
    return render_template("historia.html", entries=entries, total=total)


if __name__ == "__main__":
    app.run(debug=True)
