# Symbol Passthrough

* Author: yu-miyamura500
* Version: 1.1
* NVDA compatibility: 2024.1 and later
* Repository: [yu-miyamura500/symbolPassthrough](https://github.com/yu-miyamura500/symbolPassthrough)
* Related issue: [nvdajp/nvdajp#758](https://github.com/nvdajp/nvdajp/issues/758)

## Overview

**Symbol Passthrough** allows NVDA to bypass its built-in punctuation/symbol pronunciation dictionary or preserve actual symbol characters across all symbols, passing punctuation and symbols directly to the speech synthesizer.

By default, NVDA replaces symbols (such as `/` in URLs or Japanese punctuation marks) with spoken words or spaces before sending text to the synthesizer. With certain SAPI 5 synthesizers (such as Create System Document Talker), receiving symbol names as ordinary words breaks phrase boundary detection and causes unnatural breathing pauses, especially in long URLs.

This add-on lets you pass raw punctuation and symbols directly to the synthesizer in bulk without manually editing hundreds of entries in NVDA's Punctuation/symbol pronunciation dialog.

Character-by-character navigation and spelling announcements continue to use NVDA's standard character and symbol descriptions.

## Settings

Open **NVDA menu** → **Preferences** → **Settings...** and select the **Symbol Passthrough** category.

### Mode

* **Off**: Disables the add-on and uses NVDA's standard punctuation/symbol processing.
* **Send raw punctuation/symbols without dictionary replacement (recommended)** [Default]: Bypasses NVDA's symbol dictionary replacement and sends text with raw punctuation and symbols directly to the synthesizer.
* **Send actual punctuation/symbols while keeping NVDA symbol level**: Follows NVDA's punctuation/symbol level while acting as if "Send actual symbol to synthesizer" were set to "always" for every symbol.

### Only apply when using SAPI 5 synthesizer

* **Default**: Checked (enabled)
* When checked, symbol passthrough is applied only while a **SAPI 5** synthesizer is active. Switching to another synthesizer (such as eSpeak NG, JTalk, or Windows OneCore) automatically falls back to NVDA's standard symbol processing.
* Uncheck this option if you also want symbol passthrough to apply to non-SAPI 5 synthesizers.

## Input Gestures

No shortcut key is assigned by default to avoid conflicts.

1. Open **NVDA menu** → **Preferences** → **Input Gestures...**.
2. Expand the **Symbol Passthrough** category.
3. Assign a gesture to **Cycle symbol passthrough mode**.

Pressing the assigned gesture cycles through the three modes in order:

1. `Symbol passthrough: send raw symbols`
2. `Symbol passthrough: keep symbol level and send symbols`
3. `Symbol passthrough off`

## Changelog

### Version 1.1

* Added **Off** to the **Mode** combo box and consolidated the enable checkbox into the mode selector.
* Updated the input gesture to cycle through all three modes.
* Bundled Japanese and English add-on help documentation.

### Version 1.0

* Initial release.
