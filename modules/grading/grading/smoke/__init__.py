"""The grading smoke test the integration harness calls (FR-C-08; design row 27, T42).

`python -m grading.smoke [--check] [--dry-run]`. The result has the same shape as Video's smoke test,
so the harness reads both alike: the last line of stdout is one JSON object
`{"status": "pass|fail|not run", "steps": [{"name", "status", "detail"}]}`; exit 0 pass, 1 fail,
2 not run. It acts as a mentor would, reads and queues only, and never writes to Moodle.
"""
