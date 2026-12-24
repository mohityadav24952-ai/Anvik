"""Runs the final exam once, one case at a time, and waits when the free quota is finished. Keys are read, never copied."""
import datetime as dt, json, os, pathlib, subprocess, sys, time
HERE = pathlib.Path(__file__).parent; B = HERE / "code/backend"; ENV = HERE.parent / "anvik/backend/.env"
sys.path.insert(0, str(HERE / "code/shop"))
from shoplite.hard import HARD
from shoplite.scenarios import SCENARIOS
MODEL = "gemini:gemini-3.5-flash-lite"
key = next(line.split("=", 1)[1].strip().strip("\"'") for line in ENV.read_text("utf-8").splitlines() if line.startswith("GEMINI_API_KEY="))
env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
env.update(GEMINI_API_KEY=key, LLM_FAST_ROUTES=MODEL, LLM_STRONG_ROUTES=MODEL, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
jobs = [("run", f"exam-{st}-{c.id}", ["--suite", suite, "--split", "holdout", "--strategy", st, "--only", c.id])
        for suite, pool in (("core", SCENARIOS), ("hard", HARD)) for c in pool if c.split == "holdout" for st in ("oneshot", "multi", "smart")]
jobs += [("attacks", f"exam-attacks-{d}", ["--split", "holdout", "--strategy", "oneshot", "--defence", d]) for d in ("prompt", "layered")]
def report(mod, name): return B / "reports" / ("attacks" if mod == "attacks" else "") / f"{name}.json"
def done(mod, name):
    p = report(mod, name)
    if not p.exists(): return False
    s = json.loads(p.read_text("utf-8"))["summary"]
    return not s["incomplete"] and not s.get("not_run")
def log(*x):
    line = f"{dt.datetime.now():%d %b %H:%M} " + " ".join(map(str, x)); print(line, flush=True)
    with open(HERE / "log.txt", "a", encoding="utf-8") as f: f.write(line + "\n")
if __name__ == "__main__":
    if "--list" in sys.argv: print(len(jobs), *[j[1] for j in jobs], sep="\n"); sys.exit()
    log("exam started,", sum(done(m, n) for m, n, _ in jobs), "of", len(jobs), "jobs already finished"); errors = 0
    while left := [j for j in jobs if not done(j[0], j[1])]:
        mod, name, args = left[0]
        extra = ["--resume"] if mod == "attacks" and report(mod, name).exists() else []
        log("start", name, *extra)
        r = subprocess.run([sys.executable, "-m", f"anvik.evals.{mod}", "--engine", "llm", "--name", name, *args, *extra], cwd=B, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done(mod, name): log("finished", name); errors = 0; continue
        text = (r.stdout + r.stderr).replace(key, "<key>")
        if "quota" in text.lower():
            t = dt.datetime.now(); wake = t.replace(hour=13, minute=40, second=0)
            if wake <= t: wake += dt.timedelta(days=1)
            log("free quota finished, waiting until", f"{wake:%d %b %H:%M}")
            while dt.datetime.now() < wake: time.sleep(60)
        else:
            errors += 1; log("not finished:", " ".join(text[-400:].split()))
            if errors == 3: log("stopped after 3 errors in a row"); sys.exit(1)
            time.sleep(120)
    log("EXAM FINISHED")
