"""Opt-in rootless Podman runner. No host paths, inherited secrets, or network."""
import os,re,json,shutil,subprocess,selectors,time,secrets
from pathlib import Path
MAX_CODE=24000
MAX_OUTPUT=32768
def config():
    image=os.getenv("MAY_SANDBOX_IMAGE","")
    if os.getenv("MAY_SANDBOX_ENABLED","0")!="1" or os.geteuid()==0:return None
    # Operator pins a local image by immutable image ID; do not pull at runtime.
    if not re.fullmatch(r"sha256:[a-f0-9]{64}",image):return None
    binary=shutil.which("podman")
    if not binary:return None
    return binary,image
def environment():
    # Preserve only runtime identity and user paths needed by rootless Podman.
    return {k:os.environ[k] for k in ("HOME","USER","LOGNAME","XDG_RUNTIME_DIR","XDG_CONFIG_HOME","XDG_DATA_HOME","PATH") if k in os.environ}
def command(binary,image,name):
    return [binary,"run","--rm","-i","--name",name,"--pull=never","--network=none","--read-only","--read-only-tmpfs=false","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=16m","--cap-drop=ALL","--security-opt=no-new-privileges","--pids-limit=32","--memory=192m","--memory-swap=192m","--cpus=0.5","--timeout=12","--user=65534:65534","--ipc=private","--pid=private","--log-driver=none","--entrypoint=python",image,"-I","-B","-u","-"]
def ready():
    row=config()
    if not row:return False
    try:
        info=subprocess.run([row[0],"info","--format","json"],capture_output=True,timeout=5,env=environment(),check=True)
        h=json.loads(info.stdout)["host"]
        return h["security"]["rootless"] is True and h["cgroupVersion"]=="v2" and subprocess.run([row[0],"image","exists",row[1]],timeout=5,env=environment()).returncode==0
    except (OSError,ValueError,KeyError,subprocess.SubprocessError):return False
def run(code):
    if not isinstance(code,str) or not 1<=len(code.strip())<=MAX_CODE:raise ValueError("代码须为 1–24000 字符")
    row=config()
    if not row or not ready():raise ValueError("计算环境未启用或未通过运行条件检查")
    name="may-exec-"+secrets.token_hex(12)
    proc=None;data=bytearray();limited=False;timed=False;deadline=time.monotonic()+18
    sel=selectors.DefaultSelector()
    try:
        proc=subprocess.Popen(command(*row,name),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=environment(),start_new_session=True)
        # Multiplex input/output to avoid deadlock on early or excessive output.
        pending=memoryview(code.encode("utf-8"))
        os.set_blocking(proc.stdin.fileno(),False);os.set_blocking(proc.stdout.fileno(),False)
        sel.register(proc.stdin,selectors.EVENT_WRITE);sel.register(proc.stdout,selectors.EVENT_READ)
        while sel.get_map():
            remaining=deadline-time.monotonic()
            if remaining<=0:timed=True;break
            for key,_ in sel.select(min(remaining,0.25)):
                if key.fileobj is proc.stdin:
                    try:n=os.write(proc.stdin.fileno(),pending[:8192]);pending=pending[n:]
                    except BrokenPipeError:pending=pending[len(pending):]
                    if not pending:sel.unregister(proc.stdin);proc.stdin.close()
                else:
                    chunk=os.read(proc.stdout.fileno(),4096)
                    if not chunk:sel.unregister(proc.stdout);continue
                    room=MAX_OUTPUT-len(data);data.extend(chunk[:room])
                    if len(chunk)>room:limited=True;break
            if limited:break
        if not timed and not limited:
            try:proc.wait(timeout=max(0.1,deadline-time.monotonic()))
            except subprocess.TimeoutExpired:timed=True
        return {"output":data.decode("utf-8","replace"),"exitCode":proc.returncode,"timedOut":timed,"truncated":limited}
    except OSError:raise ValueError("无法启动计算环境") from None
    finally:
        sel.close()
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
                try:proc.wait(timeout=2)
                except subprocess.TimeoutExpired:pass
            if proc.stdin:proc.stdin.close()
            if proc.stdout:proc.stdout.close()
        # Runtime timeout is independent of the client; always request cleanup.
        try:subprocess.run([row[0],"rm","-f",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,env=environment())
        except (OSError,subprocess.SubprocessError):pass
