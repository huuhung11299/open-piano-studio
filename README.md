# Open Piano Studio (Lớp Đàn)

**English** · [Tiếng Việt](README.vi.md)

**A piano teacher's own lesson site.** Upload the sheet music you wrote as a PDF and send students one link. They can listen, slow it down, loop the hard parts and practise on a computer keyboard, with no account.

![A lesson page](docs/demo.png)

## Features

- Reads notes from PDFs exported by MuseScore, with a cursor that follows the music on the page.
- Speed from 30 to 130%, each hand on its own, looping over chosen measures.
- Wait-for-the-right-note practice with [keyboard-piano](https://github.com/huuhung11299/keyboard-piano).
- Songs grouped by class. Each class has a private link you can replace at any time.
- Your own site name, logo and colour. Several teachers can share one server without seeing each other's songs.
- No student tracking, only a count of how often songs are opened.

The interface is in English and Vietnamese. Each teacher picks what students see, and anyone can switch.

## Install

Requires Python 3.12+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m lopdan teacher anna "Anna's Piano Class"   # creates a teacher, prints the password
.venv/bin/python -m lopdan run --port 8080                    # starts the server
```

Open http://127.0.0.1:8080. Run `teacher` again with the same username to reset the password.

To put it online, run it behind an HTTPS proxy (Caddy, nginx, Cloudflare Tunnel) and set:

| Variable | Purpose |
|---|---|
| `LOPDAN_DATA` | Data folder, `./data` by default. Backing up this folder is enough |
| `LOPDAN_LANG` | Default language, `en` or `vi` (`en` if unset) |
| `LOPDAN_HTTPS=1` | Send the login cookie over HTTPS only |
| `LOPDAN_PROXY=1` | Trust the client address sent by the proxy. Only enable it when there really is one |

## Limitations

- Playback needs a PDF exported from notation software; MuseScore is the only one tested. Scans and photos are view-only.
- Repeats and first/second endings are followed. D.S., D.C. and Coda jumps are not.
- Very dense scores may have a few misread measures. The teacher page shows how reliable the reading is.
- 20 MB and 40 pages per file.

## Tests

`cd test && npm install && node e2e.mjs <MuseScore sheet.pdf>` (needs Chrome).

## License

[AGPL-3.0](LICENSE): use it, change it, run a business on it; if you offer a modified version over a network, you must publish its source. Piano sound: [Salamander Grand Piano](lopdan/static/piano/LICENSE.txt) by Alexander Holm, CC BY 3.0. `keyboard-piano.js` is MIT.

Teachers are responsible for having the right to use the sheets they upload.
