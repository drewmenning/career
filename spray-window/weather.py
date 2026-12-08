# Name: weather.py
# Author: Drew Menning
# Created: 12/07/2026
# Course: CIS 289
# IDE: VS Code
# Description: Final project. Gets the hourly forecast for a field from the Open-Meteo API or from a saved file, and uses pandas to mark which hours are good for spraying. The API answer is kept for ten minutes so a field page doesn't call it on every load.

import functools
import json
import time

import pandas as pd
import requests

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 600


class WeatherError(Exception):
    pass


def cache_for(seconds):
    def decorator(function):
        saved = {}

        @functools.wraps(function)
        def wrapper(*args):
            now = time.time()
            if args in saved and now - saved[args][0] < seconds:
                return saved[args][1]
            result = function(*args)
            saved[args] = (now, result)
            return result
        return wrapper
    return decorator


def parse_hours(data):
    try:
        hourly = data["hourly"]
        rows = zip(hourly["time"], hourly["wind_speed_10m"],
                   hourly["temperature_2m"], hourly["precipitation_probability"])
        return [{"time": when, "wind": wind, "temp": temp, "rain": rain}
                for when, wind, temp, rain in rows
                if None not in (wind, temp, rain)]
    except (KeyError, TypeError) as error:
        raise WeatherError("The forecast was not in the format expected") from error


class ApiWeatherSource:
    @cache_for(CACHE_SECONDS)
    def fetch(self, latitude, longitude):
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "temperature_2m,precipitation_probability,wind_speed_10m",
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "timezone": "auto",
            "forecast_days": 3,
        }
        try:
            response = requests.get(API_URL, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            raise WeatherError("Could not reach the weather service") from error
        return parse_hours(data)


class FileWeatherSource:
    def __init__(self, path):
        self.path = path

    def fetch(self, latitude, longitude):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except (OSError, ValueError) as error:
            raise WeatherError("Could not read the saved forecast file") from error
        return parse_hours(data)


class ForecastService:
    def __init__(self, source, database):
        self.source = source
        self.database = database

    def get_hours(self, field):
        try:
            hours = self.source.fetch(field["latitude"], field["longitude"])
        except WeatherError:
            return self.database.get_forecast(field["id"]), False
        self.database.save_forecast(field["id"], hours)
        return hours, True


def mark_hours(hours, field):
    df = pd.DataFrame(hours, columns=["time", "wind", "temp", "rain"])
    df["time"] = pd.to_datetime(df["time"])
    df["date"] = df["time"].dt.strftime("%a %b %d")
    df["good"] = (
        (df["wind"] <= field["max_wind"])
        & (df["temp"] >= field["min_temp"])
        & (df["temp"] <= field["max_temp"])
        & (df["rain"] <= field["max_rain"])
        & (df["time"].dt.hour >= field["start_hour"])
        & (df["time"].dt.hour <= field["end_hour"])
    )
    return df


def good_hours_per_day(df):
    counts = df.groupby("date", sort=False)["good"].sum()
    return counts.reset_index(name="good_hours")
