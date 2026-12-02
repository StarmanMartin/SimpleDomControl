# SimpleDomControl reviewer setup

The review branch contains the [JOSS manuscript](paper.md). The steps below
exercise the bundled SDC demo with a synthetic book and author. The browser
loads an SDC controller, submits its generated Django model form over the
model WebSocket, and saves the book and its author relationship in SQLite.

## Verified revisions

| Component | Version | Commit |
| --- | --- | --- |
| [SimpleDomControl server and demo](https://github.com/StarmanMartin/SimpleDomControl/commit/c419c0f1ac047c516463e3fc6522c8dcab60c643) | 0.171.1 | `c419c0f1ac047c516463e3fc6522c8dcab60c643` |
| [SimpleDomControl JavaScript client](https://github.com/StarmanMartin/SimpleDomControlClient/commit/c4e3ff5ad1adb692f98821775dc9b9f4fbfd69b2) | 0.171.1 | `c4e3ff5ad1adb692f98821775dc9b9f4fbfd69b2` |

Verified on Linux with Python 3.13.2, Node.js 22.21.1, npm 10.9.4,
Django 6.1.4, and Chrome 156. The demo uses an in-memory channel layer
and needs no Redis instance or AI provider credentials.

## Install and start the demo

Run the following from an empty directory in a POSIX-compatible shell.

```sh
git clone --branch joss-review --single-branch https://github.com/StarmanMartin/SimpleDomControl.git server
git clone https://github.com/StarmanMartin/SimpleDomControlClient.git client
git -C server checkout --detach c419c0f1ac047c516463e3fc6522c8dcab60c643
git -C client checkout --detach c4e3ff5ad1adb692f98821775dc9b9f4fbfd69b2

python3.13 -m venv .venv
.venv/bin/python -m pip install ./server

cd server
npm install --install-links ../client
printf 'PYTHON="%s"\n' "$(cd ../.venv/bin && pwd)/python" > Assets/.sdc_python_env
npm run build
../.venv/bin/python manage.py migrate --noinput
../.venv/bin/python manage.py shell -c 'from main_test.models import Author; Author.objects.create(name="Ada Reviewer", age=40)'
../.venv/bin/python manage.py runserver 127.0.0.1:8767 --noreload
```

The `--install-links` option packs the pinned client checkout into
`node_modules`, where its asset build code can resolve the demo's Gulp
dependencies. The build uses the browser bundle checked into the client
repository at the revision above. The demo allows anonymous writes to its
sample models, so run it on the loopback address shown.

## Create and verify a book

1. Open [the book form](http://127.0.0.1:8767/~book-edit).
2. Enter **Instrument notebook** in **Title** and select **Ada Reviewer**
   in **Author**. Focus the title field and press **Enter**.
3. In a second terminal, run the command below from the `server` directory.

```sh
../.venv/bin/python manage.py shell -c 'from main_test.models import Book; b = Book.objects.get(title="Instrument notebook"); assert b.author.name == "Ada Reviewer"; print(b.title, "—", b.author.name)'
```

The command prints `Instrument notebook — Ada Reviewer`. During verification,
Chrome also received the created title on the `/sdc_ws/model/Book` WebSocket.
Stop the demo with **Ctrl+C**.

The [benchmark archive](https://doi.org/10.5281/zenodo.24748031) documents the
separate experimental revisions and includes the run records and analysis scripts.
