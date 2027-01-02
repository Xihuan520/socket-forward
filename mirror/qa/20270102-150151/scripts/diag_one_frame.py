import socket,subprocess,os,time,signal,pathlib,json
OUT=pathlib.Path(os.environ["QA_OUT"]); BIN=os.environ["QA_SERVER_BIN"]
s=socket.socket(); s.bind(("127.0.0.1",0)); port=s.getsockname()[1]; s.close()
env=os.environ.copy(); env.update(SF_BIND_IP="127.0.0.1",SF_PORT=str(port))
log=open(OUT/"logs/diag-one-frame.log","wb")
p=subprocess.Popen([BIN],cwd=str(pathlib.Path(BIN).parent.parent),env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
try:
    end=time.time()+5
    while time.time()<end:
        try: socket.create_connection(("127.0.0.1",port),.3).close(); break
        except OSError: time.sleep(.1)
    c=socket.create_connection(("127.0.0.1",port))
    payload=b"HELLO"
    c.sendall(str(len(payload)).encode()); time.sleep(.2); c.sendall(payload)
    time.sleep(1.0)
    rc=p.poll()
    print("server rc after one frame:",rc, "(SIGABRT=-6)" if rc==-6 else "")
    c.close()
finally:
    if p.poll() is None:
        os.killpg(os.getpgid(p.pid),signal.SIGKILL)
    log.close()
print(pathlib.Path(OUT/"logs/diag-one-frame.log").read_text(errors="replace"))
