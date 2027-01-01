# Tests

`check.py` runs the browser checks and `unit/` holds the unit tests. CONTRIBUTING.md, in the folder above, says how to run both.

## The test backend

A small server and a sample bakery, for watching the parts work with real endpoints. It tests this library, not other people's backends, and it is never released.

| File | What is in it |
| --- | --- |
| `backend.py` | The server, its routes and the command |
| `backend_data.py` | The database in memory and the table of situations |
| `backend_page.html` | The page, made with Depth UI |

| To | Run |
| --- | --- |
| Try it by hand | `python tests/backend.py`, then open the address it prints. Ctrl+C stops it |
| Check it | `python tests/check.py backend`, with the tools in `requirements.txt` |
| Save a picture of every situation | `uv run --with playwright==1.66.1 python tests/backend.py --pictures <folder>` |

A new situation is one row in `SITUATIONS`. The page, the checks and the pictures all read that table.

Add these to the end of an endpoint's address to try what goes wrong: `?wait=800` holds the answer back that many milliseconds, `?answer=401` refuses, `?answer=500` fails and saves nothing, and `?answer=drop` saves and then closes the connection without an answer.
