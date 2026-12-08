# Name: database.py
# Author: Drew Menning
# Created: 12/07/2026
# Course: CIS 289
# IDE: VS Code
# Description: Final project. The SQLite database for Spray Window. It stores the fields and the spray log, plus the last forecast saved for each field.

import sqlite3
from contextlib import closing


class Database:
    def __init__(self, path):
        self.path = path

    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def change(self, sql, values=()):
        with closing(self.connect()) as conn:
            with conn:
                return conn.execute(sql, values).lastrowid

    def query(self, sql, values=()):
        with closing(self.connect()) as conn:
            return [dict(row) for row in conn.execute(sql, values).fetchall()]

    def create_tables(self):
        self.change(
            "CREATE TABLE IF NOT EXISTS fields ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, "
            "latitude REAL, longitude REAL, max_wind REAL, "
            "min_temp REAL, max_temp REAL, max_rain REAL, "
            "start_hour INTEGER, end_hour INTEGER)")
        self.change(
            "CREATE TABLE IF NOT EXISTS forecast_hours ("
            "field_id INTEGER, time TEXT, wind REAL, temp REAL, rain REAL)")
        self.change(
            "CREATE TABLE IF NOT EXISTS spray_log ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, field_id INTEGER, "
            "spray_date TEXT, product TEXT)")

    def add_field(self, field):
        return self.change(
            "INSERT INTO fields (name, latitude, longitude, max_wind, "
            "min_temp, max_temp, max_rain, start_hour, end_hour) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (field["name"], field["latitude"], field["longitude"],
             field["max_wind"], field["min_temp"], field["max_temp"],
             field["max_rain"], field["start_hour"], field["end_hour"]))

    def get_fields(self):
        return self.query("SELECT * FROM fields ORDER BY name")

    def get_field(self, field_id):
        rows = self.query("SELECT * FROM fields WHERE id = ?", (field_id,))
        return rows[0] if rows else None

    def update_field(self, field_id, field):
        self.change(
            "UPDATE fields SET name = ?, latitude = ?, longitude = ?, "
            "max_wind = ?, min_temp = ?, max_temp = ?, max_rain = ?, "
            "start_hour = ?, end_hour = ? WHERE id = ?",
            (field["name"], field["latitude"], field["longitude"],
             field["max_wind"], field["min_temp"], field["max_temp"],
             field["max_rain"], field["start_hour"], field["end_hour"], field_id))

    def delete_field(self, field_id):
        with closing(self.connect()) as conn:
            with conn:
                conn.execute("DELETE FROM forecast_hours WHERE field_id = ?", (field_id,))
                conn.execute("DELETE FROM spray_log WHERE field_id = ?", (field_id,))
                conn.execute("DELETE FROM fields WHERE id = ?", (field_id,))

    def save_forecast(self, field_id, hours):
        rows = [(field_id, h["time"], h["wind"], h["temp"], h["rain"]) for h in hours]
        with closing(self.connect()) as conn:
            with conn:
                conn.execute("DELETE FROM forecast_hours WHERE field_id = ?", (field_id,))
                conn.executemany("INSERT INTO forecast_hours VALUES (?, ?, ?, ?, ?)", rows)

    def get_forecast(self, field_id):
        return self.query(
            "SELECT time, wind, temp, rain FROM forecast_hours "
            "WHERE field_id = ? ORDER BY time", (field_id,))

    def add_spray(self, field_id, spray_date, product):
        return self.change(
            "INSERT INTO spray_log (field_id, spray_date, product) VALUES (?, ?, ?)",
            (field_id, spray_date, product))

    def get_sprays(self, field_id):
        return self.query(
            "SELECT spray_date, product FROM spray_log "
            "WHERE field_id = ? ORDER BY spray_date DESC, id DESC", (field_id,))
