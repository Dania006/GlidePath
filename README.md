# Glidepath

Airlines run flight data monitoring to find risky flying before it becomes an accident. Glidepath
does the same with real NASA flight recordings. It checks every approach against written limits,
scores how unusual it was with a learned model, and lets an analyst replay it with cockpit
instruments.

It holds **99,837 real approaches by 35 regional jets**, from NASA's
[labelled approach set](https://c3.ndc.nasa.gov/dashlink/resources/1018/).

![Every approach drawn on one runway, with unstable ones in magenta](docs/home.png)

## Results

NASA labelled each approach as nominal or as one of three problems. Those labels test both ways of
finding trouble.

| NASA's label | Approaches | Found by the matching rule | Found by the anomaly model |
| --- | --- | --- | --- |
| Path high | 2,207 | 92.8% | 73.3% |
| Flaps late | 954 | 95.4% | 98.5% |
| Speed high | 7,013 | 69.5% | 25.3% |

- The rules were checked on all approaches. They also fire on nominal ones: 12.1% for the path
  rules, 2.0% for late flaps and 10.6% for speed.
- The model learned from normal approaches only. It was tested on 27,706 approaches by 9 aircraft
  it had never seen, at a 5.1% false alarm rate. Across all problems it found 48.2%, with an AUC of
  0.866. It beat an isolation forest, which found 38.0%.
- It misses most fast approaches, because extra speed at 1,000 feet is common in normal flying.
- Gradient boosting trained on the labels finds 88% to 99% of each class. It is reported for
  comparison, since it can only find problems someone has already labelled.

![Replaying a late turn to the runway at Rochester, Minnesota](docs/replay.png)

## How it works

```
NASA files -> read and align -> detect events -> score -> PostgreSQL -> FastAPI -> Next.js
```

1. **Read.** Each recording has about 186 parameters sampled from 0.25 to 16 times a second. They
   are put on one clock. Switches hold their value and measurements are interpolated.
2. **Detect.** 19 rules look for fast or slow approaches, missed glideslopes, late flaps, hard
   landings, go-arounds, engine shutdowns and more. Every limit is in
   [`limits.yaml`](backend/glidepath/detection/limits.yaml) with its source.
3. **Score.** A model learns the shape of a normal approach, and measures how badly it fails to
   rebuild each new one. The parameters it rebuilds worst are shown as the reason.
4. **Review.** An analyst replays the flight, then confirms or dismisses each finding. Reviews
   survive when a recording is processed again.

## Run it

You need Docker.

```sh
GLIDEPATH_REVIEW_KEY=choose-a-key docker compose up --build
```

Open http://localhost:3000. Then load NASA's data. Download the two files from the page above into
`recordings/`, and run:

```sh
docker compose exec api glidepath train /recordings/DASHlink_full_fourclass_raw_comp.npz \
  /recordings/DASHlink_full_fourclass_raw_meta.csv --out /tmp/model.joblib --save
docker compose exec api glidepath approaches /recordings/DASHlink_full_fourclass_raw_comp.npz \
  /recordings/DASHlink_full_fourclass_raw_meta.csv --model /tmp/model.joblib
docker compose exec api glidepath compare --save
```

Add `--every 20` to the second command to load a smaller share.

The home page then offers a guided demo, which replays one of these approaches and explains it in
plain language. `/demo` opens it directly.

To add complete flights, unzip any of NASA's
[Tail files](https://c3.ndc.nasa.gov/dashlink/projects/85/) into `recordings/` and run
`docker compose exec api glidepath ingest /recordings`.

## Host it

[`vercel.json`](vercel.json) runs the dashboard and the API as two services in one Vercel project.
The data lives in a PostgreSQL database such as Neon. Import the repository into Vercel and set one
environment variable, `GLIDEPATH_DATABASE_URL`, to the database's connection string.

Leave `GLIDEPATH_REVIEW_KEY` unset to make the public site read-only. The hosted database is filled
from a computer, with the same `glidepath` commands as above, because loading takes several minutes.

## Tests

```sh
cd backend && pip install -e '.[dev]' && pytest
cd frontend && npm ci && npm test
```

The database tests need `GLIDEPATH_TEST_DATABASE_URL`, and erase that database. Rules are tested
on simulated flights with a known fault at a known moment, which real recordings cannot give.
Simulated flights are always labelled as simulated in the dashboard.

GitHub Actions runs the tests, then starts the real containers and checks that a page shows data.
The API reports its own health at `/api/health` and request counts and times at `/metrics`.

## Design choices

- **Aircraft are held out, not flights.** Testing on aircraft the model has never seen shows
  whether it learned approaches or learned particular airframes.
- **The alarm level comes from a separate set of aircraft**, never from the test set.
- **Two kinds of detection.** Limits explain themselves but only find what someone wrote down. The
  model finds the unusual, but cannot say whether it was dangerous.
- **Replays are stored compressed** and sent to the browser as they are, so opening a flight costs
  one database read and no processing.

## What to know before trusting a number

- The published approaches have no target speed. The reference speed is estimated from the last
  200 feet, so a flight that stays fast all the way down hides part of its excess.
- They also have no radio altitude. Height comes from pressure altitude and the airport's
  published elevation, and is uncertain by some tens of feet. Nothing is judged below 100 feet.
- They are sampled once a second, too slowly to measure a hard landing. That rule only works on
  complete recordings.
- Some runways have no glideslope, but the receiver still reports a value. When a fifth of all
  landings on a runway are more than a dot off, that signal is ignored there.
  This caught Washington National's runway 19, where pilots follow the river by eye.
- Aspen stands out for high sink rates partly because its published approach is unusually steep.
- Some limits were chosen for this project. The Limits page says which.
- The reader for complete recordings follows NASA's documented file layout and is tested on
  simulated files. It has not yet been run on a complete NASA recording.

## Data

Flight data: NASA DASHlink, Sample Flight Data, a work of the US Government. NASA removed what
would identify the airline. The labelled set used here was downloaded from a
[public mirror](https://github.com/jungwoo-hong/dashlink-fourclass-mirror), because NASA's server
could not be reached. Its file sizes, shape and variables match NASA's description.
Airports: [OurAirports](https://ourairports.com/data/), public domain. Typeface: B612, made by
Airbus for cockpit screens.
