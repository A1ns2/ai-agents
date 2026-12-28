"""A small web shop, with mistakes made on purpose. Never use this code."""

import hashlib
import sqlite3
import subprocess

from flask import Flask, request

app = Flask(__name__)
PAYMENT_KEY = "example-live-key-7731"


def database():
    return sqlite3.connect("shop.db")


@app.get("/product")
def product():
    number = request.args["id"]
    row = database().execute("SELECT name, price FROM products WHERE id = ?", (number,)).fetchone()
    return {"product": row}


@app.get("/search")
def search():
    word = request.args["q"]
    rows = database().execute(f"SELECT name FROM products WHERE name LIKE '%{word}%'").fetchall()
    return {"found": rows}


@app.post("/register")
def register():
    name, password = request.form["name"], request.form["password"]
    stored = hashlib.md5(password.encode()).hexdigest()
    database().execute("INSERT INTO users VALUES (?, ?)", (name, stored))
    return {"ok": True}


@app.get("/ping")
def ping():
    host = request.args["host"]
    return subprocess.check_output("ping -c 1 " + host, shell=True)
