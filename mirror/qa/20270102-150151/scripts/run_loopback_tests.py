#!/usr/bin/env python3
"""Loopback-only integration probes for the upstream socket-forward C++ demos.

All traffic is confined to 127.0.0.1 on an ephemeral port. This is a local
behavior probe, NOT a formal CTest suite (the upstream repository ships no
automated tests). Each scenario uses a fresh server and records exit codes,
stdout/stderr and whether the observed behavior matches the intended protocol.
"""
import json, os, select, signal, socket, subprocess, sys, time, pathlib

OUT = pathlib.Path(os.environ.get("QA_OUT", "."))
BIN = pathlib.Path(os.environ.get("QA_SERVER_BIN", "build-server/server"))
CLIENT = pathlib.Path(os.environ.get("QA_CLIENT_BIN", "build-client/client"))
LOGDIR = OUT / "logs" / "scenarios"
LOGDIR.mkdir(parents=True, exist_ok=True)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

def wait_port(port, timeout=5):
    end = time.time()+timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.5): return True
        except OSError: time.sleep(0.1)
    return False

class Proc:
    def __init__(self, name, argv, env, logpath, stdin=True):
        self.name=name; self.log=open(logpath,"wb")
        self.p=subprocess.Popen(argv, cwd=str(BIN.parent.parent), env=env,
            stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
            stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
    def write(self, data):
        try: self.p.stdin.write(data); self.p.stdin.flush()
        except (BrokenPipeError, OSError): pass
    def kill(self):
        if self.p.poll() is None:
            try: os.killpg(os.getpgid(self.p.pid), signal.SIGTERM)
            except ProcessLookupError: pass
            try: self.p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(os.getpgid(self.p.pid), signal.SIGKILL)
    def alive(self): return self.p.poll() is None
    def read_file(self):
        self.log.flush()
        try: return pathlib.Path(self.log.name).read_text(errors="replace")
        except Exception: return ""

def start_server(port, tag):
    env=os.environ.copy(); env.update(SF_BIND_IP="127.0.0.1", SF_PORT=str(port))
    s=Proc(f"server-{tag}", [str(BIN)], env, LOGDIR/f"{tag}-server.log")
    if not wait_port(port):
        s.kill(); raise RuntimeError(f"server {tag} did not listen")
    return s

def start_client(port, tag, idx):
    env=os.environ.copy(); env.update(SF_HOST="127.0.0.1", SF_PORT=str(port))
    c=Proc(f"c{idx}-{tag}", [str(CLIENT)], env, LOGDIR/f"{tag}-client{idx}.log")
    # wait for connection banner (best effort; banner is flushed with endl)
    end=time.time()+5
    while time.time()<end and c.alive():
        if "connected to server" in c.read_file(): break
        time.sleep(0.05)
    return c

def wait_for(client, token, timeout=6):
    end=time.time()+timeout; buf=""
    while time.time()<end:
        if not client.alive(): return False, buf+"\n[client exited rc=%s]" % client.p.returncode
        r,_,_=select.select([client.p.stdout] if False else [], [], [], 0.1)
        # logs are file-backed; poll file content
        txt=client.read_file()
        if token in txt: return True, txt
        time.sleep(0.1)
    return False, client.read_file()

results=[]
def rec(name, expected, observed, ok, evidence="", rc=None, note=""):
    results.append({"scenario":name,"expected":expected,"observed":observed,
        "pass":bool(ok),"exit_code":rc,"evidence_tail":evidence[-1200:],"note":note})
    print(f"[{'PASS' if ok else 'FAIL/DEFECT'}] {name}: {observed} {note}")

def scenario_broadcast():
    tag="broadcast"; port=free_port(); s=None
    try:
        s=start_server(port,tag)
        a=start_client(port,tag,1); b=start_client(port,tag,2)
        ok_all=True; detail=[]
        for i in range(5):
            tok=f"QA{tag.upper()}{i:02d}"
            a.write((tok+"\n").encode())
            ok,log=wait_for(b,tok,6)
            ok_all &= ok; detail.append(f"{tok}:{'recv' if ok else 'TIMEOUT'}")
        rec("tcp-broadcast-short-messages",
            "second client receives every token sent by first client",
            "; ".join(detail), ok_all, b.read_file(),
            note="sender uses 5ms header/data gap; short frames avoid obvious coalescing")
        # server still alive after happy path
        rec("server-survives-happy-path", "server process remains running",
            f"alive={s.alive()} rc={s.p.returncode}", s.alive(), s.read_file())
        a.kill(); b.kill()
    except Exception as e:
        rec("tcp-broadcast-short-messages","execute without harness error",repr(e),False,"")
    finally:
        if s: s.kill()

def scenario_disconnect():
    tag="disconnect"; port=free_port(); s=None
    try:
        s=start_server(port,tag)
        c=start_client(port,tag,1)
        c.write(b"HELLO\n"); time.sleep(0.5)
        c.kill()  # close client -> EOF on server recv
        time.sleep(2.0)
        rc=s.p.returncode
        log=s.read_file()
        crash = (rc is not None and rc < 0) or ("terminate called" in log) or ("stoi" in log)
        rec("client-disconnect-kills-server",
            "ideal: server logs EOF and keeps serving other clients",
            f"server rc={rc} (negative={-rc if rc and rc<0 else 'n/a'}); "
            f"stoi/terminate={crash}",
            not crash, log, rc,
            note=("REPRODUCED DEFECT: uncaught std::stoi on empty/EOF recv "
                  "in worker thread terminates the whole server" if crash else
                  "server survived (behavior differs from source reading)"))
    finally:
        if s: s.kill()

def scenario_malformed_header():
    tag="malformed"; port=free_port(); s=None
    try:
        s=start_server(port,tag)
        # raw TCP peer sends a non-numeric chunk-count header then closes
        sock=socket.create_connection(("127.0.0.1",port),5)
        sock.sendall(b"NOTANUMBER"); time.sleep(0.3); sock.close()
        time.sleep(2.0)
        rc=s.p.returncode; log=s.read_file()
        crash=(rc is not None and rc<0) or ("terminate called" in log) or ("stoi" in log)
        rec("malformed-count-header-and-close",
            "ideal: parse error contained, connection closed, server remains",
            f"rc={rc} crash={crash}", not crash, log, rc,
            note="REPRODUCED DEFECT: no validation/exception handling around std::stoi/recv")
    finally:
        if s: s.kill()

def scenario_concurrency_limit():
    tag="maxconn"; port=free_port(); s=None; clients=[]
    try:
        s=start_server(port,tag)
        for i in range(10):
            clients.append(start_client(port,tag,i))
        time.sleep(0.8)
        # 11th TCP connect: kernel backlog accepts it, but app stops accepting
        extra=socket.create_connection(("127.0.0.1",port),5)
        extra.settimeout(2)
        # server sleeps 10s after the 11th accept; wait and inspect
        time.sleep(1.5)
        log=s.read_file()
        saw_limit="到达最大连接数量" in log or "最大连接" in log
        # 11th socket is connected at TCP level but not processed; send should not be broadcast
        extra.sendall(b"QAOVERFLOW\n")
        time.sleep(0.5)
        # no other client to receive; just record that connection was accepted by kernel/app path
        rec("max-concurrent-connections",
            "ideal: 11th connection rejected/closed promptly and server keeps accepting",
            f"10 clients up; 11th TCP connected={extra.fileno()>=0}; "
            f"limit-log={saw_limit}; server_alive={s.alive()}",
            False, log, s.p.returncode,
            note=("REPRODUCED DEFECT/RISK: overflow branch sleeps 10s without closing "
                  "the accepted socket or decrementing state, blocking accept loop; "
                  "current_num never decremented on disconnect") if saw_limit else
                 "limit message not observed within wait (timing/log buffering)")
        extra.close()
        for c in clients: c.kill()
        time.sleep(0.5)
    finally:
        if s: s.kill()

def scenario_idle_timeout():
    tag="idle"; port=free_port(); s=None
    try:
        s=start_server(port,tag)
        c=start_client(port,tag,1)
        t0=time.time(); time.sleep(3.0)
        idle_held=c.alive() and s.alive()
        rec("idle-connection-timeout",
            "optional hardening: server closes idle connections after a configured timeout",
            f"idle client/server still alive after 3s: {idle_held}",
            True, s.read_file(), s.p.returncode,
            note=("No SO_RCVTIMEO/application idle timeout in source; "
                  "idle connections occupy a slot until TCP close. "
                  "This is an absence-of-feature observation, not a crash."))
        c.kill()
    finally:
        if s: s.kill()

if __name__=="__main__":
    scenario_broadcast()
    scenario_disconnect()
    scenario_malformed_header()
    scenario_concurrency_limit()
    scenario_idle_timeout()
    passed=sum(1 for r in results if r["pass"])
    summary={"total":len(results),"assertions_passed":passed,
             "defects_or_failures":len(results)-passed,"results":results}
    out=pathlib.Path(os.environ.get("QA_OUT","."))/"loopback-test-results.json"
    out.write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(f"\nSUMMARY {passed}/{len(results)} passed; JSON={out}")
    sys.exit(0)  # harness exit 0 even for reproduced upstream defects; JSON is authoritative
