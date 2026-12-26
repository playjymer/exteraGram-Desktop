/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#include "extera/extera_theme.h"

#include "core/application.h"
#include "window/themes/window_theme.h"

#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QSaveFile>
#include <QtGui/QColor>

namespace Extera {
namespace {

[[nodiscard]] QString NormalizeHex(const QString &hex, const QString &fallback) {
	const auto c = QColor(hex);
	return c.isValid() ? c.name(QColor::HexRgb) : fallback;
}

[[nodiscard]] QString Darken(const QString &hex, int factor) {
	const auto c = QColor(hex);
	return c.isValid() ? c.darker(factor).name(QColor::HexRgb) : hex;
}

[[nodiscard]] QString MixWithBg(const QString &fgHex, const QString &bgHex, float t) {
	const auto fg = QColor(fgHex);
	const auto bg = QColor(bgHex);
	if (!fg.isValid() || !bg.isValid()) {
		return bgHex;
	}
	const auto mix = [t](int a, int b) {
		return std::clamp(int(a * t + b * (1.f - t)), 0, 255);
	};
	return QColor(
		mix(fg.red(), bg.red()),
		mix(fg.green(), bg.green()),
		mix(fg.blue(), bg.blue())).name(QColor::HexRgb);
}

} // namespace

QByteArray BuildPaletteContent(
		const QString &preset,
		const QString &accentHex) {
	const auto amoled = (preset == u"amoled"_q);
	const auto accent = NormalizeHex(accentHex, u"#e83030"_q);
	const auto accentOver = Darken(accent, 112);
	const auto accentRipple = Darken(accent, 125);

	// /unslop Graphite ramp (or AMOLED #000000 variant) with single accent.
	const auto bgDeep = amoled ? u"#000000"_q : u"#0f0f10"_q;
	const auto bgBase = amoled ? u"#050505"_q : u"#141415"_q;
	const auto bgCard = amoled ? u"#0c0c0d"_q : u"#19191b"_q;
	const auto bgRaised = amoled ? u"#161618"_q : u"#232325"_q;
	const auto bgRipple = amoled ? u"#1e1e20"_q : u"#2a2a2d"_q;
	const auto hairline = u"#ededed14"_q; // primary text at ~8% opacity
	const auto textPrimary = u"#ededed"_q;
	const auto textSecondary = u"#a1a1a6"_q;
	const auto textMuted = u"#85858b"_q;
	const auto msgOut = MixWithBg(accent, bgCard, 0.14f);
	const auto msgOutSel = MixWithBg(accent, bgRaised, 0.24f);
	const auto activeRow = MixWithBg(accent, bgRaised, 0.18f);

	QStringList lines;
	lines.reserve(96);
	const auto put = [&](QLatin1String key, const QString &val) {
		lines.append(key + u": "_q + val + u";"_q);
	};

	put(qstr("windowBg"), bgBase);
	put(qstr("windowFg"), textPrimary);
	put(qstr("windowBgOver"), bgRaised);
	put(qstr("windowBgRipple"), bgRipple);
	put(qstr("windowFgOver"), textPrimary);
	put(qstr("windowSubTextFg"), textSecondary);
	put(qstr("windowSubTextFgOver"), textPrimary);
	put(qstr("windowBoldFg"), textPrimary);
	put(qstr("windowBoldFgOver"), textPrimary);
	put(qstr("windowBgActive"), accent);
	put(qstr("windowFgActive"), u"#ffffff"_q);
	put(qstr("windowActiveTextFg"), accent);
	put(qstr("windowShadowFg"), u"#000000"_q);
	put(qstr("windowShadowFgFallback"), bgDeep);

	put(qstr("activeButtonBg"), accent);
	put(qstr("activeButtonBgOver"), accentOver);
	put(qstr("activeButtonBgRipple"), accentRipple);
	put(qstr("activeButtonFg"), u"#ffffff"_q);
	put(qstr("activeButtonFgOver"), u"#ffffff"_q);
	put(qstr("activeButtonSecondaryFg"), u"#edededcc"_q);
	put(qstr("activeButtonSecondaryFgOver"), u"#edededcc"_q);
	put(qstr("activeLineFg"), accent);
	put(qstr("activeLineFgError"), u"#e5484d"_q);

	put(qstr("lightButtonBg"), bgCard);
	put(qstr("lightButtonBgOver"), bgRaised);
	put(qstr("lightButtonBgRipple"), bgRipple);
	put(qstr("lightButtonFg"), accent);
	put(qstr("lightButtonFgOver"), accent);

	put(qstr("menuBg"), bgCard);
	put(qstr("menuBgOver"), bgRaised);
	put(qstr("menuBgRipple"), bgRipple);
	put(qstr("menuIconFg"), textMuted);
	put(qstr("menuIconFgOver"), textPrimary);
	put(qstr("menuSeparatorFg"), hairline);
	put(qstr("menuFgDisabled"), textMuted);

	put(qstr("titleBg"), bgDeep);
	put(qstr("titleBgActive"), bgDeep);
	put(qstr("titleButtonBg"), bgDeep);
	put(qstr("titleButtonFg"), textMuted);
	put(qstr("titleButtonBgOver"), bgRaised);
	put(qstr("titleButtonFgOver"), textPrimary);
	put(qstr("titleButtonBgActive"), bgDeep);
	put(qstr("titleButtonFgActive"), textSecondary);
	put(qstr("titleButtonBgActiveOver"), bgRaised);
	put(qstr("titleButtonFgActiveOver"), textPrimary);
	put(qstr("titleButtonCloseBg"), bgDeep);
	put(qstr("titleButtonCloseFg"), textMuted);
	put(qstr("titleButtonCloseBgOver"), u"#e5484d"_q);
	put(qstr("titleButtonCloseFgOver"), u"#ffffff"_q);
	put(qstr("titleButtonCloseBgActive"), bgDeep);
	put(qstr("titleButtonCloseFgActive"), textSecondary);
	put(qstr("titleButtonCloseBgActiveOver"), u"#e5484d"_q);
	put(qstr("titleButtonCloseFgActiveOver"), u"#ffffff"_q);

	put(qstr("boxBg"), bgCard);
	put(qstr("boxTextFg"), textPrimary);
	put(qstr("boxTitleFg"), textPrimary);
	put(qstr("boxTitleAdditionalFg"), textMuted);
	put(qstr("boxTitleCloseFg"), textMuted);
	put(qstr("boxTitleCloseFgOver"), textPrimary);
	put(qstr("topBarBg"), bgDeep);

	put(qstr("dialogsBg"), bgDeep);
	put(qstr("dialogsBgOver"), bgCard);
	put(qstr("dialogsBgActive"), activeRow);
	put(qstr("dialogsNameFg"), textPrimary);
	put(qstr("dialogsNameFgOver"), textPrimary);
	put(qstr("dialogsNameFgActive"), textPrimary);
	put(qstr("dialogsTextFg"), textSecondary);
	put(qstr("dialogsTextFgOver"), textSecondary);
	put(qstr("dialogsTextFgActive"), textPrimary);
	put(qstr("dialogsUnreadBg"), accent);
	put(qstr("dialogsUnreadBgOver"), accentOver);
	put(qstr("dialogsUnreadBgMuted"), bgRipple);
	put(qstr("dialogsUnreadBgMutedOver"), textMuted);
	put(qstr("dialogsUnreadBgActive"), accent);

	put(qstr("msgInBg"), bgCard);
	put(qstr("msgInBgSelected"), bgRaised);
	put(qstr("msgOutBg"), msgOut);
	put(qstr("msgOutBgSelected"), msgOutSel);
	put(qstr("msgInShadow"), u"#00000000"_q);
	put(qstr("msgOutShadow"), u"#00000000"_q);
	put(qstr("msgInDateFg"), textMuted);
	put(qstr("msgOutDateFg"), textSecondary);
	put(qstr("msgInReplyBarColor"), accent);
	put(qstr("msgOutReplyBarColor"), accent);
	put(qstr("historyTextInFg"), textPrimary);
	put(qstr("historyTextOutFg"), textPrimary);
	put(qstr("historyLinkInFg"), accent);
	put(qstr("historyLinkOutFg"), textPrimary);
	put(qstr("historyOutIconFg"), accent);
	put(qstr("historyComposeAreaBg"), bgDeep);
	put(qstr("historyComposeAreaFg"), textPrimary);

	put(qstr("filterInputInactiveBg"), bgCard);
	put(qstr("filterInputBorderFg"), hairline);
	put(qstr("sliderBgInactive"), bgRipple);
	put(qstr("sliderBgActive"), accent);
	put(qstr("checkboxFg"), textMuted);
	put(qstr("scrollBarBg"), u"#ededed33"_q);
	put(qstr("scrollBarBgOver"), u"#ededed55"_q);

	return lines.join('\n').toUtf8() + '\n';
}

bool ApplyThemePreset(const QString &preset, const QString &accentHex) {
	if (preset == u"telegram"_q) {
		Window::Theme::ResetToSomeDefault();
		Window::Theme::KeepApplied();
		return true;
	}
	const auto dir = cWorkingDir() + u"tdata/"_q;
	QDir().mkpath(dir);
	const auto path = dir + u"extera_"_q + preset + u".tdesktop-palette"_q;
	QSaveFile file(path);
	if (!file.open(QIODevice::WriteOnly)) {
		return false;
	}
	file.write(BuildPaletteContent(preset, accentHex));
	if (!file.commit()) {
		return false;
	}
	if (!Window::Theme::Apply(path)) {
		return false;
	}
	Window::Theme::KeepApplied();
	return true;
}

} // namespace Extera
