# Revised Open-Meteo weather, December 2026

Daily weather for the 16 metro regions, 2016-12-19 to 2025-12-31, one file per region.
Retrieved on 2026-12-28, between 20:38 and 20:41 UTC, when the full warehouse was rebuilt.

## What these files are, and are not

- **The main weather-based results of the paper did not use these files.** They used the
  versions retrieved on 2026-10-09. Open-Meteo has revised its values since, and the
  full-period October versions can no longer be downloaded. Rebuilding from the files here
  does not reproduce those results exactly.
- **These files are the inputs to the weather sensitivity check** (`weather_sensitivity`) and
  to the rebuilt warehouse used for the design ablation (`design_ablation`).
- The differences from the original snapshot are recorded in the weather drift table,
  `results/tables/ablation_weather_drift.csv`. The October files that survive cover a shorter
  window and are in `provenance/open_meteo_2026_october_smoke/`.

## Source and terms

Weather data by [Open-Meteo.com](https://open-meteo.com/), from its historical weather API
with the ERA5 model. ERA5 is a reanalysis by ECMWF for the Copernicus Climate Change
Service. The data is provided under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The files hold the API's values
unchanged; only response fields that vary on every call (such as the generation time) were
left out.

## Checksums (SHA-256)

The revised checksums were computed from the files in this folder. The October checksums are
those in `provenance/manifest.csv`, which still describes the original snapshot, so the two
differ for every file.

| File | Revised file (this folder) | October file (manifest) |
|---|---|---|
| `weather_albany_2016-12-19_2025-12-31.json` | `46ae2bb62a5f75e1ab964dc146d91d7f5d561ab79828ab0bdb42f8947a31380b` | `9dadd3da01927819a5eb3a7e2fdb498402342c73bcc246f06f67c46cbcd2d6e2` |
| `weather_batavia_2016-12-19_2025-12-31.json` | `ae2271c8cd807677ad088d229d2d44705abd9746c69426fb59da682b0b597cf5` | `a0b194ce561bd2203bbbb68adc48fc3a845be3c0d29afe9fa1dca2d664d68782` |
| `weather_binghamton_2016-12-19_2025-12-31.json` | `d8b437c5272246f1f2be444a0f0569ee7db279fb6a8554a9d96d5396d7590746` | `a98efcd2f29feffc8cfb6e6b73a958667a7d5337819a2c1f3d6f90783889217c` |
| `weather_buffalo_2016-12-19_2025-12-31.json` | `08d3cf7500142765b8494ae2c5b9de51086d93effc7343f8cfa7ad7ef7d5cd78` | `893e3e0ad10120f2e97a6ae10e1dfa2943dc5f417de3e63bd930acba896353e1` |
| `weather_dutchess_2016-12-19_2025-12-31.json` | `f93e6d595633975ab7bdd68011ef86ac6e99203e83c3808c880eae298e633da2` | `fac1766c4d1b567ebf162a1a038cf23a7ca960a9fd8f433c976227829b9ebb31` |
| `weather_elmira_2016-12-19_2025-12-31.json` | `107bcba2e092b56a512bd67d93574698b3ee87d91cf5715ef84409f729dcf039` | `dae8b2d6c69750ca89e4484d14c752c11c01d009c9e13b923e1202522cd100cf` |
| `weather_glens_falls_2016-12-19_2025-12-31.json` | `d42c806ef8e6b9e08e1f5d2a63da743b48268663cff0c3760699525835433d70` | `5b94acf53e2755de36ea0621041bdb35f772a099adc806fbca3c957975b111e4` |
| `weather_ithaca_2016-12-19_2025-12-31.json` | `923eb76eeb0a91d1cf2f27939c703b020e8617a63c90aeb40cdacbaa0ffe401b` | `6935737f2e3bf1e1e3cdd88c0845f6b44e2323f0fc86df58a30de473f8001141` |
| `weather_kingston_2016-12-19_2025-12-31.json` | `08b2a331a06a245c31d2dcf6e401ef2596f642593b7ed961b35e5fd58a28b692` | `f68b75f97914df7d397765eee689fa5ff5d0b88fd5074f3e06d2536baaf3d7cf` |
| `weather_nassau_2016-12-19_2025-12-31.json` | `394efcf37f19e406afb6a652914cf254df6c0295519467fdd0a60475849e0fd1` | `e00d80ee2a6458d8ec38b0a2b5e5359a6fe79a83f915434694c7d7d61c1171bf` |
| `weather_new_york_city_2016-12-19_2025-12-31.json` | `8f4b337c602a23b18128c016ee5afca5e5aec095559ccace636191aa3bdc177b` | `6ccad547b108793423212c9d7029aaf27cd975dd0252879ffbaf4f6d4d9dd958` |
| `weather_rochester_2016-12-19_2025-12-31.json` | `e5d66c6fa9bfd18fbe2dd95ce93e8d5d3fe7cf0884f98c028e25ae25babe80f5` | `dbe2c043116686a8203bbe779753318993452c01899b1108db735f07a5444eb4` |
| `weather_syracuse_2016-12-19_2025-12-31.json` | `ff6f27e238d142e4af3a52fc39815f833db2209ee065e2495fb1f92d99573b99` | `9153195b19e502cb9934a0ccdfdfd6517e61f5768c832961f5dd562af6da8582` |
| `weather_utica_2016-12-19_2025-12-31.json` | `9c93c39e8d90dab1b57ad52b6314e1d90b788d8171b51da89b5e281f67789c8c` | `8363bba808bedd074a20d9fda3598b9c0818afc3a56c5fa70223644d00b692b4` |
| `weather_watertown_2016-12-19_2025-12-31.json` | `9bc4c3e1c7da93efd856d9f6466c01f16e82e9893aa61608e7428393f0ab62dd` | `a3204b2a39d6dae2a2c33d25a0622918206fb5c4de8079de5f3f4f796643175f` |
| `weather_white_plains_2016-12-19_2025-12-31.json` | `b415a9952b0e8393fe4cfb27526b8d361d44d2de17341304d103237179368847` | `acb9b0a811a2e7041db73e1ba96284b566ec501be52322925681fb1ec491ce30` |
