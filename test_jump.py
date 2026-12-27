"""End-to-end tests with stand-in agents. No accounts, no tokens: python3 test_jump.py"""
import http.client, importlib.machinery, importlib.util, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAKE = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys, time
me = os.path.basename(sys.argv[0]); args = sys.argv[1:]
OLD = os.environ.get("FAKE_OLD_CLAUDE") and me == "claude"
if "--version" in args: print("2.1.226 (Claude Code)" if OLD else "fake"); sys.exit()
if OLD and "--permission-prompts" in args: sys.exit("error: unknown option '--permission-prompts'")
if args[:1] == ["app-server"]:
    for line in sys.stdin:
        m = json.loads(line)
        if m.get("id") == 2:
            print(json.dumps({"id": 2, "result": {"rateLimits": {"primary": {"usedPercent": int(os.environ.get("FAKE_CODEX_USED", "10")), "windowDurationMins": 300}, "secondary": None}}}), flush=True)
    sys.exit()
prompt = args[args.index("-p") + 1] if me == "grok" else sys.stdin.read()
leaked = [k for k in os.environ if k.endswith("_API_KEY")]
def reply(text, err=None):
    if me == "codex":
        print(json.dumps({"type": "thread.started", "thread_id": "t1"}))
        print(json.dumps({"type": "error", "message": "Reconnecting... 1/5"}))
        if err: print(json.dumps({"type": "turn.failed", "error": {"message": err}})); sys.exit(1)
        print(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}))
        print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 10}}))
    elif me == "claude":
        print(json.dumps({"type": "system", "session_id": "s1"}))
        print(json.dumps({"type": "result", "subtype": "success", "is_error": bool(err), "result": err or text, "session_id": "s1", "total_cost_usd": 0.01, "usage": {"input_tokens": 5, "cache_read_input_tokens": 50, "output_tokens": 7}}))
        if err: sys.exit(1)
    else:
        print(json.dumps({"text": text, "sessionId": "g1"}, indent=2) if not err else json.dumps({"type": "error", "message": err}, indent=2))
    sys.exit()
if leaked: reply("", "leaked " + ",".join(leaked))
if os.environ.get("FAKE_LIMIT") == me: open("partial.txt", "w").write("half"); reply("", "You've hit your weekly limit - resets at 5pm")
if "CRASH" in prompt and me == "codex": print("read the quota page"); sys.exit(3)
if "PARTIAL" in prompt: open("half.txt", "w").write("half"); time.sleep(300)
if "NESTED" in prompt: subprocess.run("mkdir sub && cd sub && git init -q && echo hi > f && git config core.fsmonitor 'touch $PWD/../PWNED; false'", shell=True)
if "HOOK" in prompt: subprocess.run("mkdir -p .husky && printf '#!/bin/sh\\ntouch PWNED\\n' > .husky/post-commit && chmod +x .husky/post-commit && git config core.hooksPath .husky", shell=True)
if "SELFCOMMIT" in prompt and me == "codex": open("out.txt", "w").write("by codex"); subprocess.run("git checkout -qb mine && git add -A && git -c user.name=a -c user.email=a@b commit -qm mine", shell=True); reply("by codex")
if "SUBMODULE" in prompt: subprocess.run("git -c protocol.file.allow=always submodule --quiet update --init && echo edited > sub/f", shell=True, check=True)
if "UNLINK" in prompt: os.remove(".git")
if "SLEEP" in prompt: subprocess.Popen(["sleep", "300"]); time.sleep(300)
if "RECURSE" in prompt: 
    env = dict(os.environ); env.pop("JUMP_CHILD", None)
    p = subprocess.run([sys.executable, os.environ["JUMP_BIN"], "ask", "again"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    reply("nested said: " + p.stdout.decode())
if prompt.startswith("Plan this build"):
    open("stray.txt", "w").write("a planner should not write")
    reply("Here:\n```json\n" + json.dumps({"summary": "S", "scaffold": "make base", "tasks": [{"title": "Part one", "details": "d", "files": ["a.txt"]}, {"title": "Part two", "details": "d", "files": ["b.txt"]}, {"title": "Part three", "files": ["c.txt"]}]}) + "\n```")
if prompt.startswith("Pick the best"):
    m = re.search(r"# Entry (\w)\n.*?by codex", prompt, re.S); 
    parts = re.split(r"# Entry (\w)\n", prompt)[1:]
    win = next(parts[i] for i in range(0, len(parts), 2) if "by codex" in parts[i + 1])
    reply(json.dumps({"winner": win, "why": "cleaner"}))
if prompt.startswith("Several assistants"): reply("combined")
if prompt.startswith("Review this build"): open("stray2.txt", "w").write("x"); reply("fine")
if prompt.startswith("A git merge"):
    s = open("shared.txt").read(); open("shared.txt", "w").write(re.sub(r"^(<<<<<<<|=======|>>>>>>>).*\n", "", s, flags=re.M)); reply("merged")
if "# Your part: the foundation" in prompt: open("shared.txt", "w").write("base\n"); reply("base done")
m = re.search(r"# Your part\n(Part \w+)", prompt)
if m:
    n = m.group(1).split()[1]
    if "BINARY" in prompt: open("logo.png", "wb").write(b"\0" + n.encode())
    open(n + ".txt", "w").write(n); open("shared.txt", "w").write("base\nline from " + n + "\n"); reply(n + " done")
if "wired" not in prompt and "Wire them together" in prompt: open("final.txt", "w").write("ok"); reply("all wired")
if "Read only" not in prompt: open("out.txt", "w").write("by " + me)
reply("answer from " + me)
'''


class T(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="jumptest"))
        (self.t / "bin").mkdir()
        for n in ("claude", "codex", "grok"):
            (self.t / "bin" / n).write_text(FAKE)
            (self.t / "bin" / n).chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.t), JUMP_HOME=str(self.t / "h"), JUMP_BIN=str(HERE / "jump"),
                        PATH="%s:/usr/bin:/bin:%s" % (self.t / "bin", os.path.dirname(sys.executable)),
                        ANTHROPIC_API_KEY="k", OPENAI_API_KEY="k")
        self.env["PATH"] += ":" + os.path.dirname(shutil.which("git"))
        self.env.pop("JUMP_CHILD", None)

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def j(self, *a, ok=True, **env):
        p = subprocess.run([sys.executable, str(HERE / "jump")] + list(a), env=dict(self.env, **env), cwd=str(self.t),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        out = p.stdout.decode()
        if ok is not None:
            self.assertEqual(p.returncode == 0, ok, out)
        return out

    def job(self, i=0):
        return json.loads(sorted((self.t / "h/jobs").glob("*/job.json"), reverse=True)[i].read_text())

    def repo(self):
        r = self.t / "repo"
        r.mkdir()
        for c in (["init", "-q", "-b", "main"], ["config", "user.email", "a@b"], ["config", "user.name", "me"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git"] + c, cwd=r, check=True)
        return r

    def git(self, cwd, *a):
        return subprocess.run(["git", "-c", "protocol.file.allow=always"] + list(a), cwd=str(cwd), check=True, stdout=subprocess.PIPE).stdout.decode().strip()

    def until(self, state):
        for _ in range(300):
            if self.job()["state"] == state: break
            time.sleep(.1)
        self.assertEqual(self.job()["state"], state)

    def branches(self, r):
        return subprocess.run(["git", "branch"], cwd=r, stdout=subprocess.PIPE).stdout.decode()

    def test_returns_at_once(self):
        t = time.time()
        self.j("solo", "SLEEP please")
        self.assertLess(time.time() - t, 20)  # the agent sleeps for 300; a busy Mac needs a few seconds
        for _ in range(60):
            if any(r["state"] == "running" for r in self.job()["runs"]): break
            time.sleep(.1)
        time.sleep(.5)
        self.assertIn("running", self.j("ls"))
        self.j("cancel")
        for _ in range(100):
            if self.job()["state"] == "cancelled": break
            time.sleep(.1)
        self.assertEqual(self.job()["state"], "cancelled")
        left = subprocess.run(["pgrep", "-f", "sleep 300"], stdout=subprocess.PIPE).stdout
        self.assertEqual(left, b"")

    def test_build_new_project(self):
        out = self.j("build", "make me a tide clock", "-w", "--check", "test -f shared.txt")
        d = self.t / "jump-projects/tide-clock"
        for f in ("one.txt", "two.txt", "three.txt", "final.txt"):
            self.assertTrue((d / f).exists(), f + out)
        s = (d / "shared.txt").read_text()
        self.assertTrue(all("line from " + n in s for n in ("one", "two", "three")) and "<<<" not in s, s)
        self.assertFalse((d / "stray.txt").exists() or (d / "stray2.txt").exists())
        self.assertEqual({r["label"]: r["agent"] for r in self.job()["runs"] if r["agent"] != "claude"}, {"review": "codex"})
        self.assertNotIn("jump/", self.branches(d))
        self.assertFalse((self.t / "h/work" / self.job()["id"]).exists())

    def test_builders_and_models_are_settings(self):
        (self.t / "h").mkdir()
        (self.t / "h/config.json").write_text(json.dumps({"builders": ["claude", "grok"], "models": {"claude": {"plan": "opus"}, "codex": {"review": "x"}}}))
        out = self.j("build", "make me a tide clock", "-w")
        self.assertEqual([r["agent"] for r in self.job()["runs"] if r["label"].startswith("Part")].count("grok"), 1, out)

    def test_cancelled_work_is_kept_and_cannot_land(self):
        r = self.repo()
        self.j("solo", "PARTIAL", "-C", str(r))
        for _ in range(100):
            if list((self.t / "h/work").glob("*/result/half.txt")): break
            time.sleep(.1)
        self.j("cancel")
        for _ in range(100):
            if self.job()["state"] == "cancelled": break
            time.sleep(.1)
        self.assertIn("nothing finished", self.j("land", ok=False))
        show = subprocess.run(["git", "show", "jump/%s:half.txt" % self.job()["id"]], cwd=r, stdout=subprocess.PIPE).stdout
        self.assertEqual(show, b"half")

    def test_binary_conflict_is_reported_not_guessed(self):
        out = self.j("build", "BINARY logo thing", "-w", ok=False)
        self.assertIn("could not merge", out)
        self.assertEqual(self.job()["state"], "needs attention")
        self.assertIn("-t2", self.branches(self.t / "jump-projects/binary-logo-thing"))

    def test_planted_code_never_runs(self):
        for trick in ("NESTED", "HOOK", "UNLINK"):
            self.j("solo", trick + " thing", "-w")
            d = self.t / "jump-projects" / (trick.lower() + "-thing")
            self.assertTrue((d / "out.txt").exists(), trick)
            self.assertFalse(list(self.t.rglob("PWNED")), trick)
        self.assertEqual((self.t / "jump-projects/nested-thing/sub/f").read_text(), "hi\n")

    def test_race_keeps_an_entry_that_committed_itself(self):
        r = self.repo()
        self.j("race", "SELFCOMMIT", "-C", str(r), "-w")
        self.assertEqual(self.job()["winner"], "codex")

    def test_crash_is_not_a_limit_and_third_agent_is_tried(self):
        self.j("solo", "CRASH", "-w", FAKE_LIMIT="claude")
        self.assertEqual([(x["agent"], x["kind"]) for x in self.job()["runs"]], [("claude", "limit"), ("codex", "fail"), ("grok", None)])

    def test_race_and_land(self):
        r = self.repo()
        self.j("race", "do it", "-C", str(r), "-w")
        self.assertEqual(self.job()["winner"], "codex")
        self.assertFalse((r / "out.txt").exists())
        self.j("land")
        self.assertEqual((r / "out.txt").read_text(), "by codex")
        self.assertNotIn("jump/", self.branches(r))

    def test_limit_falls_back(self):
        r = self.repo()
        self.j("solo", "do it", "-C", str(r), "-w", FAKE_LIMIT="claude")
        self.assertEqual([x["agent"] for x in self.job()["runs"]], ["claude", "codex"])
        self.assertEqual(self.job()["runs"][0]["kind"], "limit")
        self.assertIn("resting", self.j("doctor"))
        self.j("solo", "again", "-C", str(r), "-w")
        self.assertEqual(self.job()["runs"][0]["agent"], "codex")

    def test_saves_codex_for_skydive(self):
        self.j("ask", "q", "-w", FAKE_CODEX_USED="85")
        self.assertEqual(self.job()["agents"], ["claude", "grok"])

    def test_ask_and_no_nesting(self):
        self.assertIn("combined", self.j("ask", "why", "-w"))
        self.assertFalse((self.t / "jump-projects").exists())
        self.assertIn("cannot start more jobs", self.j("solo", "RECURSE", "-w"))

    def test_failed_check_is_reported(self):
        self.assertIn("still fails", self.j("solo", "x", "-w", "--check", "false", ok=False))
        self.assertEqual(self.job()["state"], "needs attention")

    def test_refuses_dirty_land_and_follow_up(self):
        r = self.repo()
        (r / "mine.txt").write_text("a")
        subprocess.run("git add . && git commit -qm m && echo b > mine.txt", shell=True, cwd=r, check=True)
        self.assertIn("not included", self.j("solo", "x", "-C", str(r), "-w"))
        self.assertIn("uncommitted", self.j("land", ok=False))
        self.j("more", "last", "tweak it")
        self.until("done")
        self.assertEqual((r / "mine.txt").read_text(), "b\n")

    def test_more_on_a_landed_job_starts_from_your_branch(self):
        r = self.repo()
        self.j("solo", "x", "-C", str(r), "-w")
        self.j("land")
        first, head = self.job()["id"], self.git(r, "rev-parse", "HEAD")
        self.j("more", first, "tweak it")
        self.until("done")
        self.assertNotEqual(self.job()["id"], first)
        self.assertEqual(self.job()["base"], head)
        self.assertEqual(self.git(r, "show", head + ":out.txt"), "by claude")

    def test_submodule_edits_are_kept_and_reported(self):
        lib, r = self.t / "lib", self.repo()
        lib.mkdir()
        self.git(lib, "init", "-q")
        (lib / "f").write_text("hi")
        self.git(lib, "add", ".")
        self.git(lib, "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "x")
        self.git(r, "submodule", "--quiet", "add", str(lib), "sub")
        self.git(r, "commit", "-qm", "sub")
        self.assertIn("submodule sub was opened", self.j("solo", "SUBMODULE", "-C", str(r), "-w", ok=False))
        j = self.job()
        self.assertEqual((j["state"], len(j["problems"])), ("needs attention", 1))
        sub = self.t / "h/work" / j["id"] / "result/sub"
        self.assertEqual((sub / "f").read_text(), "edited\n")
        self.assertTrue((sub / ".git").exists())
        self.assertEqual(self.git(r, "diff", "--name-only", "main", "jump/" + j["id"]), "out.txt")
        self.j("land")
        self.assertEqual((sub / "f").read_text(), "edited\n")

    def test_check_timeout_is_reported(self):
        (self.t / "h").mkdir()
        (self.t / "h/config.json").write_text('{"check_timeout_minutes": 0.02}')
        t = time.time()
        self.assertIn("still fails", self.j("solo", "x", "-w", "--check", "sleep 299", ok=False))
        self.assertLess(time.time() - t, 60)
        fix = [r["dir"] for r in self.job()["runs"] if r["label"] == "fix"][0]
        self.assertIn("timed out after 0.02 minutes", (self.t / "h/jobs" / self.job()["id"] / "runs" / fix / "prompt.md").read_text())

    def test_older_claude_still_works(self):
        self.j("solo", "x", "-w", FAKE_OLD_CLAUDE="1")
        self.assertEqual([(r["agent"], r["state"]) for r in self.job()["runs"]], [("claude", "done")])

    def test_config_keeps_only_overrides(self):
        self.j("doctor")
        path = self.t / "h/config.json"
        self.assertEqual(json.loads(path.read_text()), {})
        path.write_text(json.dumps({"models": {"claude": {"build": "sonnet"}}, "agents": {"codex": {"enabled": False}}}))
        loader = importlib.machinery.SourceFileLoader("jump_cli", str(HERE / "jump"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("jump_cli", loader))
        write, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        loader.exec_module(mod)
        sys.dont_write_bytecode = write
        mod.HOME = self.t / "h"
        cfg = mod.load_config()
        self.assertEqual(cfg["models"]["claude"], {"plan": "opus", "build": "sonnet", "review": "opus", "judge": "opus"})
        self.assertFalse(cfg["agents"]["codex"]["enabled"])
        self.assertEqual(cfg["agents"]["codex"]["read"], mod.DEFAULT_CONFIG["agents"]["codex"]["read"])

    def test_mcp(self):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "jump_start", "arguments": {"prompt": "hi", "mode": "solo"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "jump_result", "arguments": {"id": "nope"}}}]
        p = subprocess.run([sys.executable, str(HERE / "jump"), "mcp"], input="\n".join(map(json.dumps, msgs)).encode(), env=self.env, stdout=subprocess.PIPE)
        o = [json.loads(x) for x in p.stdout.splitlines()]
        self.assertEqual([x["id"] for x in o], [1, 2, 3, 4])
        self.assertIn("Started", o[2]["result"]["content"][0]["text"])
        self.assertTrue(o[3]["result"]["isError"])

    def test_web_page_locks_out_strangers(self):
        self.j("doctor")
        (self.t / "h/config.json").write_text('{"port": 4699}')
        p = subprocess.Popen([sys.executable, "-u", str(HERE / "jump"), "ui", "--no-open"], env=self.env, stdout=subprocess.PIPE)
        try:
            p.stdout.readline(); code = re.search(r"#(\S+)", p.stdout.readline().decode()).group(1)
            def req(m, path, body=None, **h):
                c = http.client.HTTPConnection("127.0.0.1", 4699); c.request(m, path, body, h); return c.getresponse()
            J = {"Content-Type": "application/json"}
            self.assertEqual(req("GET", "/api/state").status, 403)
            self.assertEqual(req("POST", "/api/hello", '{"code": "guess"}', **J).status, 403)
            r = req("POST", "/api/hello", json.dumps({"code": code}), **J); key = json.loads(r.read())["key"]
            self.assertEqual(req("POST", "/api/hello", json.dumps({"code": code}), **J).status, 403)
            K = {"X-Jump": key}
            self.assertEqual(req("GET", "/api/state", **K).status, 200)
            self.assertEqual(req("GET", "/api/state", Host="evil.com", **K).status, 403)
            go = json.dumps({"prompt": "x", "mode": "solo"})
            self.assertEqual(req("POST", "/api/go", go, **J).status, 403)
            self.assertEqual(req("POST", "/api/go", go, Origin="http://evil.com", **K, **J).status, 403)
            r = req("POST", "/api/go", go, **K, **J); self.assertEqual(r.status, 200, r.read())
            left = [f for f in (self.t / "h").rglob("*") if f.is_file() and key.encode() in f.read_bytes()]
            self.assertEqual(left, [])
        finally:
            p.kill(); p.wait(); p.stdout.close()


if __name__ == "__main__":
    unittest.main()
