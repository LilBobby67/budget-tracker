# Performance baseline

Reproduce with `python tools/benchmark.py` (5 years of history, 200 entries per month).

Measured on Windows AMD64, Python 3.15.2:

| Operation | Median | Max |
|---|---|---|
| Start-up (data load) | 1.8 ms | 2.1 ms |
| Add an entry (locked, journalled save plus snapshot) | 6.1 ms | 9.4 ms |
| `compute_summary` (data behind every redraw) | 0.1 ms | 0.1 ms |
| Year analytics | 1.6 ms | 29.6 ms |
| Full backup export | 41.4 ms | 43.6 ms |

These cover the data layer only. Widget construction and painting, and Android hardware, are not measured.
Nothing here justifies optimising yet.
