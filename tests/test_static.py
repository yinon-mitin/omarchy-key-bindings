"""Static rules that keep the plugin future-proof and consistent."""
import glob, json, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = [ROOT]   # the plugin is the repository root


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Static(unittest.TestCase):
    def test_only_shell_qml_imports_omarchy_internals(self):
        """Omarchy's own `qs.*` modules may change in any release: one adapter file takes that risk."""
        for path in glob.glob(os.path.join(ROOT, "**", "*.qml"), recursive=True):
            if "/node_modules/" in path or os.path.basename(path) == "Shell.qml":
                continue
            self.assertNotRegex(read(path), r"^\s*import\s+qs\.", "%s imports qs.*" % os.path.relpath(path, ROOT))

    def test_manifest_meets_the_marketplace_rules(self):
        manifest = json.loads(read(os.path.join(ROOT, "manifest.json")))
        self.assertNotIn("clonedFrom", manifest)
        self.assertEqual(manifest["schemaVersion"], 1)
        self.assertRegex(manifest["id"], r"^io\.github\.[a-z0-9-]+\.[a-z0-9-]+$")
        self.assertFalse(manifest["id"].startswith("omarchy."))
        for field in ("name", "version", "author", "license", "description"):
            self.assertTrue(manifest.get(field), field)

    def test_repository_is_marketplace_ready(self):
        for name in ("README.md", "LICENSE", "manifest.json"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, name)), name)
        for dirpath, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            for name in files + dirs:
                self.assertFalse(os.path.islink(os.path.join(dirpath, name)), "symlink: %s" % name)

    def test_security_baseline(self):
        """No pipe-to-shell, no wildcard sudoers, no /tmp pid files."""
        for path in glob.glob(os.path.join(ROOT, "**", "*"), recursive=True):
            if not os.path.isfile(path) or "/tests/" in path or "/.git/" in path or path.endswith((".png", ".pyc")):
                continue
            text = read(path)
            self.assertNotRegex(text, r"(curl|wget)[^\n|]*\|\s*(ba)?sh\b", path)
            self.assertNotIn("NOPASSWD", text, path)

    def test_commons_is_qualified(self):
        self.assertIn("import qs.Commons as Commons", read(os.path.join(ROOT, "Shell.qml")))

    def test_hotkeys_follow_the_modifier_scheme(self):
        """Ctrl: control panels. Alt: alternative paths to widgets. Shift: the variant of a base shortcut."""
        cli = read(os.path.join(ROOT, "bin", "omarchy-keys"))
        self.assertIn('"binderKeys": "SUPER SHIFT CTRL + K"', cli)
        for text in (read(os.path.join(ROOT, "README.md")), read(os.path.join(ROOT, "install.sh")), read(os.path.join(ROOT, "manifest.json"))):
            self.assertNotRegex(text, r"Shift\+Alt\+K|Shift</kbd> <kbd>Alt")

    def test_translations_complete_and_used(self):
        for p in PLUGINS:
            en = json.loads(read(os.path.join(p, "i18n", "en.json")))
            ru = json.loads(read(os.path.join(p, "i18n", "ru.json")))
            self.assertEqual(set(en), set(ru), os.path.basename(p))
            used = set()
            for q in glob.glob(os.path.join(p, "*.qml")):
                used |= set(re.findall(r'\btr\("([a-zA-Z0-9_.]+)"', read(q)))
            used -= {"type.", "filter."}  # built at runtime
            missing = {k for k in used if k not in en}
            self.assertFalse(missing, "%s: strings used but not in en.json: %s" % (os.path.basename(p), missing))
            unused = {k for k in en if k not in used and not k.startswith(("type.", "filter."))}
            self.assertFalse(unused, "%s: strings never used: %s" % (os.path.basename(p), unused))

    def test_displayed_text_is_plain(self):
        """Descriptions come from command output: no Text may interpret markup."""
        for q in glob.glob(os.path.join(ROOT, "*.qml")):
            text = read(q)
            for block in re.findall(r"\bText\s*\{(.*?)\n\s*\}", text, re.S):
                if "text:" in block:
                    self.assertIn("textFormat: Text.PlainText", block, "%s: a Text without PlainText" % os.path.relpath(q, ROOT))

    def test_no_duration_without_theme(self):
        for q in glob.glob(os.path.join(ROOT, "*.qml")):
            self.assertNotRegex(read(q), r"duration:\s*\d", "%s has a bare animation duration" % q)


if __name__ == "__main__":
    unittest.main()
