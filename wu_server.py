"""Local web form for the offline Wu-Tang name clone (stdlib only, nothing leaves this machine).

    python wu_server.py               # http://127.0.0.1:8000/
    python wu_server.py --port 8080 --host 0.0.0.0

Same endpoint and field as the original (POST /inickgenwuname.php, field "realname"), and the
result block uses the original markup, so wu_probe.extract_name() reads this page too.
"""
from __future__ import annotations

import argparse
import html
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from wu_name import wu_name_bytes

ENDPOINT = "/inickgenwuname.php"
MAX_BODY = 64 * 1024

_PAGE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wu-Tang Name Generator — clone local</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #111; color: #eee; margin: 0;
         min-height: 100vh; display: flex; align-items: center; justify-content: center; }}
  main {{ background: #1c1c1c; border: 2px solid #f2c200; border-radius: 12px; padding: 2rem 2.5rem;
         max-width: 32rem; width: 90%; text-align: center; }}
  h1 {{ color: #f2c200; margin-top: 0; letter-spacing: .05em; }}
  input[type=text] {{ font-size: 1.1rem; padding: .5rem .7rem; width: 70%; border-radius: 6px;
                      border: 1px solid #555; background: #000; color: #fff; }}
  input[type=submit] {{ font-size: 1.1rem; padding: .5rem 1rem; margin-top: .8rem; border: 0;
                        border-radius: 6px; background: #f2c200; color: #000; font-weight: bold;
                        cursor: pointer; }}
  .result {{ margin-top: 1.8rem; line-height: 1.6; }}
  .result font[size="2"] {{ display: block; font-size: 2rem; color: #f2c200; margin-top: .3rem; }}
  footer {{ margin-top: 1.8rem; font-size: .8rem; color: #888; }}
</style>
</head>
<body>
<main>
<h1>WU-TANG NAME GENERATOR</h1>
<form action="{endpoint}" method="POST">
  <input type="text" name="realname" value="{value}" placeholder="Ton nom complet" autofocus>
  <br><input type="submit" value="Enter the Wu-Tang" name="Submit">
</form>
{result}
<footer>Clone hors ligne (wu_name.py) : aucune requête n'est envoyée à mess.be.</footer>
</main>
</body>
</html>
"""

_RESULT = (
    '<div class="result"><center><b><font class=normalText>{echo}</b> from this day forward <br>'
    'you will also be known as </center><center><b><font size=2>{name}</b></font></center></div>'
)


def render_page(realname: str | None = None) -> bytes:
    """The form; with a submitted name, the form plus the result block."""
    result = ""
    if realname is not None:
        name = wu_name_bytes(realname).decode("cp1252")   # words as served: "first\n last\n"
        result = _RESULT.format(echo=html.escape(realname), name=html.escape(name))
    return _PAGE.format(endpoint=ENDPOINT, value=html.escape(realname or ""), result=result).encode("utf-8")


class WuHandler(BaseHTTPRequestHandler):
    server_version = "wu-clone/1.0"

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if urllib.parse.urlsplit(self.path).path in ("/", "/index.html", ENDPOINT):
            self._send(200, render_page())
        else:
            self._send(404, b"Not found")

    def do_POST(self) -> None:
        if urllib.parse.urlsplit(self.path).path != ENDPOINT:
            self._send(404, b"Not found")
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._send(413, b"Request too large")
            return
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        fields = urllib.parse.parse_qs(body, keep_blank_values=True)
        self._send(200, render_page(fields.get("realname", [""])[0]))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), WuHandler)
    print(f"Wu-Tang clone: http://{args.host}:{args.port}/  (Ctrl+C pour arrêter)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
