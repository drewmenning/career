# Name: app.py
# Author: Drew Menning
# Created: 12/07/2026
# Course: CIS 289
# IDE: VS Code
# Description: Final project. Spray Window is a Flask app that keeps a list of fields and shows which hours of the forecast are good for spraying each one. Run it with python app.py, or python app.py file to use the saved forecast instead of the weather API.

import os
import sys
from datetime import datetime

import plotly.express as px
from flask import Flask, abort, redirect, render_template, request, url_for

from database import Database
from weather import (ApiWeatherSource, FileWeatherSource, ForecastService,
                     WeatherError, good_hours_per_day, mark_hours)

FOLDER = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(FOLDER, "spray_window.db")
SEED_PATH = os.path.join(FOLDER, "seed_forecast.json")

DEFAULT_LIMITS = {"max_wind": 10, "min_temp": 40, "max_temp": 85, "max_rain": 30,
                  "start_hour": 6, "end_hour": 20}

SAMPLE_FIELDS = [
    {"name": "Sample field (Ames)", "latitude": 42.03, "longitude": -93.62,
     "max_wind": 10, "min_temp": 40, "max_temp": 85, "max_rain": 30,
     "start_hour": 6, "end_hour": 20},
    {"name": "Sample field (Ankeny)", "latitude": 41.73, "longitude": -93.6,
     "max_wind": 15, "min_temp": 32, "max_temp": 85, "max_rain": 50,
     "start_hour": 6, "end_hour": 20},
]

NUMBER_INPUTS = [
    ("latitude", "Latitude", -90, 90),
    ("longitude", "Longitude", -180, 180),
    ("max_wind", "Highest wind speed", 0, 100),
    ("min_temp", "Lowest temperature", -50, 130),
    ("max_temp", "Highest temperature", -50, 130),
    ("max_rain", "Highest chance of rain", 0, 100),
]

HOUR_INPUTS = [
    ("start_hour", "Earliest spray hour"),
    ("end_hour", "Latest spray hour"),
]


def read_field_form(form):
    errors = []
    field = {"name": form.get("name", "").strip()}
    if not field["name"]:
        errors.append("Field name can't be blank.")
    for key, label, low, high in NUMBER_INPUTS:
        text = form.get(key, "").strip()
        field[key] = text
        try:
            number = float(text)
        except ValueError:
            errors.append(f"{label} has to be a number.")
            continue
        if not low <= number <= high:
            errors.append(f"{label} has to be between {low} and {high}.")
            continue
        field[key] = number
    for key, label in HOUR_INPUTS:
        text = form.get(key, "").strip()
        field[key] = text
        try:
            hour = int(text)
        except ValueError:
            errors.append(f"{label} has to be a whole number.")
            continue
        if not 0 <= hour <= 23:
            errors.append(f"{label} has to be between 0 and 23.")
            continue
        field[key] = hour
    if not errors:
        if field["min_temp"] > field["max_temp"]:
            errors.append("Lowest temperature can't be above the highest temperature.")
        if field["start_hour"] > field["end_hour"]:
            errors.append("Earliest spray hour can't be later than the latest spray hour.")
    return field, errors


def read_spray_form(form):
    errors = []
    spray_date = form.get("spray_date", "").strip()
    product = form.get("product", "").strip()
    try:
        datetime.strptime(spray_date, "%Y-%m-%d")
    except ValueError:
        errors.append("Spray date has to be a date like 2026-11-29.")
    if not product:
        errors.append("Product can't be blank.")
    return spray_date, product, errors


def make_chart(df, field):
    df = df.assign(status=df["good"].map({True: "Good to spray", False: "Not good"}))
    fig = px.bar(
        df,
        x="time",
        y="wind",
        color="status",
        color_discrete_map={"Good to spray": "#111111", "Not good": "#c8c8c8"},
        hover_data={"temp": True, "rain": True},
        title=f"Hourly Wind Speed and Good Spray Hours for {field['name']}",
        labels={"time": "Hour", "wind": "Wind speed (mph)", "status": "Hour is",
                "temp": "Temperature (F)", "rain": "Chance of rain (%)"},
    )
    fig.add_hline(y=field["max_wind"], line_dash="dash", line_color="#c00000",
                  annotation_text=f"Wind limit {field['max_wind']:g} mph")
    return fig.to_html(full_html=False, include_plotlyjs=True)


def seed_database(database, source):
    if database.get_fields():
        return
    for sample in SAMPLE_FIELDS:
        field_id = database.add_field(sample)
        try:
            hours = source.fetch(sample["latitude"], sample["longitude"])
        except WeatherError:
            hours = []
        database.save_forecast(field_id, hours)


def create_app(database, service):
    app = Flask(__name__)

    @app.template_filter()
    def am_pm(hour):
        return f"{hour % 12 or 12} {'AM' if hour < 12 else 'PM'}"

    def find_field(field_id):
        try:
            field = database.get_field(field_id)
        except OverflowError:
            field = None
        if field is None:
            abort(404)
        return field

    def show_field(field, errors=()):
        hours, live = service.get_hours(field)
        chart = None
        days = []
        rows = []
        if hours:
            df = mark_hours(hours, field)
            chart = make_chart(df, field)
            days = good_hours_per_day(df).to_dict("records")
            rows = df.assign(time=df["time"].dt.strftime("%a %b %d %I:%M %p")).to_dict("records")
        return render_template(
            "field.html", field=field, chart=chart, days=days, rows=rows,
            live=live, sprays=database.get_sprays(field["id"]), errors=errors)

    @app.route("/")
    def home():
        return render_template("index.html", fields=database.get_fields())

    @app.route("/fields/new", methods=["GET", "POST"])
    def new_field():
        if request.method == "POST":
            field, errors = read_field_form(request.form)
            if errors:
                return render_template("field_form.html", field=field, errors=errors,
                                       heading="Add a Field"), 400
            field_id = database.add_field(field)
            return redirect(url_for("field_page", field_id=field_id))
        field = dict(DEFAULT_LIMITS, name="", latitude="", longitude="")
        return render_template("field_form.html", field=field, errors=[],
                               heading="Add a Field")

    @app.route("/fields/<int:field_id>")
    def field_page(field_id):
        return show_field(find_field(field_id))

    @app.route("/fields/<int:field_id>/edit", methods=["GET", "POST"])
    def edit_field(field_id):
        field = find_field(field_id)
        if request.method == "POST":
            field, errors = read_field_form(request.form)
            if errors:
                return render_template("field_form.html", field=field, errors=errors,
                                       heading="Edit Field"), 400
            database.update_field(field_id, field)
            return redirect(url_for("field_page", field_id=field_id))
        return render_template("field_form.html", field=field, errors=[],
                               heading="Edit Field")

    @app.route("/fields/<int:field_id>/delete", methods=["POST"])
    def delete_field(field_id):
        find_field(field_id)
        database.delete_field(field_id)
        return redirect(url_for("home"))

    @app.route("/fields/<int:field_id>/spray", methods=["POST"])
    def add_spray(field_id):
        field = find_field(field_id)
        spray_date, product, errors = read_spray_form(request.form)
        if errors:
            return show_field(field, errors), 400
        database.add_spray(field_id, spray_date, product)
        return redirect(url_for("field_page", field_id=field_id))

    @app.errorhandler(404)
    def not_found(error):
        return render_template("not_found.html"), 404

    return app


def open_database(path, seed_source):
    is_new = not os.path.exists(path)
    database = Database(path)
    database.create_tables()
    if is_new:
        seed_database(database, seed_source)
    return database


def main():
    database = open_database(DATABASE_PATH, FileWeatherSource(SEED_PATH))
    if len(sys.argv) > 1 and sys.argv[1] == "file":
        source = FileWeatherSource(SEED_PATH)
    else:
        source = ApiWeatherSource()
    app = create_app(database, ForecastService(source, database))
    app.run()


if __name__ == "__main__":
    main()
