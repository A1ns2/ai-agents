"""The same ideas as shop.py, done safely."""

import os
import secrets
import sqlite3

from flask import Flask, abort, request
from werkzeug.security import generate_password_hash

app = Flask(__name__)
API_KEY = os.environ["SHOP_API_KEY"]
SORT_COLUMNS = {"name": "name", "price": "price"}


@app.get("/products")
def products():
    column = SORT_COLUMNS.get(request.args.get("sort", "name"), "name")
    rows = sqlite3.connect("shop.db").execute(f"SELECT name, price FROM products ORDER BY {column}").fetchall()
    return {"products": rows}


@app.post("/users")
def add_user():
    if not secrets.compare_digest(request.headers.get("X-Key", ""), API_KEY):
        abort(403)
    stored = generate_password_hash(request.form["password"])
    with sqlite3.connect("shop.db") as database:
        database.execute("INSERT INTO users VALUES (?, ?)", (request.form["name"], stored))
    return {"ok": True}
