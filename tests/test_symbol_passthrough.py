"""Unit tests for symbolPassthrough using NVDA's source modules."""

from __future__ import annotations

import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

def _resolve_nvda_source() -> Path | None:
	env_dir = os.environ.get("NVDA_SOURCE_DIR")
	if env_dir:
		p = Path(env_dir)
		return p if p.is_dir() else None
	for repo_name in ("nvdajp", "nvda"):
		candidate = Path.home() / repo_name / "source"
		if candidate.is_dir():
			return candidate
	return None


NVDA_SOURCE = _resolve_nvda_source()
ADDON_PLUGIN_INIT = (
	Path(__file__).resolve().parents[1]
	/ "addon"
	/ "globalPlugins"
	/ "symbolPassthrough"
	/ "__init__.py"
)


def _load_plugin_module():
	"""Load the globalPlugin module in a lightweight mocked NVDA environment."""
	if NVDA_SOURCE is None:
		raise unittest.SkipTest("NVDA source directory not found (set NVDA_SOURCE_DIR to run tests)")
	if str(NVDA_SOURCE) not in sys.path:
		sys.path.insert(0, str(NVDA_SOURCE))

	import globalVars

	globalVars.appDir = str(NVDA_SOURCE)
	globalVars.appArgs.configPath = str(Path(__file__).resolve().parent)
	os.chdir(NVDA_SOURCE)

	# Provide lightweight stubs for GUI/NVDA runtime modules not needed in headless unit tests.
	class _DummyConfig:
		def __init__(self):
			self.spec = {}
			self.profiles = [{}]
			self._data = {
				"speech": {
					"symbolDictionaries": ["cldr"],
				},
			}

		def __getitem__(self, key):
			if key not in self._data:
				self._data[key] = {
					"mode": "bypass",
					"sapi5Only": True,
				}
			return self._data[key]

	dummy_config_mod = types.ModuleType("config")
	dummy_config_mod.conf = _DummyConfig()
	dummy_config_mod.post_configProfileSwitch = mock.MagicMock()

	dummy_addon_mod = types.ModuleType("addonHandler")
	dummy_addon_mod.initTranslation = lambda: None
	dummy_addon_mod.getRunningAddons = lambda: []

	dummy_gp_mod = types.ModuleType("globalPluginHandler")

	class _DummyGlobalPlugin:
		def terminate(self):
			pass

	dummy_gp_mod.GlobalPlugin = _DummyGlobalPlugin

	dummy_gui_mod = types.ModuleType("gui")
	dummy_gui_helper = types.ModuleType("gui.guiHelper")
	dummy_gui_helper.BoxSizerHelper = object
	dummy_settings_dialogs = types.ModuleType("gui.settingsDialogs")

	class _DummySettingsPanel:
		pass

	class _DummyNVDASettingsDialog:
		categoryClasses = []

	dummy_settings_dialogs.SettingsPanel = _DummySettingsPanel
	dummy_settings_dialogs.NVDASettingsDialog = _DummyNVDASettingsDialog
	dummy_gui_mod.guiHelper = dummy_gui_helper
	dummy_gui_mod.settingsDialogs = dummy_settings_dialogs

	dummy_log_mod = types.ModuleType("logHandler")
	dummy_log_mod.log = mock.MagicMock()

	dummy_script_mod = types.ModuleType("scriptHandler")
	dummy_script_mod.script = lambda **kwargs: (lambda fn: fn)

	dummy_synth_mod = types.ModuleType("synthDriverHandler")
	dummy_synth_mod._synth = types.SimpleNamespace(name="sapi5")
	dummy_synth_mod.getSynth = lambda: dummy_synth_mod._synth

	dummy_ui_mod = types.ModuleType("ui")
	dummy_ui_mod.messages = []
	dummy_ui_mod.message = lambda msg: dummy_ui_mod.messages.append(msg)

	dummy_wx = types.ModuleType("wx")
	dummy_wx.EVT_CHECKBOX = object()
	dummy_wx.EVT_CHOICE = object()
	dummy_wx.CheckBox = object
	dummy_wx.Choice = object
	dummy_wx.Sizer = object
	dummy_wx.CommandEvent = object

	import builtins

	if not hasattr(builtins, "_"):
		builtins._ = lambda s: s
	if not hasattr(builtins, "pgettext"):
		builtins.pgettext = lambda ctx, s: s

	stubs = {
		"addonHandler": dummy_addon_mod,
		"config": dummy_config_mod,
		"globalPluginHandler": dummy_gp_mod,
		"gui": dummy_gui_mod,
		"gui.guiHelper": dummy_gui_helper,
		"gui.settingsDialogs": dummy_settings_dialogs,
		"logHandler": dummy_log_mod,
		"scriptHandler": dummy_script_mod,
		"synthDriverHandler": dummy_synth_mod,
		"ui": dummy_ui_mod,
		"wx": dummy_wx,
	}

	with mock.patch.dict(sys.modules, stubs):
		import characterProcessing  # noqa: E402 (real NVDA module)

		if not characterProcessing._symbolDictionaryDefinitions:
			characterProcessing.initialize()

		spec = importlib.util.spec_from_file_location("symbolPassthrough_plugin", ADDON_PLUGIN_INIT)
		mod = importlib.util.module_from_spec(spec)
		assert spec.loader is not None
		spec.loader.exec_module(mod)
		return mod, characterProcessing, dummy_config_mod, dummy_synth_mod, dummy_ui_mod, dummy_settings_dialogs


class TestSymbolPassthrough(unittest.TestCase):
	def setUp(self) -> None:
		(
			self.mod,
			self.cp,
			self.config_mod,
			self.synth_mod,
			self.ui_mod,
			self.settings_dialogs,
		) = _load_plugin_module()
		self.orig_fn = self.cp.processSpeechSymbols
		self.plugin = self.mod.GlobalPlugin()

	def tearDown(self) -> None:
		self.plugin.terminate()
		self.assertIs(self.cp.processSpeechSymbols, self.orig_fn)

	def test_bypass_mode_passes_raw_url_and_japanese_punctuation(self) -> None:
		url = "https://example.com/a/b/c?x=1&y=2"
		jp = "こんにちは。今日は、テストです！"
		self.assertEqual(
			self.cp.processSpeechSymbols("ja", url, self.cp.SymbolLevel.SOME),
			url,
		)
		self.assertEqual(
			self.cp.processSpeechSymbols("ja", jp, self.cp.SymbolLevel.SOME),
			jp,
		)

	def test_char_level_still_uses_original_processing(self) -> None:
		res = self.cp.processSpeechSymbols("ja", "/", self.cp.SymbolLevel.CHAR)
		self.assertIn("スラッシュ", res)

	def test_off_mode_uses_original_processing(self) -> None:
		self.config_mod.conf["symbolPassthrough"]["mode"] = "off"
		res = self.cp.processSpeechSymbols("ja", "a/b", self.cp.SymbolLevel.SOME)
		self.assertIn("スラッシュ", res)
		self.assertNotIn("/", res)

	def test_preserve_only_mode_keeps_raw_symbols_at_all_levels(self) -> None:
		self.config_mod.conf["symbolPassthrough"]["mode"] = "preserveOnly"
		res_none = self.cp.processSpeechSymbols("ja", "こんにちは。a/b", self.cp.SymbolLevel.NONE)
		self.assertEqual(res_none, "こんにちは。a/b")

		res_some = self.cp.processSpeechSymbols("ja", "a/b", self.cp.SymbolLevel.SOME)
		self.assertIn("スラッシュ", res_some)
		self.assertIn("/", res_some)

	def test_sapi5_only_default_and_filtering(self) -> None:
		self.assertEqual(self.mod._CONF_SPEC["sapi5Only"], "boolean(default=True)")
		self.assertTrue(self.config_mod.conf["symbolPassthrough"]["sapi5Only"])

		self.synth_mod._synth.name = "jtalk"
		res_jtalk = self.cp.processSpeechSymbols("ja", "a/b", self.cp.SymbolLevel.SOME)
		self.assertIn("スラッシュ", res_jtalk)

		self.synth_mod._synth.name = "sapi5"
		res_sapi5 = self.cp.processSpeechSymbols("ja", "a/b", self.cp.SymbolLevel.SOME)
		self.assertEqual(res_sapi5, "a/b")

		self.config_mod.conf["symbolPassthrough"]["sapi5Only"] = False
		self.synth_mod._synth.name = "jtalk"
		res_jtalk_all = self.cp.processSpeechSymbols("ja", "a/b", self.cp.SymbolLevel.SOME)
		self.assertEqual(res_jtalk_all, "a/b")

	def test_cycle_script_cycles_three_modes_and_announces(self) -> None:
		self.assertEqual(self.config_mod.conf["symbolPassthrough"]["mode"], "bypass")
		self.plugin.script_toggleSymbolPassthrough(None)
		self.assertEqual(self.config_mod.conf["symbolPassthrough"]["mode"], "preserveOnly")
		self.plugin.script_toggleSymbolPassthrough(None)
		self.assertEqual(self.config_mod.conf["symbolPassthrough"]["mode"], "off")
		self.plugin.script_toggleSymbolPassthrough(None)
		self.assertEqual(self.config_mod.conf["symbolPassthrough"]["mode"], "bypass")
		self.assertEqual(len(self.ui_mod.messages), 3)

	def test_legacy_enabled_false_migrates_to_off(self) -> None:
		self.config_mod.conf.profiles = [{"symbolPassthrough": {"enabled": "False", "mode": "bypass"}}]
		self.mod._migrateLegacyConfig()
		self.assertNotIn("enabled", self.config_mod.conf.profiles[0]["symbolPassthrough"])
		self.assertEqual(self.config_mod.conf.profiles[0]["symbolPassthrough"]["mode"], "off")

	def test_settings_panel_registered_and_removed(self) -> None:
		self.assertIn(
			self.mod.SymbolPassthroughSettingsPanel,
			self.settings_dialogs.NVDASettingsDialog.categoryClasses,
		)
		self.plugin.terminate()
		self.assertNotIn(
			self.mod.SymbolPassthroughSettingsPanel,
			self.settings_dialogs.NVDASettingsDialog.categoryClasses,
		)

	def test_bundled_docs_and_manifest_doc_file_name(self) -> None:
		project_root = Path(__file__).resolve().parents[1]
		sys.path.insert(0, str(project_root))
		try:
			import build as build_mod

			build_mod.compile_docs(project_root / "addon")
		finally:
			sys.path.remove(str(project_root))

		manifest_text = (project_root / "addon" / "manifest.ini").read_text(encoding="utf-8")
		self.assertIn("docFileName = readme.html", manifest_text)
		self.assertIn("version = 1.1", manifest_text)

		ja_html = (project_root / "addon" / "doc" / "ja" / "readme.html").read_text(encoding="utf-8")
		en_html = (project_root / "addon" / "doc" / "en" / "readme.html").read_text(encoding="utf-8")
		self.assertIn('<html lang="ja">', ja_html)
		self.assertIn("<h1>句読点・記号パススルー（Symbol Passthrough）</h1>", ja_html)
		self.assertIn('<html lang="en">', en_html)
		self.assertIn("<h1>Symbol Passthrough</h1>", en_html)


if __name__ == "__main__":
	unittest.main()
