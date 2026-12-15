"""Tests for bin/omarchy-keys: validation, the generated Lua, apply with rollback, doctor --fix."""
import fcntl, importlib.machinery, importlib.util, json, os, shutil, stat, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "bin", "omarchy-keys")


def load(env):
    os.environ.update(env)
    loader = importlib.machinery.SourceFileLoader("okeys", SCRIPT)
    spec = importlib.util.spec_from_loader("okeys", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


LUA = shutil.which("luajit") or shutil.which("lua")

SAMPLE = {"binds": [
    {"keys": "SUPER ALT + T", "label": "Telegram", "action": {"type": "launch", "value": "telegram.desktop", "focus": "^org.telegram.desktop$"}},
    {"keys": "SUPER + Y", "label": "YouTube", "action": {"type": "webapp", "value": "https://youtube.com", "focus": True}},
    {"keys": "SUPER + D", "action": {"type": "tui", "value": "lazydocker", "focus": True}},
    {"keys": "SUPER + G", "label": "quote ' \" \\ test", "action": {"type": "command", "value": "notify-send 'hi \"there\"'"}, "replace": True},
    {"keys": "SUPER + U", "action": {"type": "unbind"}},
    {"keys": "nonsense +", "action": {"type": "launch", "value": "x"}},
    {"keys": "SUPER + Z", "action": {"type": "launch", "value": ""}},
    {"keys": "SUPER + Z", "action": {"type": "rm-rf", "value": "x"}},
    {"keys": "SUPER + W", "action": {"type": "webapp", "value": "file:///etc/passwd"}},
    {"keys": "SUPER + N", "action": {"type": "command", "value": "a\nb"}},
    {"keys": "super alt + t", "label": "Telegram 2", "action": {"type": "launch", "value": "telegram"}},
]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.hypr = os.path.join(self.tmp, "hypr")
        os.makedirs(self.hypr)
        self.bindings = os.path.join(self.hypr, "bindings.lua")
        open(self.bindings, "w").write("-- user bindings\no.bind('SUPER + X', 'x', 'true')\n")
        self.env = {
            "OMARCHY_KEYS_BINDS": os.path.join(self.tmp, "keys", "binds.json"),
            "OMARCHY_KEYS_LUA": os.path.join(self.hypr, "yinon_keys.lua"),
            "OMARCHY_KEYS_BINDINGS_LUA": self.bindings,
            "XDG_STATE_HOME": os.path.join(self.tmp, "state"),
            "HOME": self.tmp,
        }
        self.ok = load(self.env)


class Chords(Base):
    def test_normalize(self):
        n = self.ok.normalize_keys
        self.assertEqual(n("super alt + t"), "SUPER ALT + T")
        self.assertEqual(n("Alt+Shift+Super+k"), "SUPER SHIFT ALT + K")
        self.assertEqual(n("SUPER + ~"), "SUPER + ~")
        self.assertEqual(n("super + space"), "SUPER + SPACE")
        self.assertEqual(n("xf86audiomute"), "XF86audiomute")
        for bad in ("SUPER", "SUPER + a b", "SUPER + K; os.exit()", "", "nonsense", "SUPER + Opt"):
            self.assertIsNone(n(bad), bad)


class SystemCopies(Base):
    """Copies and moves of Omarchy's own bindings: Lua actions, hardware keys, unbinds."""
    DOC = {"binds": [
        {"keys": "SUPER + ~", "label": "Close window", "action": {"type": "lua", "value": "hl.dsp.window.close()"}, "from": "SUPER + Q"},
        {"keys": "SUPER + Q", "label": "Close window", "action": {"type": "unbind"}},
        {"keys": "XF86DoNotDisturb", "label": "DND", "action": {"type": "command", "value": "omarchy-toggle-notification-silencing"}},
        {"keys": "SUPER + F9", "label": "Vol", "action": {"type": "command", "value": "true"}, "repeating": True, "locked": False},
    ]}

    def test_validation(self):
        doc, errors = self.ok.normalize_doc(self.DOC)
        self.assertEqual(errors, [])
        self.assertEqual(doc["binds"][0]["from"], "SUPER + Q")
        bad, errs = self.ok.normalize_doc({"binds": [
            {"keys": "SUPER + A", "action": {"type": "lua", "value": "os.execute('x')"}},
            {"keys": "SUPER + B", "action": {"type": "lua", "value": "hl.dsp.window.close()\nos.exit()"}}]})
        self.assertEqual((bad["binds"], len(errs)), ([], 2))

    def test_generated_lua(self):
        doc, _ = self.ok.normalize_doc(self.DOC)
        text = self.ok.to_lua(doc)
        self.assertIn('bind_dsp("SUPER + grave", "Close window", "hl.dsp.window.close()", false, nil)', text)
        self.assertIn('hl.unbind("SUPER + Q")', text)
        self.assertIn('"XF86DoNotDisturb", "DND"', text)
        line = lambda key: [l for l in text.splitlines() if l.startswith('try("%s"' % key)][0]
        self.assertIn("locked = true", line("XF86DoNotDisturb"))      # hardware keys are locked
        self.assertIn("repeating = true", line("SUPER + F9"))
        self.assertNotIn("locked = true", line("SUPER + F9"))

    @unittest.skipUnless(LUA, "no Lua interpreter")
    def test_lua_runs(self):
        doc, _ = self.ok.normalize_doc(self.DOC)
        path = os.path.join(self.tmp, "gen.lua")
        with open(path, "w") as f:
            f.write(self.ok.to_lua(doc))
        fake = """
          local calls = {}
          hl = { bind = function(k, d, o) calls[#calls+1] = "bind " .. k .. " " .. tostring(type(d)) .. (o.locked and " locked" or "") end,
                 unbind = function(k) calls[#calls+1] = "unbind " .. k end,
                 define_submap = function(n, f) f() end, dispatch = function() end,
                 dsp = { exec_cmd = function(c) return c end, submap = function(n) return n end,
                         window = { close = function() return { dispatcher = "close" } end } } }
          dofile(%r)
          for _, c in ipairs(calls) do print(c) end""" % path
        r = subprocess.run([LUA, "-e", fake], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bind SUPER + grave table", r.stdout)        # the compiled hl.dsp.window.close() reached hl.bind
        self.assertIn("unbind SUPER + Q", r.stdout)
        self.assertIn("bind XF86DoNotDisturb string locked", r.stdout)
        # a syntax error in one action is one logged error, not a broken file
        broken = self.DOC["binds"] + [{"keys": "SUPER + Z", "label": "x", "action": {"type": "lua", "value": "hl.dsp.window.close(("}}]
        doc2, _ = self.ok.normalize_doc({"binds": broken})
        with open(path, "w") as f:
            f.write(self.ok.to_lua(doc2))
        r = subprocess.run([LUA, "-e", fake], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("bind XF86DoNotDisturb", r.stdout)


class Document(Base):
    def test_bad_entries_are_reported_good_ones_kept(self):
        doc, errors = self.ok.normalize_doc(SAMPLE)
        self.assertEqual(len(doc["binds"]), 5, [b["keys"] for b in doc["binds"]])
        self.assertEqual(len(errors), 5, errors)
        self.assertEqual([b for b in doc["binds"] if b["keys"] == "SUPER ALT + T"][0]["label"], "Telegram 2")

    def test_settings_fall_back(self):
        doc, _ = self.ok.normalize_doc({"settings": {"binderKeys": "bogus +", "labels": "pc"}})
        self.assertEqual(doc["settings"]["binderKeys"], "SUPER SHIFT CTRL + K")
        self.assertEqual(doc["settings"]["labels"], "pc")


@unittest.skipUnless(LUA, "no Lua interpreter")
class GeneratedLua(Base):
    FAKE = """
      local calls = {}
      hl = { bind = function(k, f, o) calls[#calls+1] = "hl.bind " .. k end,
             unbind = function(k) calls[#calls+1] = "unbind " .. k end,
             define_submap = function(n, f) f() calls[#calls+1] = "submap " .. n end,
             dispatch = function() end,
             dsp = { exec_cmd = function(c) return c end, submap = function(n) return n end } }
      %s
      dofile(%r)
      for _, c in ipairs(calls) do print(c) end"""

    def lua(self, pre=""):
        doc, _ = self.ok.normalize_doc(SAMPLE)
        path = os.path.join(self.tmp, "gen.lua")
        text = self.ok.to_lua(doc)
        open(path, "w").write(text)
        r = subprocess.run([LUA, "-e", self.FAKE % (pre, path)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return text, r.stdout

    def test_content(self):
        text, _ = self.lua()
        self.assertIn('bind("SUPER + SHIFT + CTRL + K", "Key binder", { panel = "io.github.yinon-mitin.keybind" }', text)
        self.assertIn('{ launch = "telegram" }', text)
        self.assertIn('{ webapp = "https://youtube.com", focus = true }', text)
        self.assertIn('"notify-send \'hi \\"there\\"\'"', text)
        self.assertNotIn("os.exit", text)

    def test_without_omarchy_helpers_everything_still_binds(self):
        _, out = self.lua()
        for want in ("submap yinon_capture", "hl.bind SUPER + ALT + T", "hl.bind SUPER + SHIFT + CTRL + K", "unbind SUPER + U"):
            self.assertIn(want, out)

    def test_one_failing_helper_falls_back_for_that_bind_only(self):
        pre = 'o = { bind = function(k, d, a) if k == "SUPER + D" then error("boom") end calls[#calls+1] = "o.bind " .. k end }'
        _, out = self.lua(pre)
        self.assertIn("o.bind SUPER + ALT + T", out)
        self.assertIn("hl.bind SUPER + D", out)

    def test_a_missing_submap_api_does_not_stop_the_binds(self):
        pre = 'hl.define_submap = function() error("API changed") end'
        _, out = self.lua(pre)
        self.assertIn("hl.bind SUPER + ALT + T", out)
        self.assertIn("hl.bind SUPER + SHIFT + CTRL + K", out)

    def test_a_dead_hl_bind_does_not_stop_the_file(self):
        pre = 'local real = hl.bind; hl.bind = function(k, ...) if k == "SUPER + Y" then error("nope") end return real(k, ...) end'
        _, out = self.lua(pre)
        self.assertIn("hl.bind SUPER + G", out)


class Panels(Base):
    def stub_omarchy(self, plugins):
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        log = os.path.join(self.tmp, "omarchy-calls")
        path = os.path.join(bin_dir, "omarchy")
        open(path, "w").write("#!/bin/sh\necho \"$@\" >> %s\n[ \"$2\" = list ] && cat %s\nexit 0\n" % (log, os.path.join(self.tmp, "plugins.json")))
        open(os.path.join(self.tmp, "plugins.json"), "w").write(json.dumps(plugins))
        os.chmod(path, 0o755)
        return bin_dir, log

    PLUGINS = [
        {"id": "yinon.translate", "name": "Translator", "kinds": ["panel"], "enabled": False},
        {"id": "io.github.yinon-mitin.keybind", "name": "Key bindings", "kinds": ["panel"], "enabled": True},
        {"id": "omarchy.clock", "name": "Clock", "kinds": ["bar-widget"], "enabled": True},
        {"id": "omarchy.emojis", "name": "Emojis", "kinds": ["panel"], "enabled": True},
    ]

    def cli(self, *args, stdin=None):
        bin_dir, log = self.stub_omarchy(self.PLUGINS)
        hypr = os.path.join(self.tmp, "bin", "hyprctl")
        open(hypr, "w").write("#!/bin/sh\nexit 0\n"); os.chmod(hypr, 0o755)
        env = dict(os.environ, **self.env, PATH=bin_dir + ":" + os.environ["PATH"])
        env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        return subprocess.run([sys.executable, SCRIPT, *args], input=stdin, capture_output=True, text=True, env=env), log

    def test_plugins_lists_panels_only_without_the_binder_itself(self):
        r, _ = self.cli("plugins")
        self.assertEqual([p["id"] for p in json.loads(r.stdout)], ["omarchy.emojis", "yinon.translate"])

    def test_panel_binding_is_generated_and_the_plugin_switched_on(self):
        doc = {"binds": [{"keys": "SUPER CTRL + T", "label": "Translator", "replace": True,
                          "action": {"type": "panel", "value": "yinon.translate"}}]}
        r, log = self.cli("apply", "--stdin", "--json", stdin=json.dumps(doc))
        self.assertTrue(json.loads(r.stdout)["ok"], r.stdout)
        self.assertIn("plugin enable yinon.translate", open(log).read())
        lua = open(self.env["OMARCHY_KEYS_LUA"]).read()
        self.assertIn('{ panel = "yinon.translate" }', lua)
        self.assertIn("omarchy-shell shell toggle 'yinon.translate'", lua)

    def test_an_enabled_plugin_is_left_alone(self):
        doc = {"binds": [{"keys": "SUPER CTRL + E", "action": {"type": "panel", "value": "omarchy.emojis"}}]}
        _, log = self.cli("apply", "--stdin", "--json", stdin=json.dumps(doc))
        self.assertNotIn("plugin enable", open(log).read())

    def test_a_panel_value_must_be_a_plugin_id(self):
        for bad in ("a b", "x; rm -rf ~", "'quoted'"):
            out, why = self.ok.validate_bind({"keys": "SUPER CTRL + T", "action": {"type": "panel", "value": bad}})
            self.assertIsNone(out, bad)


class Apply(Base):
    def stub_hyprctl(self, errors_text, recovery_text=""):
        """configerrors answers errors_text the first time (the apply) and recovery_text after that (the rollback)."""
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        marker = os.path.join(self.tmp, "reloads")
        asked = os.path.join(self.tmp, "asked")
        if os.path.exists(asked):
            os.remove(asked)
        path = os.path.join(bin_dir, "hyprctl")
        open(path, "w").write("#!/bin/sh\n[ \"$1\" = reload ] && echo r >> %s\n"
                              "if [ \"$1\" = configerrors ]; then\n  if [ -e %s ]; then cat %s; else touch %s; cat %s; fi\nfi\nexit 0\n"
                              % (marker, asked, os.path.join(self.tmp, "recovery"), asked, os.path.join(self.tmp, "errors")))
        open(os.path.join(self.tmp, "errors"), "w").write(errors_text)
        open(os.path.join(self.tmp, "recovery"), "w").write(recovery_text)
        os.chmod(path, 0o755)
        return bin_dir, marker

    def cli(self, *args, stdin=None, errors="", recovery=""):
        bin_dir, marker = self.stub_hyprctl(errors, recovery)
        env = dict(os.environ, **self.env, PATH=bin_dir + ":" + os.environ["PATH"], HYPRLAND_INSTANCE_SIGNATURE="test")
        return subprocess.run([sys.executable, SCRIPT, *args], input=stdin, capture_output=True, text=True, env=env), marker

    def test_apply_writes_everything_and_reloads(self):
        good = {"binds": [SAMPLE["binds"][0]]}
        r, marker = self.cli("apply", "--stdin", "--json", stdin=json.dumps(good))
        out = json.loads(r.stdout)
        self.assertTrue(out["ok"], out)
        self.assertTrue(os.path.exists(self.env["OMARCHY_KEYS_LUA"]))
        self.assertIn("hypr.yinon_keys", open(self.bindings).read())
        self.assertIn("o.bind('SUPER + X'", open(self.bindings).read(), "the user's own bindings are untouched")
        self.assertTrue(os.path.exists(marker))
        self.assertEqual(json.load(open(self.env["OMARCHY_KEYS_BINDS"]))["binds"][0]["keys"], "SUPER ALT + T")

    def test_the_require_line_is_added_once(self):
        for _ in range(2):
            self.cli("apply", "--stdin", "--json", stdin=json.dumps({"binds": []}))
        self.assertEqual(open(self.bindings).read().count("hypr.yinon_keys"), 1)

    def test_invalid_entries_are_refused_and_nothing_is_written(self):
        r, _ = self.cli("apply", "--stdin", "--json", stdin=json.dumps(SAMPLE))
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertTrue(out["errors"])
        self.assertFalse(os.path.exists(self.env["OMARCHY_KEYS_LUA"]))

    def test_rejected_config_rolls_back(self):
        first = {"binds": [SAMPLE["binds"][0]]}
        self.cli("apply", "--stdin", "--json", stdin=json.dumps(first))
        lua_before = open(self.env["OMARCHY_KEYS_LUA"]).read()
        data_before = open(self.env["OMARCHY_KEYS_BINDS"]).read()
        second = {"binds": [SAMPLE["binds"][1]]}
        r, _ = self.cli("apply", "--stdin", "--json", stdin=json.dumps(second), errors="Config error in file x: broken")
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertTrue(any("rolled back" in e for e in out["errors"]), out)
        self.assertEqual(open(self.env["OMARCHY_KEYS_LUA"]).read(), lua_before)
        self.assertEqual(open(self.env["OMARCHY_KEYS_BINDS"]).read(), data_before)

    def first_bind(self):
        return json.dumps({"binds": [SAMPLE["binds"][0]]})

    def test_rejected_first_apply_leaves_no_file_behind(self):
        """No binds.json, no generated Lua, no bindings.lua: a failed apply creates none of them."""
        before = open(self.bindings).read()
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind(), errors="Config error: bad")
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertIn("rolled back to the previous bindings", out["errors"])
        self.assertFalse(os.path.exists(self.env["OMARCHY_KEYS_BINDS"]), "the new bindings document is removed again")
        self.assertFalse(os.path.exists(self.env["OMARCHY_KEYS_LUA"]))
        self.assertEqual(open(self.bindings).read(), before, "the added require line is taken out again")
        self.assertFalse([w for w in out["warnings"] if "added the omarchy-keys line" in w])

    def test_rejected_config_removes_a_bindings_lua_it_created(self):
        os.remove(self.bindings)
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind(), errors="Config error: bad")
        self.assertFalse(json.loads(r.stdout)["ok"])
        self.assertFalse(os.path.exists(self.bindings))

    def test_a_failed_recovery_reload_is_not_reported_as_a_rollback(self):
        before = open(self.bindings).read()
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind(), errors="Config error: bad", recovery="Config error: still bad")
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertEqual(r.returncode, 1)
        self.assertTrue([e for e in out["errors"] if "recovery reload failed" in e and "still bad" in e], out["errors"])
        self.assertNotIn("rolled back to the previous bindings", out["errors"])
        self.assertEqual(open(self.bindings).read(), before)

    def test_rollback_keeps_edits_made_meanwhile(self):
        text = open(self.bindings).read()
        appended = self.ok.ensure_require_line(self.bindings)
        self.assertTrue(appended)
        current = open(self.bindings).read()
        open(self.bindings, "w").write("-- edited meanwhile\n" + current + "o.bind('SUPER + Y', 'y', 'true')\n")
        self.assertIsNone(self.ok.undo_require_line(appended, False, self.bindings))
        left = open(self.bindings).read()
        self.assertNotIn("hypr.yinon_keys", left)
        self.assertIn("-- edited meanwhile", left)
        self.assertIn("SUPER + Y", left)
        self.assertIn(text.strip(), left)

    def test_rollback_leaves_a_changed_file_alone(self):
        appended = self.ok.ensure_require_line(self.bindings)
        text = open(self.bindings).read().replace("generated bindings", "mine now")
        open(self.bindings, "w").write(text)
        self.assertIn("left alone", self.ok.undo_require_line(appended, False, self.bindings))
        self.assertEqual(open(self.bindings).read(), text)

    def test_a_binds_json_changed_meanwhile_is_not_overwritten(self):
        path = self.env["OMARCHY_KEYS_BINDS"]
        os.makedirs(os.path.dirname(path))
        open(path, "w").write("someone else's text\n")
        self.assertIn("left alone", self.ok.undo_write(path, "what we wrote\n", None))
        self.assertEqual(open(path).read(), "someone else's text\n")
        open(path, "w").write("what we wrote\n")
        self.assertIsNone(self.ok.undo_write(path, "what we wrote\n", "before\n"))
        self.assertEqual(open(path).read(), "before\n")

    def test_rollback_follows_a_symlink_and_keeps_it(self):
        real = os.path.join(self.tmp, "dotfiles-bindings.lua")
        shutil.move(self.bindings, real)
        os.symlink(real, self.bindings)
        before = open(real).read()
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind(), errors="Config error: bad")
        self.assertFalse(json.loads(r.stdout)["ok"])
        self.assertTrue(os.path.islink(self.bindings))
        self.assertEqual(open(real).read(), before)
        self.assertEqual([n for n in os.listdir(self.tmp) if n.endswith(".keys-tmp")], [])

    def test_a_rejected_settings_update_is_rolled_back_too(self):
        os.makedirs(os.path.dirname(self.env["OMARCHY_KEYS_BINDS"]))
        old = json.dumps({"schema": 1, "settings": {"binderKeys": "SUPER SHIFT ALT + K"}, "binds": []})
        open(self.env["OMARCHY_KEYS_BINDS"], "w").write(old)
        r, _ = self.cli("apply", "--json", errors="Config error: bad")
        self.assertFalse(json.loads(r.stdout)["ok"])
        self.assertEqual(open(self.env["OMARCHY_KEYS_BINDS"]).read(), old)

    def leftovers(self):
        return sorted(n for n in os.listdir(self.hypr) + os.listdir(os.path.dirname(self.env["OMARCHY_KEYS_BINDS"]))
                      if n.startswith(".") and n.endswith(".tmp"))

    def plant(self, victim, *paths):
        open(victim, "w").write("precious")
        for path in paths:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            os.symlink(victim, path)

    def test_a_link_planted_at_a_predictable_temp_or_backup_path_is_not_followed(self):
        victim = os.path.join(self.tmp, "victim.txt")
        lua, binds = self.env["OMARCHY_KEYS_LUA"], self.env["OMARCHY_KEYS_BINDS"]
        self.plant(victim, self.bindings + ".keys-tmp", self.bindings + ".tmp", self.bindings + ".keys-bak", lua + ".tmp", binds + ".tmp")
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind())
        self.assertTrue(json.loads(r.stdout)["ok"], r.stdout)
        os.remove(victim)
        self.plant(victim, lua + ".prev", binds + ".prev")
        r, _ = self.cli("apply", "--stdin", "--json", stdin=json.dumps({"binds": []}))
        self.assertTrue(json.loads(r.stdout)["ok"], r.stdout)
        self.assertEqual(open(victim).read(), "precious", "nothing was written through a planted link")
        self.assertIn("hypr.yinon_keys", open(self.bindings).read())

    def test_no_temporary_file_is_left_behind(self):
        self.cli("apply", "--stdin", "--json", stdin=self.first_bind())
        self.cli("apply", "--stdin", "--json", stdin=json.dumps({"binds": []}), errors="Config error: bad")
        self.assertEqual(self.leftovers(), [])

    def hold_lock(self):
        path = os.path.join(self.tmp, "state", "omarchy-bindings-lua.lock")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.addCleanup(os.close, fd)
        return fd

    def test_apply_gives_up_cleanly_while_another_command_holds_the_lock(self):
        fd = self.hold_lock()
        self.env["OMARCHY_KEYS_LOCK_WAIT"] = "0.3"
        before = open(self.bindings).read()
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind())
        out = json.loads(r.stdout)
        self.assertFalse(out["ok"])
        self.assertEqual(r.returncode, 1)
        self.assertTrue([e for e in out["errors"] if "another" in e], out)
        self.assertEqual(open(self.bindings).read(), before)
        self.assertFalse(os.path.exists(self.env["OMARCHY_KEYS_LUA"]))
        self.assertFalse(os.path.exists(self.env["OMARCHY_KEYS_BINDS"]))
        fcntl.flock(fd, fcntl.LOCK_UN)
        r, _ = self.cli("apply", "--stdin", "--json", stdin=self.first_bind())
        self.assertTrue(json.loads(r.stdout)["ok"], r.stdout)

    def test_uninstall_and_doctor_fix_also_wait_for_the_lock(self):
        self.cli("apply", "--stdin", "--json", stdin=self.first_bind())
        self.hold_lock()
        self.env["OMARCHY_KEYS_LOCK_WAIT"] = "0.3"
        before = open(self.bindings).read()
        r, _ = self.cli("uninstall")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(open(self.bindings).read(), before)
        open(self.bindings, "w").write("-- fresh file written by a migration\n")
        r, _ = self.cli("doctor", "--fix", "--no-live", "--json")
        self.assertNotIn("hypr.yinon_keys", open(self.bindings).read(), "the fix waited, gave up and wrote nothing")

    def test_overlapping_applies_are_serialised(self):
        original = open(self.bindings).read()
        self.cli("apply", "--stdin", "--json", stdin=self.first_bind())   # leaves the fake hyprctl in place
        open(self.bindings, "w").write(original)
        os.remove(self.env["OMARCHY_KEYS_LUA"])
        env = dict(os.environ, **self.env, PATH=os.path.join(self.tmp, "bin") + ":" + os.environ["PATH"], HYPRLAND_INSTANCE_SIGNATURE="test")
        procs = [subprocess.Popen([sys.executable, SCRIPT, "apply", "--stdin", "--json"], env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(8)]
        for p in procs:   # feed every one first: a waiting process reads its input only once it holds the lock
            p.stdin.write(self.first_bind())
            p.stdin.close()
        results = [(p.communicate(), p.returncode) for p in procs]
        self.assertEqual([rc for _, rc in results], [0] * 8, results)
        self.assertEqual(open(self.bindings).read().count("hypr.yinon_keys"), 1)
        self.assertIn("o.bind('SUPER + X'", open(self.bindings).read())
        self.assertEqual(self.leftovers(), [])

    def test_doctor_fix_restores_a_line_an_update_removed(self):
        self.cli("apply", "--stdin", "--json", stdin=json.dumps({"binds": []}))
        open(self.bindings, "w").write("-- fresh file written by a migration\n")
        r, _ = self.cli("doctor", "--fix", "--no-live", "--json")
        self.assertIn("hypr.yinon_keys", open(self.bindings).read())


class Installer(unittest.TestCase):
    """install.sh from a checkout, with a fake `omarchy`, over an installed copy that must survive a failed upgrade."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = os.path.join(self.tmp, "checkout")
        shutil.copytree(ROOT, self.src, ignore=shutil.ignore_patterns(".git", "tests", "docs", "__pycache__"))
        self.config = os.path.join(self.tmp, "config")
        self.target = os.path.join(self.config, "omarchy", "plugins", "io.github.yinon-mitin.keybind")
        os.makedirs(self.target)
        open(os.path.join(self.target, "installed.txt"), "w").write("the working plugin")
        self.fakes = os.path.join(self.tmp, "fakes")
        os.makedirs(self.fakes)

    def fake(self, name, script):
        path = os.path.join(self.fakes, name)
        open(path, "w").write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)

    def fake_mv(self, failing):
        """A `mv -T src dst` that fails for the given source suffixes ("new", "previous") and is the real one otherwise."""
        checks = " ".join('*/%s) exit 1;;' % f for f in failing)
        self.fake("mv", 'case "$2" in %s esac\nexec %s "$@"\n' % (checks, shutil.which("mv")))

    def install(self, validate_ok=True):
        self.fake("omarchy", 'if [ "$1 $2" = "plugin validate" ]; then %s; fi\nexit 0\n' % ("exit 0" if validate_ok else "exit 1"))
        self.fake("omarchy-shell", "exit 0\n")
        env = dict(os.environ, HOME=self.tmp, XDG_CONFIG_HOME=self.config, XDG_STATE_HOME=os.path.join(self.tmp, "state"),
                   PATH=self.fakes + ":" + os.environ["PATH"])
        env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        return subprocess.run(["bash", os.path.join(self.src, "install.sh")], capture_output=True, text=True, env=env)

    def stages(self):
        return [n for n in os.listdir(os.path.join(self.config, "omarchy")) if n.startswith(".keys-stage")]

    def assert_installed_copy_kept(self):
        self.assertEqual(open(os.path.join(self.target, "installed.txt")).read(), "the working plugin")
        self.assertEqual(self.stages(), [], "no staging folder is left behind")

    def test_a_good_upgrade_replaces_the_copy(self):
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.target, "manifest.json")))
        self.assertFalse(os.path.exists(os.path.join(self.target, "installed.txt")))
        self.assertEqual(self.stages(), [])

    def test_a_failed_validation_keeps_the_working_copy(self):
        r = self.install(validate_ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assert_installed_copy_kept()

    def test_a_failed_copy_keeps_the_working_copy(self):
        shutil.rmtree(os.path.join(self.src, "i18n"))
        r = self.install()
        self.assertNotEqual(r.returncode, 0)
        self.assert_installed_copy_kept()

    def test_a_failed_swap_puts_the_old_copy_back(self):
        self.fake_mv(["new"])
        r = self.install()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("the installed copy was kept", r.stderr)
        self.assert_installed_copy_kept()

    def test_when_even_the_restore_fails_the_old_copy_is_kept_and_named(self):
        self.fake_mv(["new", "previous"])
        r = self.install()
        self.assertNotEqual(r.returncode, 0)
        left = self.stages()
        self.assertEqual(len(left), 1, "the staging folder holding the old copy is not deleted")
        kept = os.path.join(self.config, "omarchy", left[0], "previous")
        self.assertEqual(open(os.path.join(kept, "installed.txt")).read(), "the working plugin")
        self.assertIn(kept, r.stderr, "the message says where the old copy is")

    def test_a_fresh_install_works_and_a_failed_one_leaves_nothing(self):
        shutil.rmtree(self.target)
        r = self.install(validate_ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.target))
        r = self.install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.target, "manifest.json")))


class Migration(Apply):
    def test_apply_brings_an_old_default_up_to_date_and_touches_nothing_else(self):
        os.makedirs(os.path.dirname(self.env["OMARCHY_KEYS_BINDS"]))
        mine = {"keys": "SUPER ALT + T", "label": "Telegram", "action": {"type": "launch", "value": "telegram.desktop"}, "replace": False, "enabled": True}
        with open(self.env["OMARCHY_KEYS_BINDS"], "w") as f:
            json.dump({"schema": 1, "settings": {"binderKeys": "SUPER SHIFT ALT + K", "labels": "mac"}, "binds": [mine]}, f)
        r, _ = self.cli("apply", "--json")
        self.assertTrue(json.loads(r.stdout)["ok"], r.stdout)
        saved = json.load(open(self.env["OMARCHY_KEYS_BINDS"]))
        self.assertEqual(saved["settings"]["binderKeys"], "SUPER SHIFT CTRL + K")
        self.assertEqual(saved["binds"], [mine])

    def test_a_file_with_an_invalid_entry_is_never_rewritten(self):
        os.makedirs(os.path.dirname(self.env["OMARCHY_KEYS_BINDS"]))
        text = json.dumps({"schema": 1, "settings": {"binderKeys": "SUPER SHIFT ALT + K"}, "binds": [{"keys": "oops +", "action": {"type": "launch", "value": "x"}}]})
        with open(self.env["OMARCHY_KEYS_BINDS"], "w") as f:
            f.write(text)
        self.cli("apply", "--json")
        self.assertEqual(open(self.env["OMARCHY_KEYS_BINDS"]).read(), text)


class BareKeys(Base):
    def test_a_plain_key_is_not_a_shortcut(self):
        for keys in ("A", "SPACE", "RETURN", "ESCAPE", "BACKSPACE", "LEFT", "5", "~"):
            bind, err = self.ok.validate_bind({"keys": keys, "action": {"type": "command", "value": "true"}})
            self.assertIsNone(bind, keys)
            self.assertIn("modifier", err)

    def test_keys_that_type_nothing_may_be_bound_bare(self):
        for keys in ("F6", "XF86DoNotDisturb", "XF86AudioMute", "CODE:150", "PRINT"):
            bind, err = self.ok.validate_bind({"keys": keys, "action": {"type": "command", "value": "true"}})
            self.assertIsNotNone(bind, "%s: %s" % (keys, err))
        bind, _ = self.ok.validate_bind({"keys": "SHIFT + A", "action": {"type": "command", "value": "true"}})
        self.assertIsNotNone(bind)


class Settings(Base):
    def test_hotkeys_follow_the_convention(self):
        doc, _ = self.ok.normalize_doc({})
        self.assertEqual(doc["settings"]["binderKeys"], "SUPER SHIFT CTRL + K")     # Ctrl: the control panel

    def test_the_old_default_follows_the_new_one_but_a_choice_is_kept(self):
        old, _ = self.ok.normalize_doc({"settings": {"binderKeys": "SUPER SHIFT ALT + K"}})
        self.assertEqual(old["settings"]["binderKeys"], "SUPER SHIFT CTRL + K")
        mine, _ = self.ok.normalize_doc({"settings": {"binderKeys": "super ctrl + b"}})
        self.assertEqual(mine["settings"]["binderKeys"], "SUPER CTRL + B")

    def test_generated_lua_uses_the_settings(self):
        doc, _ = self.ok.normalize_doc({"settings": {"binderKeys": "SUPER CTRL + B"}})
        text = self.ok.to_lua(doc)
        self.assertIn('bind("SUPER + CTRL + B", "Key binder"', text)


if __name__ == "__main__":
    unittest.main()
