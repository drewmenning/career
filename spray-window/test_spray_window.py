# Name: test_spray_window.py
# Author: Drew Menning
# Created: 12/07/2026
# Course: CIS 289
# IDE: VS Code
# Description: Final project. Unit tests for Spray Window that run without the internet by using the saved forecast file, a fake weather source and mock.patch on requests.get.

import os
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from app import (SEED_PATH, create_app, open_database, read_field_form,
                 read_spray_form, seed_database)
from database import Database
from weather import (CACHE_SECONDS, ApiWeatherSource, FileWeatherSource,
                     ForecastService, WeatherError, cache_for,
                     good_hours_per_day, mark_hours, parse_hours)

FIELD = {"name": "Test field", "latitude": 42.03, "longitude": -93.62,
         "max_wind": 10, "min_temp": 40, "max_temp": 85, "max_rain": 30,
         "start_hour": 6, "end_hour": 20}

FORM = {"name": "Test field", "latitude": "42.03", "longitude": "-93.62",
        "max_wind": "10", "min_temp": "40", "max_temp": "85", "max_rain": "30",
        "start_hour": "6", "end_hour": "20"}

HOURS = [
    {"time": "2026-11-29T08:00", "wind": 10.0, "temp": 40.0, "rain": 30},
    {"time": "2026-11-29T09:00", "wind": 10.1, "temp": 50.0, "rain": 0},
    {"time": "2026-11-29T10:00", "wind": 5.0, "temp": 39.9, "rain": 0},
    {"time": "2026-11-30T08:00", "wind": 5.0, "temp": 50.0, "rain": 31},
    {"time": "2026-11-30T09:00", "wind": 5.0, "temp": 50.0, "rain": 0},
    {"time": "2026-11-30T10:00", "wind": 4.0, "temp": 85.0, "rain": 0},
]

API_DATA = {"hourly": {
    "time": ["2026-11-29T08:00", "2026-11-29T09:00"],
    "wind_speed_10m": [6.5, 12.0],
    "temperature_2m": [45.0, 47.5],
    "precipitation_probability": [0, 10],
}}


class FakeSource:
    def __init__(self, hours):
        self.hours = hours
        self.calls = []

    def fetch(self, latitude, longitude):
        self.calls.append((latitude, longitude))
        return self.hours


class DownSource:
    def fetch(self, latitude, longitude):
        raise WeatherError("Could not reach the weather service")


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.database = Database(os.path.join(self.folder.name, "test.db"))
        self.database.create_tables()

    def tearDown(self):
        self.folder.cleanup()


class TestDatabase(DatabaseTestCase):
    def test_add_and_get_field(self):
        field_id = self.database.add_field(FIELD)
        saved = self.database.get_field(field_id)
        self.assertEqual(saved["name"], "Test field")
        self.assertEqual(saved["max_wind"], 10)
        self.assertEqual((saved["start_hour"], saved["end_hour"]), (6, 20))
        self.assertEqual(len(self.database.get_fields()), 1)

    def test_get_field_that_does_not_exist(self):
        self.assertIsNone(self.database.get_field(99))

    def test_update_field(self):
        field_id = self.database.add_field(FIELD)
        self.database.update_field(field_id, dict(FIELD, name="Renamed", max_wind=12, end_hour=18))
        saved = self.database.get_field(field_id)
        self.assertEqual(saved["name"], "Renamed")
        self.assertEqual(saved["max_wind"], 12)
        self.assertEqual(saved["end_hour"], 18)

    def test_delete_field_removes_its_forecast_and_log(self):
        field_id = self.database.add_field(FIELD)
        other_id = self.database.add_field(dict(FIELD, name="Other field"))
        self.database.save_forecast(field_id, HOURS)
        self.database.save_forecast(other_id, HOURS)
        self.database.add_spray(field_id, "2026-11-29", "Roundup")
        self.database.delete_field(field_id)
        self.assertIsNone(self.database.get_field(field_id))
        self.assertEqual(self.database.get_forecast(field_id), [])
        self.assertEqual(self.database.get_sprays(field_id), [])
        self.assertEqual(len(self.database.get_forecast(other_id)), 6)

    def test_save_forecast_replaces_the_old_one(self):
        field_id = self.database.add_field(FIELD)
        self.database.save_forecast(field_id, HOURS)
        self.database.save_forecast(field_id, HOURS[:2])
        self.assertEqual(self.database.get_forecast(field_id), HOURS[:2])

    def test_data_is_still_there_with_a_new_database_object(self):
        field_id = self.database.add_field(FIELD)
        self.database.add_spray(field_id, "2026-11-29", "Roundup")
        again = Database(self.database.path)
        self.assertEqual(again.get_field(field_id)["name"], "Test field")
        self.assertEqual(again.get_sprays(field_id),
                         [{"spray_date": "2026-11-29", "product": "Roundup"}])


class TestMarkHours(unittest.TestCase):
    def test_hours_right_at_the_limits_are_good(self):
        df = mark_hours(HOURS, FIELD)
        self.assertEqual(df["good"].tolist(), [True, False, False, False, True, True])

    def test_good_hours_per_day(self):
        days = good_hours_per_day(mark_hours(HOURS, FIELD)).to_dict("records")
        self.assertEqual(days, [{"date": "Sun Nov 29", "good_hours": 1},
                                {"date": "Mon Nov 30", "good_hours": 2}])

    def test_changing_a_limit_changes_the_good_hours(self):
        df = mark_hours(HOURS, dict(FIELD, max_wind=11))
        self.assertEqual(int(df["good"].sum()), 4)

    def test_only_hours_inside_the_spray_hours_are_good(self):
        hours = [{"time": f"2026-11-29T{hour:02}:00", "wind": 5.0, "temp": 50.0, "rain": 0}
                 for hour in (5, 6, 13, 20, 21)]
        df = mark_hours(hours, FIELD)
        self.assertEqual(df["good"].tolist(), [False, True, True, True, False])

    def test_changing_the_spray_hours_changes_the_good_hours(self):
        df = mark_hours(HOURS, dict(FIELD, start_hour=9, end_hour=9))
        self.assertEqual(int(df["good"].sum()), 1)

    def test_spray_hours_drop_the_night_hours_from_the_saved_forecast(self):
        hours = FileWeatherSource(SEED_PATH).fetch(42.03, -93.62)
        all_day = mark_hours(hours, dict(FIELD, start_hour=0, end_hour=23))
        self.assertEqual(int(all_day["good"].sum()), 11)
        self.assertEqual(int(mark_hours(hours, FIELD)["good"].sum()), 6)


class TestWeatherSources(unittest.TestCase):
    @patch("weather.requests.get")
    def test_api_source_sends_the_field_location(self, mock_get):
        mock_get.return_value.json.return_value = API_DATA
        hours = ApiWeatherSource().fetch(42.03, -93.62)
        self.assertEqual(hours[0], {"time": "2026-11-29T08:00", "wind": 6.5,
                                    "temp": 45.0, "rain": 0})
        self.assertEqual(len(hours), 2)
        mock_get.assert_called_once()
        params = mock_get.call_args.kwargs["params"]
        self.assertEqual(params["latitude"], 42.03)
        self.assertEqual(params["longitude"], -93.62)
        self.assertEqual(params["wind_speed_unit"], "mph")

    @patch("weather.requests.get", side_effect=requests.ConnectionError("no internet"))
    def test_api_source_raises_weather_error_when_offline(self, mock_get):
        with self.assertRaises(WeatherError):
            ApiWeatherSource().fetch(42.03, -93.62)

    @patch("weather.requests.get")
    def test_api_source_raises_weather_error_on_a_bad_status(self, mock_get):
        mock_get.return_value.raise_for_status.side_effect = requests.HTTPError("500")
        with self.assertRaises(WeatherError):
            ApiWeatherSource().fetch(42.03, -93.62)

    def test_parse_hours_skips_hours_with_missing_values(self):
        data = {"hourly": {"time": ["a", "b"], "wind_speed_10m": [5.0, None],
                           "temperature_2m": [50.0, 51.0],
                           "precipitation_probability": [0, 0]}}
        self.assertEqual(len(parse_hours(data)), 1)

    def test_parse_hours_raises_on_the_wrong_format(self):
        with self.assertRaises(WeatherError):
            parse_hours({"error": True})

    def test_file_source_reads_the_seed_forecast(self):
        hours = FileWeatherSource(SEED_PATH).fetch(42.03, -93.62)
        self.assertEqual(len(hours), 72)
        self.assertEqual(sorted(hours[0]), ["rain", "temp", "time", "wind"])

    def test_file_source_raises_weather_error_when_file_is_missing(self):
        with self.assertRaises(WeatherError):
            FileWeatherSource("no_such_file.json").fetch(42.03, -93.62)


class TestCache(unittest.TestCase):
    def test_cache_for_only_runs_the_function_once_for_the_same_values(self):
        calls = []

        @cache_for(60)
        def double(number):
            calls.append(number)
            return number * 2

        self.assertEqual((double(4), double(4), double(5)), (8, 8, 10))
        self.assertEqual(calls, [4, 5])

    @patch("weather.requests.get")
    def test_second_call_for_the_same_location_does_not_call_the_api(self, mock_get):
        mock_get.return_value.json.return_value = API_DATA
        source = ApiWeatherSource()
        first = source.fetch(42.03, -93.62)
        second = source.fetch(42.03, -93.62)
        self.assertEqual(first, second)
        mock_get.assert_called_once()

    @patch("weather.requests.get")
    def test_a_different_location_calls_the_api_again(self, mock_get):
        mock_get.return_value.json.return_value = API_DATA
        source = ApiWeatherSource()
        source.fetch(42.03, -93.62)
        source.fetch(41.73, -93.6)
        self.assertEqual(mock_get.call_count, 2)

    @patch("weather.time.time")
    @patch("weather.requests.get")
    def test_call_after_ten_minutes_goes_back_to_the_api(self, mock_get, mock_time):
        mock_get.return_value.json.return_value = API_DATA
        source = ApiWeatherSource()
        mock_time.return_value = 1000
        source.fetch(42.03, -93.62)
        mock_time.return_value = 1000 + CACHE_SECONDS - 1
        source.fetch(42.03, -93.62)
        self.assertEqual(mock_get.call_count, 1)
        mock_time.return_value = 1000 + CACHE_SECONDS
        source.fetch(42.03, -93.62)
        self.assertEqual(mock_get.call_count, 2)

    @patch("weather.requests.get", side_effect=requests.ConnectionError("no internet"))
    def test_a_failed_call_is_not_kept(self, mock_get):
        source = ApiWeatherSource()
        for attempt in range(2):
            with self.assertRaises(WeatherError):
                source.fetch(42.03, -93.62)
        self.assertEqual(mock_get.call_count, 2)


class TestForecastService(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.field = dict(FIELD, id=self.database.add_field(FIELD))

    def test_service_runs_on_the_file_source(self):
        service = ForecastService(FileWeatherSource(SEED_PATH), self.database)
        hours, live = service.get_hours(self.field)
        self.assertTrue(live)
        self.assertEqual(len(hours), 72)
        self.assertEqual(len(self.database.get_forecast(self.field["id"])), 72)

    def test_service_runs_on_a_fake_source(self):
        fake = FakeSource(HOURS)
        hours, live = ForecastService(fake, self.database).get_hours(self.field)
        self.assertEqual(hours, HOURS)
        self.assertEqual(fake.calls, [(42.03, -93.62)])

    def test_service_uses_the_saved_forecast_when_the_source_is_down(self):
        ForecastService(FakeSource(HOURS), self.database).get_hours(self.field)
        hours, live = ForecastService(DownSource(), self.database).get_hours(self.field)
        self.assertFalse(live)
        self.assertEqual(hours, HOURS)

    def test_service_returns_no_hours_when_nothing_was_ever_saved(self):
        hours, live = ForecastService(DownSource(), self.database).get_hours(self.field)
        self.assertFalse(live)
        self.assertEqual(hours, [])


class TestForms(unittest.TestCase):
    def test_good_form_turns_text_into_numbers(self):
        field, errors = read_field_form(FORM)
        self.assertEqual(errors, [])
        self.assertEqual(field, FIELD)

    def test_blank_name(self):
        field, errors = read_field_form(dict(FORM, name="   "))
        self.assertEqual(errors, ["Field name can't be blank."])

    def test_latitude_that_is_not_a_number(self):
        field, errors = read_field_form(dict(FORM, latitude="north"))
        self.assertEqual(errors, ["Latitude has to be a number."])
        self.assertEqual(field["latitude"], "north")

    def test_latitude_out_of_range(self):
        field, errors = read_field_form(dict(FORM, latitude="91"))
        self.assertEqual(errors, ["Latitude has to be between -90 and 90."])

    def test_nan_is_not_accepted(self):
        field, errors = read_field_form(dict(FORM, max_wind="nan"))
        self.assertEqual(len(errors), 1)

    def test_empty_form_gives_every_error_without_crashing(self):
        field, errors = read_field_form({})
        self.assertEqual(len(errors), 9)

    def test_low_temperature_above_high_temperature(self):
        field, errors = read_field_form(dict(FORM, min_temp="90"))
        self.assertEqual(len(errors), 1)

    def test_spray_hour_that_is_not_a_whole_number(self):
        field, errors = read_field_form(dict(FORM, start_hour="6.5"))
        self.assertEqual(errors, ["Earliest spray hour has to be a whole number."])
        field, errors = read_field_form(dict(FORM, end_hour="evening"))
        self.assertEqual(errors, ["Latest spray hour has to be a whole number."])
        self.assertEqual(field["end_hour"], "evening")

    def test_spray_hour_out_of_range(self):
        field, errors = read_field_form(dict(FORM, end_hour="24"))
        self.assertEqual(errors, ["Latest spray hour has to be between 0 and 23."])
        field, errors = read_field_form(dict(FORM, start_hour="-1"))
        self.assertEqual(errors, ["Earliest spray hour has to be between 0 and 23."])

    def test_earliest_spray_hour_later_than_the_latest(self):
        field, errors = read_field_form(dict(FORM, start_hour="21"))
        self.assertEqual(errors, ["Earliest spray hour can't be later than the latest spray hour."])
        field, errors = read_field_form(dict(FORM, start_hour="21", min_temp="90"))
        self.assertEqual(len(errors), 2)

    def test_same_earliest_and_latest_spray_hour_is_allowed(self):
        field, errors = read_field_form(dict(FORM, start_hour="12", end_hour="12"))
        self.assertEqual(errors, [])
        self.assertEqual((field["start_hour"], field["end_hour"]), (12, 12))

    def test_spray_form(self):
        self.assertEqual(read_spray_form({"spray_date": "2026-11-29", "product": " Roundup "}),
                         ("2026-11-29", "Roundup", []))
        self.assertEqual(len(read_spray_form({"spray_date": "11/29", "product": ""})[2]), 2)
        self.assertEqual(len(read_spray_form({"spray_date": "2026-02-30", "product": "Roundup"})[2]), 1)


class TestPages(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.source = FakeSource(HOURS)
        app = create_app(self.database, ForecastService(self.source, self.database))
        self.client = app.test_client()

    def test_home_page_lists_fields(self):
        self.database.add_field(FIELD)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Test field", response.data)
        self.assertIn(b"6 AM to 8 PM", response.data)

    def test_new_field_form_starts_with_the_default_spray_hours(self):
        response = self.client.get("/fields/new")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="start_hour" value="6"', response.data)
        self.assertIn(b'name="end_hour" value="20"', response.data)

    def test_add_field_from_the_form(self):
        response = self.client.post("/fields/new", data=FORM)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.get_fields()[0]["name"], "Test field")

    def test_bad_form_shows_a_message_and_saves_nothing(self):
        response = self.client.post("/fields/new", data=dict(FORM, name="", latitude="abc"))
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Latitude has to be a number.", response.data)
        self.assertEqual(self.database.get_fields(), [])

    def test_bad_spray_hours_show_a_message_and_save_nothing(self):
        response = self.client.post("/fields/new", data=dict(FORM, start_hour="21"))
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"be later than the latest spray hour.", response.data)
        response = self.client.post("/fields/new", data=dict(FORM, end_hour="8 PM"))
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Latest spray hour has to be a whole number.", response.data)
        self.assertEqual(self.database.get_fields(), [])

    def test_field_page_shows_the_chart_and_the_good_hours(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.get(f"/fields/{field_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Hourly Wind Speed and Good Spray Hours for Test field", response.data)
        self.assertIn(b"Sun Nov 29", response.data)
        self.assertEqual(self.source.calls, [(42.03, -93.62)])

    def test_field_page_shows_the_spray_hours(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.get(f"/fields/{field_id}")
        self.assertIn(b"from 6 AM to 8 PM", response.data)
        field_id = self.database.add_field(dict(FIELD, start_hour=0, end_hour=12))
        response = self.client.get(f"/fields/{field_id}")
        self.assertIn(b"from 12 AM to 12 PM", response.data)

    def test_field_page_says_so_when_the_forecast_is_a_saved_one(self):
        field_id = self.database.add_field(FIELD)
        self.database.save_forecast(field_id, HOURS)
        app = create_app(self.database, ForecastService(DownSource(), self.database))
        response = app.test_client().get(f"/fields/{field_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"last forecast that was saved", response.data)

    def test_field_page_with_no_forecast_at_all(self):
        field_id = self.database.add_field(FIELD)
        app = create_app(self.database, ForecastService(DownSource(), self.database))
        response = app.test_client().get(f"/fields/{field_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"no forecast saved", response.data)

    def test_missing_field_is_a_404(self):
        self.assertEqual(self.client.get("/fields/99").status_code, 404)
        self.assertEqual(self.client.get("/fields/abc").status_code, 404)
        self.assertEqual(self.client.get("/fields/99999999999999999999").status_code, 404)
        self.assertEqual(self.client.post("/fields/99/delete").status_code, 404)
        self.assertEqual(self.client.post("/fields/99/spray", data={}).status_code, 404)

    def test_edit_field(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/edit", data=dict(FORM, max_wind="15"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.get_field(field_id)["max_wind"], 15)

    def test_bad_edit_keeps_the_old_values(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/edit", data=dict(FORM, max_wind="fast"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.database.get_field(field_id)["max_wind"], 10)

    def test_edit_spray_hours(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/edit",
                                    data=dict(FORM, start_hour="8", end_hour="17"))
        self.assertEqual(response.status_code, 302)
        saved = self.database.get_field(field_id)
        self.assertEqual((saved["start_hour"], saved["end_hour"]), (8, 17))

    def test_bad_spray_hours_in_an_edit_keep_the_old_ones(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/edit", data=dict(FORM, end_hour="5"))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.database.get_field(field_id)["end_hour"], 20)

    def test_delete_field(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/delete")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.database.get_fields(), [])

    def test_add_to_spray_log(self):
        field_id = self.database.add_field(FIELD)
        self.client.post(f"/fields/{field_id}/spray",
                         data={"spray_date": "2026-11-29", "product": "Roundup"})
        self.assertEqual(self.database.get_sprays(field_id),
                         [{"spray_date": "2026-11-29", "product": "Roundup"}])

    def test_bad_spray_log_entry_is_not_saved(self):
        field_id = self.database.add_field(FIELD)
        response = self.client.post(f"/fields/{field_id}/spray",
                                    data={"spray_date": "yesterday", "product": ""})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Product can&#39;t be blank.", response.data)
        self.assertEqual(self.database.get_sprays(field_id), [])


class TestSeed(DatabaseTestCase):
    def test_seed_still_adds_the_fields_when_the_seed_file_is_missing(self):
        seed_database(self.database, FileWeatherSource("no_such_file.json"))
        fields = self.database.get_fields()
        self.assertEqual(len(fields), 2)
        self.assertEqual(self.database.get_forecast(fields[0]["id"]), [])

    def test_seed_adds_two_fields_with_forecasts_only_once(self):
        source = FileWeatherSource(SEED_PATH)
        seed_database(self.database, source)
        seed_database(self.database, source)
        fields = self.database.get_fields()
        self.assertEqual(len(fields), 2)
        self.assertEqual(len(self.database.get_forecast(fields[0]["id"])), 72)

    def test_sample_fields_start_with_the_default_spray_hours(self):
        seed_database(self.database, FileWeatherSource(SEED_PATH))
        for field in self.database.get_fields():
            self.assertEqual((field["start_hour"], field["end_hour"]), (6, 20))

    def test_deleted_sample_fields_stay_deleted_after_a_restart(self):
        path = os.path.join(self.folder.name, "new.db")
        source = FileWeatherSource(SEED_PATH)
        database = open_database(path, source)
        self.assertEqual(len(database.get_fields()), 2)
        for field in database.get_fields():
            database.delete_field(field["id"])
        self.assertEqual(open_database(path, source).get_fields(), [])


if __name__ == "__main__":
    unittest.main()
