# Spray Window: Which Hours This Week Are Good for Spraying a Field

I built a Flask app that shows which hours of the next three days are good for spraying a field. Too much wind lets the product drift off the field, and rain can wash it off. Each field has its own spray limits, like the highest wind speed and the highest chance of rain. It also has its own spray hours, so a calm hour at 2 AM doesn't get counted as a good one. The app pulls the hourly forecast for the field's location from the Open-Meteo API, checks every hour against the limits with pandas, and shows the good hours in a chart and a table. It has 61 unit tests, and none of them use the internet. This is my final project for CIS 289 Python II at DMACC. My background is in agriculture, so I built a tool I would use.

![A field page with the good hours for each day and the wind speed for every hour](images/field-page.png)

*The page for one field, on the forecast I saved for Ames, Iowa on November 29, 2026. Black bars are the hours that pass every limit and fall inside the field's spray hours. The red line is this field's wind limit.*

## What I did

- **Gave every field its own limits.** A field is saved with its location, a highest wind speed, a temperature range, a highest chance of rain and the hours of the day I would spray. SQLite holds the fields, the last forecast saved for each one and a spray log. The pages can add a field, show it, change it and delete it, and deleting a field removes its forecast and its log too.
- **Pulled the forecast from an API.** A field page sends one GET request to Open-Meteo, which is free and needs no key. It asks for three days of hourly wind, temperature and chance of rain. The answer comes back as four lists of the same length, and `parse_hours` turns them into one row per hour.
- **Marked the good hours with pandas.** `mark_hours` builds a DataFrame with a `good` column that is true only when the wind, the temperature, the chance of rain and the time of day all pass. `good_hours_per_day` counts the good hours in each day with a groupby.
- **Kept it working with no internet.** If the weather service can't be reached, the page shows the last forecast it saved for that field and says so above the chart.
- **Passed the weather source in.** `ForecastService` is handed its weather source and its database when it is made. The app gives it the API source. The tests give it a saved forecast file or a fake source, so they never touch the network.
- **Mocked the API call.** The tests patch `requests.get`, so the code that calls Open-Meteo is tested when the service is offline and when it sends back a bad status.
- **Wrote a caching decorator.** At first the field page called the API every time it loaded. `cache_for` keeps the forecast for a location for ten minutes, so loading the page again inside that time skips the call.
- **Checked the forms.** A blank name, a latitude that isn't a number, a limit that is out of range or spray hours that are backwards shows a message on the page, and nothing is saved.

![A walk through the app: the home page, a field page, changing the spray hours and the spray log](images/walkthrough.gif)

*A walk through the app on a live forecast from December 9, 2026. When I set the sample field to mornings only, its good hours drop from 14 to 4.*

## Tests

`python -m unittest` runs 61 tests in about 3 seconds on my laptop. They make their database in a temporary folder and never call the real weather service.

| Tests | Count | What they check |
|---|---|---|
| Database | 6 | Adding, changing and deleting a field, and that the data is still there when the app starts again |
| Good hours | 6 | An hour right at a limit counts as good, and changing a limit or the spray hours changes the count |
| Weather sources | 7 | The API call sends the field's location, and an offline service, a bad status or a missing file all raise the same error |
| Cache | 5 | The second call for a location skips the API, a call after ten minutes goes back to it, and a failed call is not kept |
| Forecast service | 4 | It runs on the file source and on a fake source, and it uses the saved forecast when the source is down |
| Forms | 12 | Blank names, text where a number goes, values out of range and backwards spray hours |
| Pages | 17 | Every page, including the Page not found page and bad input that must not be saved |
| Sample fields | 4 | The two sample fields are added once, and deleted ones stay deleted after a restart |

## What I learned

- **A rule can pass every number and still be wrong.** My first idea of a good hour only checked the weather. On the forecast I saved for Ames it found 11 good hours, and 9 of them were at 5 PM or later or in the middle of the night. Nobody plans a spray job for 2 AM, so each field has spray hours now.
- **Passing things in makes the tests easy.** The forecast service gets its weather source handed to it, so I could give it a saved file in place of the API. I wrote the tests as I built each part and didn't save them for the end.
- **The API will be down sometime.** So the page keeps the last forecast it saved and tells you when it is showing a saved one.
- **Odd input finds real bugs.** A very long field number in the address used to crash the page, because the number is too big for SQLite. I fixed it and wrote a test for it.

Next I would put two fields side by side, so I could compare the same day on both.

## Run it

    pip install -r requirements.txt
    python app.py

Then open http://127.0.0.1:5000 in a browser. The first run makes `spray_window.db` and adds two sample fields with a saved forecast, so there is something to look at right away. To skip the weather API on purpose, run `python app.py file` and it reads `seed_forecast.json` instead.

    python -m unittest

runs the tests. I ran the app and the tests on Windows and on Linux with Python 3.12.

## Files

| Path | What it is |
|---|---|
| `app.py` | The Flask pages and the form checks |
| `database.py` | The SQLite code for the three tables |
| `weather.py` | The two weather sources, the forecast service, the pandas code that marks the good hours and the `cache_for` decorator |
| `test_spray_window.py` | The 61 unit tests |
| `seed_forecast.json` | A real Open-Meteo forecast for Ames, Iowa that I saved on November 29, 2026 |
| `templates`, `static` | The HTML pages and the style sheet |
| `docs/spray-window-walkthrough.mp4` | The 5 minute captioned walkthrough I recorded for my class presentation |
| `images` | The pictures on this page, plus the home page, the add form and a second field page |
