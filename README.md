# Vibration Trend Classification and Onset Estimation

Live on make.fun — bounty `u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08` ($20, winner-take-all, free entry) — entry by **rekki007** — repo [REKKI007/vibration-trend-classification](https://github.com/REKKI007/vibration-trend-classification).

Referral: https://make.fun/r/06fpcnax

A small, dependency-free Python program (standard library only) that reads
an irregularly sampled vibration series and classifies its trend —
`sustained_rise`, `step_stable`, `spike_recovery`, `no_change`, or
`insufficient_data` — and estimates the onset time of a genuine change.

## How it works

- Works in log-amplitude space with running medians, so heavy-tailed and
  correlated noise, daily/weekly cycles, and isolated sensor glitches do
  not move the baseline.
- Inactive floor readings (far below the active level) are excluded from
  the active-set rules; a gradual ramp is rescued by a chain-restore, so
  a real rise is never mistaken for floor.
- Rules A/B/C from the brief are applied literally on the active set
  (fewer than 15 active readings, active span under 14 days, or a clear
  departure only at the very end with 2–5 elevated readings).
- A change must be confirmed: at least 6 readings before onset spanning
  at least 10 days, and at least 7 at/after onset spanning at least
  14 days. Restart transients and unconfirmed wiggles are ignored.
- Step vs rise is decided by transition width and a two-model SSE
  comparison (two constants vs constant + linear); a spike needs a
  multi-reading, multi-day elevation that then recovers toward baseline.
  Onset is the fitted breakpoint (step/rise) or the start of the
  elevated run (spike).

## Run

`main.py` reads one JSON line `{"timestamps": [...], "values": [...]}` from
a `.in` file in `MAKEFUN_INPUT_DIR` (default `/input`) and writes one JSON
line `{"label": ..., "onset_time": ...}` to the `.out` file with the same
stem in `MAKEFUN_OUTPUT_DIR` (default `/output`).

```sh
python3 main.py
```

See `NOTES.md` for the analysis of the public examples, the design, and
the test results.
