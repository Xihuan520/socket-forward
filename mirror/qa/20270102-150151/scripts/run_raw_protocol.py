#!/usr/bin/env python3
"""Deterministic raw-socket probe of the actual server binary.

Uses the intended legacy framing (ASCII chunk count, short gap, then payload)
with a conservative 100ms gap, and searches the byte stream for the payload.
Only loopback ephemeral ports are used.
"""
import json, os, socket, subprocess, sys, time, pathlib, signal

OUT=pathlib.Path(os.environ.get("QA_OUT",".")); BIN=os.environ["QA_SERVER_BIN"]
LOG=OUT/"logs/scenarios/raw-broadcast-server.log"
def free():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
port=free(); env=os.environ.copy(); env.update(SF_BIND_IP="127.0.0.1",SF_PORT=str(port))
log=open(LOG,"wb"); srv=subprocess.Popen([BIN],cwd=str(pathlib.Path(BIN).parent.parent),
    env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
res={"scenario":"raw-framing-broadcast-100ms-gap","messages":[]}
try:
    end=time.time()+5
    while time.time()<end:
        try: socket.create_connection(("127.0.0.1",port),0.5).close(); break
        except OSError: time.sleep(.1)
    a=socket.create_connection(("127.0.0.1",port)); b=socket.create_connection(("127.0.0.1",port))
    a.settimeout(3); b.settimeout(3); time.sleep(.5)
    buf=b""
    for i in range(3):
        tok=f"RAW{port}{i}".encode()
        a.sendall(str(1).encode()); time.sleep(.1); a.sendall(tok)
        deadline=time.time()+4
        while tok not in buf and time.time()<deadline:
            try:
                chunk=b.recv(8192)
                if not chunk: break
                buf+=chunk
            except socket.timeout: break
        ok=tok in buf
        res["messages"].append({"token":tok.decode(),"received":ok})
    res["pass"]=all(m["received"] for m in res["messages"])
    res["observed_bytes"]=len(buf)
    res["server_alive_after"]=srv.poll() is None
    a.close(); b.close()
finally:
    if srv.poll() is None:
        os.killpg(os.getpgid(srv.pid),signal.SIGTERM)
        try: srv.wait(timeout=3)
        except subprocess.TimeoutExpired: os.killpg(os.getpgid(srv.pid),signal.SIGKILL)
    log.close()
(OUT/"raw-protocol-results.json").write_text(json.dumps(res,ensure_ascii=False,indent=2))
print(json.dumps(res,ensure_ascii=False,indent=2))
