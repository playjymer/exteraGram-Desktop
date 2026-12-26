/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QString>

namespace Extera {

// Generates a plain-text .tdesktop-palette adhering to the /unslop Graphite ramp.
[[nodiscard]] QByteArray BuildPaletteContent(
	const QString &preset,
	const QString &accentHex = u"#E83030"_q);

// Writes the palette under tdata/ and applies it natively via Window::Theme.
bool ApplyThemePreset(
	const QString &preset,
	const QString &accentHex = u"#E83030"_q);

} // namespace Extera
