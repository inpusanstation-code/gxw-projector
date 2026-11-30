import json
import socket
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
c = socket.create_connection(("127.0.0.1", 4849))
f = c.makefile("rwb")


def ask(req):
    f.write((json.dumps(req) + "\n").encode()); f.flush()
    return json.loads(f.readline())


r = ask({"since": 0})
e = r["ext"]
print("clients", r["clients"], "aliases", r["aliases"], "seq", r["seq"], "ext", len(e))
print("D1012", e.get("D1012"), "D2012", e.get("D2012"))
s0 = r["seq"]
time.sleep(3)
r = ask({"since": s0})
print("3초 동안 Factory IO가 쓴 것:", len(r["ext"]), "seq", r["seq"], dict(list(r["ext"].items())[:10]))
