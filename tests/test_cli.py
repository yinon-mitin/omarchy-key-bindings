"""Tests for bin/omarchy-keys: validation, the generated Lua, apply with rollback, doctor --fix."""
import importlib.machinery, importlib.util, json, os, shutil, stat, subprocess, sys, tempfile, unittest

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
    def stub_hyprctl(self, errors_text):
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir, exist_ok=True)
        marker = os.path.join(self.tmp, "reloads")
        path = os.path.join(bin_dir, "hyprctl")
        open(path, "w").write("#!/bin/sh\n[ \"$1\" = reload ] && echo r >> %s\n[ \"$1\" = configerrors ] && cat %s\nexit 0\n" % (marker, os.path.join(self.tmp, "errors")))
        open(os.path.join(self.tmp, "errors"), "w").write(errors_text)
        os.chmod(path, 0o755)
        return bin_dir, marker

    def cli(self, *args, stdin=None, errors=""):
        bin_dir, marker = self.stub_hyprctl(errors)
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

    def test_doctor_fix_restores_a_line_an_update_removed(self):
        self.cli("apply", "--stdin", "--json", stdin=json.dumps({"binds": []}))
        open(self.bindings, "w").write("-- fresh file written by a migration\n")
        r, _ = self.cli("doctor", "--fix", "--no-live", "--json")
        self.assertIn("hypr.yinon_keys", open(self.bindings).read())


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
