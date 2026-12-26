/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QSet>
#include <QtCore/QString>
#include <QtCore/QVector>

namespace Extera {

inline constexpr auto kVersion = "13.2.2";
inline constexpr auto kVersionCode = 7303;
inline constexpr auto kSdkVersion = "1.4.6.5";

struct RegDateInfo {
	QString dateLabel;
	int dcHint = 2;
};

struct SettingsData {
	// Privacy & Ghost Mode
	bool ghostMode = false;
	bool dontReadMessages = true;
	bool dontReadStories = true;
	bool dontSendTyping = true;
	bool keepOffline = true;
	bool readOnSend = false;
	bool antiRecall = true;
	bool enableAdBlock = true;
	bool hidePhoneNumber = false;

	// Appearance (/unslop Graphite default + single accent #E83030)
	QString themePreset = u"graphite"_q; // graphite, amoled, telegram
	QString accentColor = u"#E83030"_q;
	int avatarCorners = 28; // 0..28
	int sectionRadius = 12; // 4..24
	bool hideStories = false;
	bool formatTimeWithSeconds = false;
	bool disableNumberRounding = false;
	bool useSystemFonts = true;

	// Chats & Utilities
	int showIdAndDc = 1; // 0=hidden, 1=Telegram API, 2=Bot API
	bool filterZalgo = true;
	bool inlineResults = true;
	int translationProvider = 0; // 0=Google, 1=MyMemory, 2=Off
	QString targetLang = u"ru"_q;
	bool exportWatermark = true;

	// Plugins (Python SDK 1.4.6.5)
	bool pluginsEngine = true;
	bool pluginsSafeMode = false;
	bool pluginsDevMode = true;
};

class Config final {
public:
	static Config &Instance();

	void load();
	void save() const;
	void resetToDefaults();

	[[nodiscard]] const SettingsData &data() const { return _data; }
	void update(Fn<void(SettingsData&)> mutator);

	[[nodiscard]] rpl::producer<> changes() const {
		return _changes.events();
	}

	// Convenience getters for hot-path hooks
	[[nodiscard]] bool ghostMode() const { return _data.ghostMode; }
	[[nodiscard]] bool dontReadMessages() const {
		return _data.ghostMode && _data.dontReadMessages;
	}
	[[nodiscard]] bool dontReadStories() const {
		return _data.ghostMode && _data.dontReadStories;
	}
	[[nodiscard]] bool dontSendTyping() const {
		return _data.ghostMode && _data.dontSendTyping;
	}
	[[nodiscard]] bool keepOffline() const {
		return _data.ghostMode && _data.keepOffline;
	}
	[[nodiscard]] bool antiRecall() const { return _data.antiRecall; }
	[[nodiscard]] bool enableAdBlock() const { return _data.enableAdBlock; }
	[[nodiscard]] bool hidePhoneNumber() const { return _data.hidePhoneNumber; }
	[[nodiscard]] int showIdAndDc() const { return _data.showIdAndDc; }
	[[nodiscard]] bool filterZalgo() const { return _data.filterZalgo; }
	[[nodiscard]] bool pluginsEngine() const { return _data.pluginsEngine; }
	[[nodiscard]] bool pluginsSafeMode() const { return _data.pluginsSafeMode; }
	[[nodiscard]] bool pluginsDevMode() const { return _data.pluginsDevMode; }

	[[nodiscard]] QByteArray exportBackupJson() const;
	bool importBackupJson(const QByteArray &json);

	// Anti-Recall persistence
	void markMessageDeleted(uint64 peerId, int64 msgId);
	[[nodiscard]] bool isMessageDeleted(uint64 peerId, int64 msgId) const;
	[[nodiscard]] int deletedCount() const { return _deletedKeys.size(); }

	[[nodiscard]] static QString ConfigFilePath();
	[[nodiscard]] static QString DeletedFilePath();

private:
	Config() = default;
	void loadDeleted();
	void saveDeleted() const;
	[[nodiscard]] QJsonObject toJson() const;
	void fromJson(const QJsonObject &obj);

	SettingsData _data;
	QSet<QString> _deletedKeys;
	bool _loaded = false;
	rpl::event_stream<> _changes;

};

[[nodiscard]] RegDateInfo EstimateRegDate(uint64 bareId, bool isChannel = false);
[[nodiscard]] QString FilterZalgo(const QString &text);

} // namespace Extera
