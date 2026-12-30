# Original Open-Meteo weather for the smoke window, October 2026

Daily weather for the 16 metro regions, 2022-12-19 to 2024-06-30, one file per region. The
manifest records their retrieval on 2026-10-09.

These are the only daily records left of the weather before Open-Meteo revised it, and they
can no longer be downloaded. The full-period October files, which the main weather-based
results used, were not kept. The `weather_drift` experiment compares the files here with the
revised ones in `provenance/open_meteo_2026_rebuild/` and writes
`results/tables/ablation_weather_drift.csv`.

## Source and terms

Weather data by [Open-Meteo.com](https://open-meteo.com/), from its historical weather API
with the ERA5 model. ERA5 is a reanalysis by ECMWF for the Copernicus Climate Change
Service. The data is provided under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files hold the API's values
unchanged; only response fields that vary on every call (such as the generation time) were
left out.

## Checksums (SHA-256)

Computed from the files in this folder. Every one matches `provenance/manifest.csv`.

| File | SHA-256 |
|---|---|
| `weather_albany_2022-12-19_2024-06-30.json` | `03d75a1348b21e458c955662e7e08bc48fa0c71fbf9dcac3627efe417c6c02fc` |
| `weather_batavia_2022-12-19_2024-06-30.json` | `f2282a4d9a6f7cf66dbf060bb2e371a0319f26f158074f2191d58ba523d540de` |
| `weather_binghamton_2022-12-19_2024-06-30.json` | `a142a5951b725f3d8b85aa46baa684d5021ce3ae2826f7fd6a948962c6fd7ee9` |
| `weather_buffalo_2022-12-19_2024-06-30.json` | `95c1127392f7daa3c4355b966d64135bf7d7af313778cf35ab28fb996544609e` |
| `weather_dutchess_2022-12-19_2024-06-30.json` | `21a0460be59b519f11bbb83e30acc3f6aa2e0cd68d10f5b79faf055fd2ad8d87` |
| `weather_elmira_2022-12-19_2024-06-30.json` | `e0620902aca17606a56dbf5e15373ffcb37e3d01f460083fc6b1c594b09c5749` |
| `weather_glens_falls_2022-12-19_2024-06-30.json` | `a1d6fc135acdaa5025759eeed6980ff3f9f3e3c955f82ebcb64aed4fad0ab277` |
| `weather_ithaca_2022-12-19_2024-06-30.json` | `8b59ca2c4a04387a529b6d88191b3f291daaf0b105603ad386dbef9d4c0d091e` |
| `weather_kingston_2022-12-19_2024-06-30.json` | `8623726fdc61306bbd5642469ddcd331bcc8ebe6422d1edca4340f3fed80e24a` |
| `weather_nassau_2022-12-19_2024-06-30.json` | `df11101d4902a38b411e15fdc6e301fe3be5c371b27ba783f0cc8a967514a2be` |
| `weather_new_york_city_2022-12-19_2024-06-30.json` | `a06c44d5ce863a17b1fcdded9dec11d5eea85ca00bdfc1fca2e36c805449c5e9` |
| `weather_rochester_2022-12-19_2024-06-30.json` | `4ef037eb72cc78f7ecb757d41b2b45d95dabed830c6568725710c117763fd363` |
| `weather_syracuse_2022-12-19_2024-06-30.json` | `1daea68692f6f35a0a1a58ac3cedfcc886aabd275224c0d1cf4db5894fc1eb63` |
| `weather_utica_2022-12-19_2024-06-30.json` | `4906088396617dea47d1f1acf95231140471463cc3341a9a4919173e74d73989` |
| `weather_watertown_2022-12-19_2024-06-30.json` | `08593a9dbf97eeb951562be7f2035b92ffccdb80547f93439cee0a4a08f8d688` |
| `weather_white_plains_2022-12-19_2024-06-30.json` | `b49519c62f516fee7c332ea0818451223743626a7cd23602a844707d63cb3088` |
