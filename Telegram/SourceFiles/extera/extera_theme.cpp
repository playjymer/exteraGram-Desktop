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
	const auto put = [&](const QString &key, const QString &val) {
		lines.append(key + u": "_q + val + u";"_q);
	};

	put(u"windowBg"_q, bgBase);
	put(u"windowFg"_q, textPrimary);
	put(u"windowBgOver"_q, bgRaised);
	put(u"windowBgRipple"_q, bgRipple);
	put(u"windowFgOver"_q, textPrimary);
	put(u"windowSubTextFg"_q, textSecondary);
	put(u"windowSubTextFgOver"_q, textPrimary);
	put(u"windowBoldFg"_q, textPrimary);
	put(u"windowBoldFgOver"_q, textPrimary);
	put(u"windowBgActive"_q, accent);
	put(u"windowFgActive"_q, u"#ffffff"_q);
	put(u"windowActiveTextFg"_q, accent);
	put(u"windowShadowFg"_q, u"#000000"_q);
	put(u"windowShadowFgFallback"_q, bgDeep);

	put(u"activeButtonBg"_q, accent);
	put(u"activeButtonBgOver"_q, accentOver);
	put(u"activeButtonBgRipple"_q, accentRipple);
	put(u"activeButtonFg"_q, u"#ffffff"_q);
	put(u"activeButtonFgOver"_q, u"#ffffff"_q);
	put(u"activeButtonSecondaryFg"_q, u"#edededcc"_q);
	put(u"activeButtonSecondaryFgOver"_q, u"#edededcc"_q);
	put(u"activeLineFg"_q, accent);
	put(u"activeLineFgError"_q, u"#e5484d"_q);

	put(u"lightButtonBg"_q, bgCard);
	put(u"lightButtonBgOver"_q, bgRaised);
	put(u"lightButtonBgRipple"_q, bgRipple);
	put(u"lightButtonFg"_q, accent);
	put(u"lightButtonFgOver"_q, accent);

	put(u"menuBg"_q, bgCard);
	put(u"menuBgOver"_q, bgRaised);
	put(u"menuBgRipple"_q, bgRipple);
	put(u"menuIconFg"_q, textMuted);
	put(u"menuIconFgOver"_q, textPrimary);
	put(u"menuSeparatorFg"_q, hairline);
	put(u"menuFgDisabled"_q, textMuted);

	put(u"titleBg"_q, bgDeep);
	put(u"titleBgActive"_q, bgDeep);
	put(u"titleButtonBg"_q, bgDeep);
	put(u"titleButtonFg"_q, textMuted);
	put(u"titleButtonBgOver"_q, bgRaised);
	put(u"titleButtonFgOver"_q, textPrimary);
	put(u"titleButtonBgActive"_q, bgDeep);
	put(u"titleButtonFgActive"_q, textSecondary);
	put(u"titleButtonBgActiveOver"_q, bgRaised);
	put(u"titleButtonFgActiveOver"_q, textPrimary);
	put(u"titleButtonCloseBg"_q, bgDeep);
	put(u"titleButtonCloseFg"_q, textMuted);
	put(u"titleButtonCloseBgOver"_q, u"#e5484d"_q);
	put(u"titleButtonCloseFgOver"_q, u"#ffffff"_q);
	put(u"titleButtonCloseBgActive"_q, bgDeep);
	put(u"titleButtonCloseFgActive"_q, textSecondary);
	put(u"titleButtonCloseBgActiveOver"_q, u"#e5484d"_q);
	put(u"titleButtonCloseFgActiveOver"_q, u"#ffffff"_q);

	put(u"boxBg"_q, bgCard);
	put(u"boxTextFg"_q, textPrimary);
	put(u"boxTitleFg"_q, textPrimary);
	put(u"boxTitleAdditionalFg"_q, textMuted);
	put(u"boxTitleCloseFg"_q, textMuted);
	put(u"boxTitleCloseFgOver"_q, textPrimary);
	put(u"topBarBg"_q, bgDeep);

	put(u"dialogsBg"_q, bgDeep);
	put(u"dialogsBgOver"_q, bgCard);
	put(u"dialogsBgActive"_q, activeRow);
	put(u"dialogsNameFg"_q, textPrimary);
	put(u"dialogsNameFgOver"_q, textPrimary);
	put(u"dialogsNameFgActive"_q, textPrimary);
	put(u"dialogsTextFg"_q, textSecondary);
	put(u"dialogsTextFgOver"_q, textSecondary);
	put(u"dialogsTextFgActive"_q, textPrimary);
	put(u"dialogsUnreadBg"_q, accent);
	put(u"dialogsUnreadBgOver"_q, accentOver);
	put(u"dialogsUnreadBgMuted"_q, bgRipple);
	put(u"dialogsUnreadBgMutedOver"_q, textMuted);
	put(u"dialogsUnreadBgActive"_q, accent);

	put(u"msgInBg"_q, bgCard);
	put(u"msgInBgSelected"_q, bgRaised);
	put(u"msgOutBg"_q, msgOut);
	put(u"msgOutBgSelected"_q, msgOutSel);
	put(u"msgInShadow"_q, u"#00000000"_q);
	put(u"msgOutShadow"_q, u"#00000000"_q);
	put(u"msgInDateFg"_q, textMuted);
	put(u"msgOutDateFg"_q, textSecondary);
	put(u"msgInReplyBarColor"_q, accent);
	put(u"msgOutReplyBarColor"_q, accent);
	put(u"historyTextInFg"_q, textPrimary);
	put(u"historyTextOutFg"_q, textPrimary);
	put(u"historyLinkInFg"_q, accent);
	put(u"historyLinkOutFg"_q, textPrimary);
	put(u"historyOutIconFg"_q, accent);
	put(u"historyComposeAreaBg"_q, bgDeep);
	put(u"historyComposeAreaFg"_q, textPrimary);

	put(u"filterInputInactiveBg"_q, bgCard);
	put(u"filterInputBorderFg"_q, hairline);
	put(u"sliderBgInactive"_q, bgRipple);
	put(u"sliderBgActive"_q, accent);
	put(u"checkboxFg"_q, textMuted);
	put(u"scrollBarBg"_q, u"#ededed33"_q);
	put(u"scrollBarBgOver"_q, u"#ededed55"_q);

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
