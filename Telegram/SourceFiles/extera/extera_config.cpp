/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#include "extera/extera_config.h"

#include "core/application.h"

#include <QtCore/QDir>
#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QSaveFile>

namespace Extera {
namespace {

constexpr auto kMaxDeletedKeys = 4000;

[[nodiscard]] QString DeletedKey(uint64 peerId, int64 msgId) {
	return QString::number(peerId) + ':' + QString::number(msgId);
}

[[nodiscard]] bool IsCombiningMark(char32_t ch) {
	return (ch >= 0x0300 && ch <= 0x036F)
		|| (ch >= 0x1AB0 && ch <= 0x1AFF)
		|| (ch >= 0x1DC0 && ch <= 0x1DFF)
		|| (ch >= 0x20D0 && ch <= 0x20FF)
		|| (ch >= 0xFE20 && ch <= 0xFE2F);
}

} // namespace

Config &Config::Instance() {
	static Config instance;
	return instance;
}

QString Config::ConfigFilePath() {
	return cWorkingDir() + u"tdata/extera_config.json"_q;
}

QString Config::DeletedFilePath() {
	return cWorkingDir() + u"tdata/extera_deleted.json"_q;
}

void Config::load() {
	if (_loaded) {
		return;
	}
	_loaded = true;
	QFile file(ConfigFilePath());
	if (file.open(QIODevice::ReadOnly)) {
		const auto doc = QJsonDocument::fromJson(file.readAll());
		if (doc.isObject()) {
			fromJson(doc.object());
		}
	} else {
		save();
	}
	loadDeleted();
}

void Config::save() const {
	const auto path = ConfigFilePath();
	QDir().mkpath(QFileInfo(path).absolutePath());
	QSaveFile file(path);
	if (!file.open(QIODevice::WriteOnly)) {
		return;
	}
	file.write(QJsonDocument(toJson()).toJson(QJsonDocument::Indented));
	file.commit();
}

void Config::resetToDefaults() {
	_data = SettingsData();
	save();
	_changes.fire({});
}

void Config::update(Fn<void(SettingsData&)> mutator) {
	if (!_loaded) {
		load();
	}
	mutator(_data);
	_data.avatarCorners = std::clamp(_data.avatarCorners, 0, 28);
	_data.sectionRadius = std::clamp(_data.sectionRadius, 4, 24);
	_data.showIdAndDc = std::clamp(_data.showIdAndDc, 0, 2);
	_data.translationProvider = std::clamp(_data.translationProvider, 0, 2);
	save();
	_changes.fire({});
}

QJsonObject Config::toJson() const {
	return QJsonObject{
		{ u"version"_q, kVersion },
		{ u"ghostMode"_q, _data.ghostMode },
		{ u"dontReadMessages"_q, _data.dontReadMessages },
		{ u"dontReadStories"_q, _data.dontReadStories },
		{ u"dontSendTyping"_q, _data.dontSendTyping },
		{ u"keepOffline"_q, _data.keepOffline },
		{ u"readOnSend"_q, _data.readOnSend },
		{ u"antiRecall"_q, _data.antiRecall },
		{ u"enableAdBlock"_q, _data.enableAdBlock },
		{ u"hidePhoneNumber"_q, _data.hidePhoneNumber },
		{ u"themePreset"_q, _data.themePreset },
		{ u"accentColor"_q, _data.accentColor },
		{ u"avatarCorners"_q, _data.avatarCorners },
		{ u"sectionRadius"_q, _data.sectionRadius },
		{ u"hideStories"_q, _data.hideStories },
		{ u"formatTimeWithSeconds"_q, _data.formatTimeWithSeconds },
		{ u"disableNumberRounding"_q, _data.disableNumberRounding },
		{ u"useSystemFonts"_q, _data.useSystemFonts },
		{ u"showIdAndDc"_q, _data.showIdAndDc },
		{ u"filterZalgo"_q, _data.filterZalgo },
		{ u"inlineResults"_q, _data.inlineResults },
		{ u"translationProvider"_q, _data.translationProvider },
		{ u"targetLang"_q, _data.targetLang },
		{ u"exportWatermark"_q, _data.exportWatermark },
		{ u"pluginsEngine"_q, _data.pluginsEngine },
		{ u"pluginsSafeMode"_q, _data.pluginsSafeMode },
		{ u"pluginsDevMode"_q, _data.pluginsDevMode },
	};
}

void Config::fromJson(const QJsonObject &obj) {
	const auto getBool = [&](QLatin1String key, bool def) {
		return obj.contains(key) ? obj.value(key).toBool(def) : def;
	};
	const auto getInt = [&](QLatin1String key, int def) {
		return obj.contains(key) ? obj.value(key).toInt(def) : def;
	};
	const auto getStr = [&](QLatin1String key, const QString &def) {
		return obj.contains(key) ? obj.value(key).toString(def) : def;
	};
	_data.ghostMode = getBool(qstr("ghostMode"), _data.ghostMode);
	_data.dontReadMessages = getBool(qstr("dontReadMessages"), _data.dontReadMessages);
	_data.dontReadStories = getBool(qstr("dontReadStories"), _data.dontReadStories);
	_data.dontSendTyping = getBool(qstr("dontSendTyping"), _data.dontSendTyping);
	_data.keepOffline = getBool(qstr("keepOffline"), _data.keepOffline);
	_data.readOnSend = getBool(qstr("readOnSend"), _data.readOnSend);
	_data.antiRecall = getBool(qstr("antiRecall"), _data.antiRecall);
	_data.enableAdBlock = getBool(qstr("enableAdBlock"), _data.enableAdBlock);
	_data.hidePhoneNumber = getBool(qstr("hidePhoneNumber"), _data.hidePhoneNumber);
	_data.themePreset = getStr(qstr("themePreset"), _data.themePreset);
	_data.accentColor = getStr(qstr("accentColor"), _data.accentColor);
	_data.avatarCorners = std::clamp(getInt(qstr("avatarCorners"), _data.avatarCorners), 0, 28);
	_data.sectionRadius = std::clamp(getInt(qstr("sectionRadius"), _data.sectionRadius), 4, 24);
	_data.hideStories = getBool(qstr("hideStories"), _data.hideStories);
	_data.formatTimeWithSeconds = getBool(qstr("formatTimeWithSeconds"), _data.formatTimeWithSeconds);
	_data.disableNumberRounding = getBool(qstr("disableNumberRounding"), _data.disableNumberRounding);
	_data.useSystemFonts = getBool(qstr("useSystemFonts"), _data.useSystemFonts);
	_data.showIdAndDc = std::clamp(getInt(qstr("showIdAndDc"), _data.showIdAndDc), 0, 2);
	_data.filterZalgo = getBool(qstr("filterZalgo"), _data.filterZalgo);
	_data.inlineResults = getBool(qstr("inlineResults"), _data.inlineResults);
	_data.translationProvider = std::clamp(getInt(qstr("translationProvider"), _data.translationProvider), 0, 2);
	_data.targetLang = getStr(qstr("targetLang"), _data.targetLang);
	_data.exportWatermark = getBool(qstr("exportWatermark"), _data.exportWatermark);
	_data.pluginsEngine = getBool(qstr("pluginsEngine"), _data.pluginsEngine);
	_data.pluginsSafeMode = getBool(qstr("pluginsSafeMode"), _data.pluginsSafeMode);
	_data.pluginsDevMode = getBool(qstr("pluginsDevMode"), _data.pluginsDevMode);
}

QByteArray Config::exportBackupJson() const {
	QJsonObject root{
		{ u"format"_q, u"exteragram-pc-backup"_q },
		{ u"version"_q, 1 },
		{ u"config"_q, toJson() },
	};
	return QJsonDocument(root).toJson(QJsonDocument::Indented);
}

bool Config::importBackupJson(const QByteArray &json) {
	const auto doc = QJsonDocument::fromJson(json);
	if (!doc.isObject()) {
		return false;
	}
	const auto root = doc.object();
	const auto cfg = root.contains(u"config"_q) && root.value(u"config"_q).isObject()
		? root.value(u"config"_q).toObject()
		: root;
	fromJson(cfg);
	save();
	_changes.fire({});
	return true;
}

void Config::loadDeleted() {
	QFile file(DeletedFilePath());
	if (!file.open(QIODevice::ReadOnly)) {
		return;
	}
	const auto doc = QJsonDocument::fromJson(file.readAll());
	if (!doc.isArray()) {
		return;
	}
	_deletedKeys.clear();
	for (const auto &v : doc.array()) {
		if (v.isString()) {
			_deletedKeys.insert(v.toString());
		}
	}
}

void Config::saveDeleted() const {
	const auto path = DeletedFilePath();
	QDir().mkpath(QFileInfo(path).absolutePath());
	QSaveFile file(path);
	if (!file.open(QIODevice::WriteOnly)) {
		return;
	}
	QJsonArray arr;
	for (const auto &k : _deletedKeys) {
		arr.append(k);
	}
	file.write(QJsonDocument(arr).toJson(QJsonDocument::Compact));
	file.commit();
}

void Config::markMessageDeleted(uint64 peerId, int64 msgId) {
	if (!_loaded) {
		load();
	}
	const auto key = DeletedKey(peerId, msgId);
	if (_deletedKeys.contains(key)) {
		return;
	}
	if (_deletedKeys.size() >= kMaxDeletedKeys) {
		_deletedKeys.erase(_deletedKeys.begin());
	}
	_deletedKeys.insert(key);
	saveDeleted();
}

bool Config::isMessageDeleted(uint64 peerId, int64 msgId) const {
	return _deletedKeys.contains(DeletedKey(peerId, msgId));
}

RegDateInfo EstimateRegDate(uint64 bareId, bool isChannel) {
	if (isChannel) {
		return { u"Канал / группа"_q, 2 };
	}
	struct Anchor {
		uint64 id;
		const char *label;
	};
	constexpr Anchor kAnchors[] = {
		{ 2768409ULL, "2013" },
		{ 100000000ULL, "2015" },
		{ 250000000ULL, "2016" },
		{ 450000000ULL, "2017" },
		{ 650000000ULL, "2018" },
		{ 950000000ULL, "2019" },
		{ 1300000000ULL, "2020" },
		{ 1900000000ULL, "2021" },
		{ 5300000000ULL, "2022" },
		{ 6200000000ULL, "2023" },
		{ 7200000000ULL, "2024" },
		{ 8000000000ULL, "2025+" },
	};
	auto label = u"~2026"_q;
	for (const auto &a : kAnchors) {
		if (bareId <= a.id) {
			label = u"~"_q + QString::fromLatin1(a.label);
			break;
		}
	}
	const auto dc = (bareId % 5) + 1;
	return { label, int(dc) };
}

QString FilterZalgo(const QString &text) {
	if (text.isEmpty()) {
		return text;
	}
	QString out;
	out.reserve(text.size());
	auto marks = 0;
	for (const auto ch : text) {
		if (IsCombiningMark(ch.unicode())) {
			if (marks < 2) {
				out.append(ch);
				++marks;
			}
		} else {
			marks = 0;
			out.append(ch);
		}
	}
	return out;
}

} // namespace Extera
