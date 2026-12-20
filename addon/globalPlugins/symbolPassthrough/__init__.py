# -*- coding: UTF-8 -*-
# Symbol Passthrough add-on for NVDA
# Related issue: https://github.com/nvdajp/nvdajp/issues/758
# Covered by the GNU General Public License, version 2 or later.

from __future__ import annotations

import re
from typing import Callable

import addonHandler
import characterProcessing
import config
import globalPluginHandler
from gui import guiHelper
from gui.settingsDialogs import NVDASettingsDialog, SettingsPanel
from logHandler import log
import scriptHandler
import synthDriverHandler
import ui
import wx

try:
	addonHandler.initTranslation()
except Exception:
	pass

CONF_SECTION = "symbolPassthrough"
MODE_OFF = "off"
MODE_BYPASS = "bypass"
MODE_PRESERVE_ONLY = "preserveOnly"

MODE_ORDER: tuple[str, ...] = (
	MODE_OFF,
	MODE_BYPASS,
	MODE_PRESERVE_ONLY,
)

# Cycle order for input gesture: bypass -> preserveOnly -> off -> bypass
CYCLE_ORDER: tuple[str, ...] = (
	MODE_BYPASS,
	MODE_PRESERVE_ONLY,
	MODE_OFF,
)

_CONF_SPEC = {
	"mode": (
		f'option("{MODE_OFF}", "{MODE_BYPASS}", "{MODE_PRESERVE_ONLY}", '
		f'default="{MODE_BYPASS}")'
	),
	"sapi5Only": "boolean(default=True)",
}

_origProcessSpeechSymbols: Callable[[str, str, characterProcessing.SymbolLevel], str] | None = None


def _ensureConfigSpec() -> None:
	"""Register the add-on configuration specification if not yet present."""
	if CONF_SECTION not in config.conf.spec:
		config.conf.spec[CONF_SECTION] = _CONF_SPEC.copy()


def _migrateLegacyConfig() -> None:
	"""Migrate v1.0 'enabled = False' setting to 'mode = off' if present."""
	try:
		profiles = getattr(config.conf, "profiles", None)
		if not profiles:
			return
		for prof in profiles:
			if not prof or CONF_SECTION not in prof:
				continue
			sec = prof[CONF_SECTION]
			if isinstance(sec, dict) and "enabled" in sec:
				raw_enabled = sec.pop("enabled")
				if str(raw_enabled).strip().lower() in ("false", "0", "no"):
					sec["mode"] = MODE_OFF
	except Exception:
		log.debugWarning("symbolPassthrough: legacy config migration skipped", exc_info=True)


def _fetchSymbolProcessor(locale: str) -> characterProcessing.SpeechSymbolProcessor:
	"""Fetch the SpeechSymbolProcessor for locale, falling back to 'en' like NVDA core."""
	processors = characterProcessing._localeSpeechSymbolProcessors
	try:
		return processors.fetchLocaleData(locale)
	except LookupError:
		if not locale.startswith("en_"):
			return processors.fetchLocaleData("en")
		raise


def processTextWithPreserveAlways(
	processor: characterProcessing.SpeechSymbolProcessor,
	text: str,
	level: characterProcessing.SymbolLevel,
) -> str:
	"""Process text like SpeechSymbolProcessor.processText, forcing preserve=always for all symbols."""

	def _repl(m: re.Match) -> str:
		group = m.lastgroup
		if group == "rstripSpace":
			return ""

		if group == "repeated":
			matched = m.group()
			symbol = processor.computedSymbols[matched[0]]
			if level >= symbol.level:
				return f"  {len(matched)} {symbol.replacement} "
			return matched

		matched = m.group()
		if group == "simple":
			symbol = processor.computedSymbols[matched]
			replacement = symbol.replacement
		else:
			index = int(group[1:])
			symbol = processor._computedComplexSymbolsList[index]
			replacement = processor._replaceGroups(m, symbol.replacement)

		if level >= symbol.level and replacement:
			return f" {replacement}{matched}"
		return matched

	return processor._regexp.sub(_repl, text)


def _shouldApplyForCurrentSynth(sapi5Only: bool) -> bool:
	"""Return True if the add-on should process speech for the active synthesizer."""
	if not sapi5Only:
		return True
	synth = synthDriverHandler.getSynth()
	return bool(synth and getattr(synth, "name", None) == "sapi5")


def _hookedProcessSpeechSymbols(
	locale: str,
	text: str,
	level: characterProcessing.SymbolLevel,
) -> str:
	"""Intercept characterProcessing.processSpeechSymbols according to add-on settings."""
	orig = _origProcessSpeechSymbols
	if orig is None:
		return text

	try:
		_ensureConfigSpec()
		conf = config.conf[CONF_SECTION]
		mode = conf["mode"]
		sapi5Only = bool(conf["sapi5Only"])
	except Exception:
		log.debugWarning("symbolPassthrough: failed reading config; falling back", exc_info=True)
		return orig(locale, text, level)

	if mode == MODE_OFF or level == characterProcessing.SymbolLevel.CHAR:
		return orig(locale, text, level)

	if not _shouldApplyForCurrentSynth(sapi5Only):
		return orig(locale, text, level)

	if mode == MODE_BYPASS:
		return text

	if mode == MODE_PRESERVE_ONLY:
		try:
			processor = _fetchSymbolProcessor(locale)
			return processTextWithPreserveAlways(processor, text, level)
		except Exception:
			log.debugWarning("symbolPassthrough: preserveOnly failed; falling back", exc_info=True)
			return orig(locale, text, level)

	return orig(locale, text, level)


class SymbolPassthroughSettingsPanel(SettingsPanel):
	"""NVDA Settings panel for Symbol Passthrough."""

	# Translators: Title of the settings panel in NVDA Settings.
	title = _("Symbol Passthrough")

	def makeSettings(self, settingsSizer: wx.Sizer) -> None:
		_ensureConfigSpec()
		conf = config.conf[CONF_SECTION]
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		self._modeKeys = list(MODE_ORDER)
		modeLabels = [
			# Translators: Mode option to disable symbol passthrough.
			_("Off"),
			# Translators: Mode option that passes raw symbols to the synthesizer without replacement.
			_("Send raw punctuation/symbols without dictionary replacement (recommended)"),
			# Translators: Mode option that keeps raw symbols while respecting NVDA's symbol level.
			_("Send actual punctuation/symbols while keeping NVDA symbol level"),
		]
		self.modeChoice = sHelper.addLabeledControl(
			# Translators: Label for the mode choice control.
			_("&Mode:"),
			wx.Choice,
			choices=modeLabels,
		)
		curMode = conf["mode"]
		modeIndex = self._modeKeys.index(curMode) if curMode in self._modeKeys else self._modeKeys.index(MODE_BYPASS)
		self.modeChoice.SetSelection(modeIndex)
		self.modeChoice.Bind(wx.EVT_CHOICE, self._onModeChanged)

		self.sapi5OnlyCheckBox = sHelper.addItem(
			# Translators: Checkbox label to restrict the add-on to SAPI 5 synthesizers.
			wx.CheckBox(self, label=_("Only apply when using &SAPI 5 synthesizer")),
		)
		self.sapi5OnlyCheckBox.SetValue(bool(conf["sapi5Only"]))

		self._updateControlStates()

	def _onModeChanged(self, evt: wx.CommandEvent) -> None:
		self._updateControlStates()
		evt.Skip()

	def _updateControlStates(self) -> None:
		sel = self.modeChoice.GetSelection()
		isActive = 0 <= sel < len(self._modeKeys) and self._modeKeys[sel] != MODE_OFF
		self.sapi5OnlyCheckBox.Enable(isActive)

	def onSave(self) -> None:
		_ensureConfigSpec()
		conf = config.conf[CONF_SECTION]
		sel = self.modeChoice.GetSelection()
		if 0 <= sel < len(self._modeKeys):
			conf["mode"] = self._modeKeys[sel]
		conf["sapi5Only"] = self.sapi5OnlyCheckBox.IsChecked()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	"""Global plugin that hooks symbol processing to pass symbols directly to synthesizers."""

	# Translators: Category name for input gestures belonging to this add-on.
	scriptCategory = _("Symbol Passthrough")

	def __init__(self) -> None:
		super().__init__()
		_ensureConfigSpec()
		_migrateLegacyConfig()
		self._installHook()
		if SymbolPassthroughSettingsPanel not in NVDASettingsDialog.categoryClasses:
			NVDASettingsDialog.categoryClasses.append(SymbolPassthroughSettingsPanel)

	def _installHook(self) -> None:
		global _origProcessSpeechSymbols
		if characterProcessing.processSpeechSymbols is not _hookedProcessSpeechSymbols:
			_origProcessSpeechSymbols = characterProcessing.processSpeechSymbols
			characterProcessing.processSpeechSymbols = _hookedProcessSpeechSymbols

	def _uninstallHook(self) -> None:
		global _origProcessSpeechSymbols
		if (
			characterProcessing.processSpeechSymbols is _hookedProcessSpeechSymbols
			and _origProcessSpeechSymbols is not None
		):
			characterProcessing.processSpeechSymbols = _origProcessSpeechSymbols
		_origProcessSpeechSymbols = None

	def terminate(self) -> None:
		try:
			if SymbolPassthroughSettingsPanel in NVDASettingsDialog.categoryClasses:
				NVDASettingsDialog.categoryClasses.remove(SymbolPassthroughSettingsPanel)
		except Exception:
			log.debugWarning("symbolPassthrough: failed removing settings panel", exc_info=True)
		self._uninstallHook()
		super().terminate()

	@scriptHandler.script(
		# Translators: Input gesture description to cycle through symbol passthrough modes.
		description=_("Cycle symbol passthrough mode"),
		speakOnDemand=True,
	)
	def script_toggleSymbolPassthrough(self, gesture) -> None:
		_ensureConfigSpec()
		conf = config.conf[CONF_SECTION]
		curMode = conf["mode"]
		if curMode in CYCLE_ORDER:
			nextIndex = (CYCLE_ORDER.index(curMode) + 1) % len(CYCLE_ORDER)
			newMode = CYCLE_ORDER[nextIndex]
		else:
			newMode = MODE_BYPASS
		conf["mode"] = newMode

		if newMode == MODE_OFF:
			# Translators: Spoken announcement when symbol passthrough mode is set to off.
			ui.message(_("Symbol passthrough off"))
		elif newMode == MODE_BYPASS:
			# Translators: Spoken announcement when symbol passthrough mode is set to send raw symbols.
			ui.message(_("Symbol passthrough: send raw symbols"))
		else:
			# Translators: Spoken announcement when symbol passthrough mode keeps symbol level and sends symbols.
			ui.message(_("Symbol passthrough: keep symbol level and send symbols"))
