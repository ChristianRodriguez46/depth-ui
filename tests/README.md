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
| Try it by hand | `python tests/backend.py`, then open the address it prints. Ctrl+C stops it. It listens on port 4395, and says so if it already runs there |
| Check it | `python tests/check.py backend`, with the tools in `requirements.txt` |
| Save a picture of every situation | `uv run --with playwright==1.66.1 python tests/backend.py --pictures <folder>` |

Several local pages can share the one started by hand. Each names its own space, such as `?space=menu-check`, and sees only its own rows. A page from another origin may call it only when that exact origin is in `SHARED_ORIGINS` in `backend.py`, or was given with `--allow`, which takes `http://127.0.0.1:<port>` or `http://localhost:<port>` and counts only for the backend it starts. Nothing is written to disk, and whoever starts it stops it.

A new situation is one row in `SITUATIONS`. The page, the checks and the pictures all read that table, and `SENTENCES` above it holds the words the server and the page share.

A new endpoint is one row in `ROUTES` in `backend.py`, and its method is then allowed. A path may end in a number: `("DELETE", "/api/orders/{number}")`, and the function reads `ask.number`.

Add these to the end of an endpoint's address to try what goes wrong: `?wait=800` holds the answer back that many milliseconds, `?answer=401` refuses, `?answer=500` fails and saves nothing, and `?answer=drop` saves and then closes the connection without an answer. `POST /api/uploads?name=a.txt` takes a file itself as its body, and keeps only its name and size.
