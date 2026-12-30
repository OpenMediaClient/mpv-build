#!/usr/bin/env python3
"""Check the installed libmpv profile and actual HTTPS reads on loopback."""
import ctypes as ct
import http.server
import io
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import wave


def bind(lib, name, result, *arguments):
    fn = getattr(lib, "mpv_" + name)
    fn.restype = result
    fn.argtypes = arguments
    return fn


def play(lib, url, ca):
    ptr, string, integer = ct.c_void_p, ct.c_char_p, ct.c_int
    handle = bind(lib, "create", ptr)()
    if not handle:
        raise RuntimeError("mpv_create failed")
    try:
        options = {"ao": "null", "vo": "null", "pause": "yes", "ytdl": "no", "network-timeout": "2",
                   "stream-lavf-o": "reconnect=1,reconnect_streamed=1,reconnect_on_network_error=1,"
                                    "reconnect_on_http_error=503,reconnect_delay_max=600,reconnect_delay_total_max=2"}
        if ca:
            options["tls-ca-file"] = str(ca)
        option = bind(lib, "set_option_string", integer, ptr, string, string)
        for key, value in options.items():
            if option(handle, key.encode(), value.encode()) < 0:
                raise RuntimeError(f"mpv rejected {key}")
        if bind(lib, "initialize", integer, ptr)(handle) < 0:
            raise RuntimeError("mpv_initialize failed")
        get = bind(lib, "get_property", integer, ptr, string, integer, ptr)
        verify = integer()
        if get(handle, b"options/tls-verify", 3, ct.byref(verify)) < 0 or not verify.value:
            raise RuntimeError("libmpv did not enable tls-verify by default")
        cmd = bind(lib, "command", integer, ptr, ct.POINTER(string))
        if cmd(handle, (string * 3)(b"loadfile", url.encode(), None)) < 0:
            raise RuntimeError("loadfile failed")
        wait = bind(lib, "wait_event", ct.POINTER(integer), ptr, ct.c_double)
        for _ in range(128):
            event = wait(handle, 5)[0]
            if event in (7, 8):  # MPV_EVENT_END_FILE, MPV_EVENT_FILE_LOADED
                return event == 8
            if event == 0:
                break
        raise RuntimeError("no load result")
    finally:
        bind(lib, "terminate_destroy", None, ptr)(handle)


class Server(http.server.HTTPServer):
    connections = 0

    def get_request(self):
        self.connections += 1
        return super().get_request()


class Media(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requested = True
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(self.server.audio)))
        self.end_headers()
        self.wfile.write(self.server.audio)


def check(lib, directory, trusted, matches):
    cert, key = directory / "leaf.pem", directory / "leaf.key"
    san = "IP:127.0.0.1" if matches else "DNS:wrong.invalid"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                    "-subj", "/CN=loopback", "-addext", f"subjectAltName={san}",
                    "-keyout", key, "-out", cert], check=True, stderr=subprocess.PIPE)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", ""))
        wav.writeframes(bytes(16000))
    with Server(("127.0.0.1", 0), Media) as server:
        server.audio = data.getvalue()
        server.requested = False
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            loaded = play(lib, f"https://127.0.0.1:{server.server_port}/test.wav", cert if trusted else None)
        finally:
            server.shutdown()
            thread.join()
        expected = trusted and matches
        if not expected and server.connections != 1:
            raise RuntimeError(f"certificate rejection made {server.connections} connections")
        if loaded != expected or server.requested != expected:
            raise RuntimeError(f"{trusted=} {matches=} {loaded=} HTTP request sent={server.requested}")
        print(f"libmpv TLS {trusted=} {matches=} {loaded=} OK")


if __name__ == "__main__":
    player = ct.CDLL(sys.argv[1])
    with tempfile.TemporaryDirectory() as tmp:
        for trusted, matches in [(False, True), (True, False), (True, True)]:
            check(player, Path(tmp), trusted, matches)
