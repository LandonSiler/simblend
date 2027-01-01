"""Runs the SimBlend tests in Blenders of their own, in the background.

python run_tests.py --blender <blender.exe> [--zip simblend-x.y.z.zip] [--jobs 8] [names]

Everything stays in this folder: settings, add-ons, temporary files and the home folder that the tests see. The Blender that is
open is not touched. To stop: Ctrl+C, or make a file named STOP beside this one.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ALL = "added part views added part views added part views added part views added part views added part views added part views added part views added part views knob usual nail same shine undo shape route sheet dia point keys desk added part views added part views added part views snap hold start cfg theory menu load pace slice take proof chm elm atom side bed looka upd guide api fix chk pwm live scope step nodes mend ready ctl run slow sun pin bench ai mods brain bv anc join join2 keep sens ext per doc".split()
LIMIT = 170
WIN = sys.platform == "win32"


def end(process):
    """Stop a Blender that these tests started, with what it started itself."""
    if WIN:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.kill()


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--blender", required=True)
    ask.add_argument("--zip")
    ask.add_argument("--jobs", type=int, default=8)
    ask.add_argument("--keep", action="store_true")
    ask.add_argument("names", nargs="*")
    told = ask.parse_args()
    pack = os.path.abspath(told.zip) if told.zip else max(glob.glob(os.path.join(HERE, "simblend-*.zip")), key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(p))])
    work, stop = os.path.join(HERE, "work"), os.path.join(HERE, "STOP")
    shutil.rmtree(work, ignore_errors=True)
    scripts = os.path.join(work, "s")
    os.makedirs(scripts)
    if os.path.exists(stop):
        os.remove(stop)
    place = scripts.replace("\\", "/")
    for path in glob.glob(os.path.join(HERE, "tests", "*.py")):
        with open(path, encoding="utf-8") as file:
            text = file.read().replace("/tmp/t", place).replace("').read()", "', encoding='utf-8').read()")
        text = re.sub(r"(?:flow_sim|simblend)-\d+\.\d+\.\d+\.zip", os.path.basename(pack), text)
        with open(os.path.join(scripts, os.path.basename(path)), "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
    for path in [pack, *glob.glob(os.path.join(HERE, "tests", "*.zip"))]:
        shutil.copy(path, scripts)
    here = os.path.join(scripts, os.path.basename(pack)).replace("\\", "/")
    names, waiting, busy, done, began = told.names or ALL, None, {}, [], time.time()
    waiting, lock = list(names), threading.Lock()

    def one(name):
        home, start, late = os.path.join(work, name), time.time(), False
        for part in ("user", "temp", "home", "home/Downloads"):
            os.makedirs(os.path.join(home, part))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BLENDER_", "PYTHON", "ANTHROPIC_"))}
        env.update(BLENDER_USER_RESOURCES=os.path.join(home, "user"), TEMP=os.path.join(home, "temp"), TMP=os.path.join(home, "temp"), TMPDIR=os.path.join(home, "temp"),
                   HOME=os.path.join(home, "home"), USERPROFILE=os.path.join(home, "home"), FLOW_NETWORK_HOME=os.path.join(home, "home", ".flow_network"),
                   OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8", FLOW_TEST_CACHE=os.path.join(HERE, "cache"))
        zig = os.path.join(HERE, "cache", "compiler", "ziglang")
        if os.path.isdir(zig):
            env["PATH"] = zig + os.pathsep + env.get("PATH", "")
        flags = {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW} if WIN else {}
        bad = []
        for _turn in range(2 if name == "per" else 1):
            log = os.path.join(home, "log.txt")
            with open(log, "ab") as out:
                process = subprocess.Popen([told.blender, "--background", "--factory-startup", "--python", os.path.join(scripts, "wrap.py"), "--",
                                            place + f"/t_{name}.py", here], env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=home, **flags)
                with lock:
                    busy[name] = process
                try:
                    process.wait(LIMIT if name not in {"zig", "looka"} else 600)
                except subprocess.TimeoutExpired:
                    end(process)
                    process.wait()
                    late = True
        with open(log, encoding="utf-8", errors="replace") as file:
            lines = file.read().splitlines()
        marks = [int(m) for line in lines for m in re.findall(r"\bBAD (\d+)\s*$", line)]
        bad = [line.strip()[:300] for line in lines if re.match(r"\s*(FAIL|BAD\s+[^\d\s])", line)]
        ok = not late and process.returncode == 0 and not bad and (sum(marks) == 0 if marks else name == "doc")
        if not ok and not bad:
            bad = ["took too long"] * late + [line[:300] for line in lines[-4:]]
        with lock:
            busy.pop(name, None)
            done.append({"name": name, "ok": ok, "seconds": round(time.time() - start, 1), "wrong": bad[:8]})
            print(f"{'ok  ' if ok else 'FAIL'} {name} {done[-1]['seconds']}s", *(["", *bad[:8]] if not ok else []), sep="\n     " if not ok else " ", flush=True)

    threads = []
    try:
        while waiting or any(t.is_alive() for t in threads):
            if os.path.exists(stop):
                raise KeyboardInterrupt
            if waiting and sum(t.is_alive() for t in threads) < told.jobs:
                threads.append(threading.Thread(target=one, args=(waiting.pop(0),), daemon=True))
                threads[-1].start()
            else:
                time.sleep(0.1)
    except KeyboardInterrupt:
        waiting.clear()
        for process in list(busy.values()):
            end(process)
        print("Stopped")
    wrong = [row["name"] for row in done if not row["ok"]]
    with open(os.path.join(HERE, "result.json"), "w", encoding="utf-8") as file:
        json.dump({"zip": os.path.basename(pack), "seconds": round(time.time() - began), "tests": done}, file, indent=1)
    print(f"{len(done) - len(wrong)} of {len(names)} passed in {time.time() - began:.0f}s with {os.path.basename(pack)}" + (f". Wrong: {', '.join(wrong)}" if wrong else ""))
    if not wrong and not told.keep:
        shutil.rmtree(work, ignore_errors=True)


main()
