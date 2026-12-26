/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonObject>
#include <QtCore/QString>
#include <QtCore/QVector>

#include <memory>

class QProcess;
class HistoryItem;

namespace Ui {
class PopupMenu;
class VerticalLayout;
} // namespace Ui

namespace Window {
class SessionController;
} // namespace Window

namespace Extera {

struct SendMessageHookResult {
	bool cancelled = false;
	bool modified = false;
	QString message;
};

struct PluginSummary {
	QString id;
	QString name;
	QString description;
	QString author;
	QString version;
	QString riskLevel;
	QString errorMessage;
	bool enabled = false;
	bool loaded = false;
	bool hasSettings = false;
	QStringList hooks;
};

struct PluginMenuItem {
	QString itemId;
	QString pluginId;
	QString menuType;
	QString text;
	QString subtext;
};

class PluginEngine final {
public:
	static PluginEngine &Instance();

	void start();
	void stop();
	[[nodiscard]] bool isRunning() const;
	[[nodiscard]] bool isReady() const { return _ready; }
	[[nodiscard]] QString lastError() const { return _lastError; }

	[[nodiscard]] QJsonObject callSync(
		const QString &method,
		const QJsonObject &params = {},
		int timeoutMs = 450);

	// Hot-path hook dispatchers
	[[nodiscard]] SendMessageHookResult dispatchSendMessage(
		int account,
		const QString &peerId,
		const QString &message,
		bool silent);
	[[nodiscard]] bool shouldCancelPreRequest(
		const QString &tlName,
		const QJsonObject &request = {});
	[[nodiscard]] bool shouldPreserveUpdate(
		const QString &updateName,
		const QJsonObject &update = {});

	// Convenience wrappers for native UI
	void syncConfig();
	[[nodiscard]] QVector<PluginSummary> listPlugins();
	[[nodiscard]] QVector<PluginMenuItem> menuItems(const QString &menuType = {});
	void invokeMenuItem(const QString &itemId, const QJsonObject &context = {});

	[[nodiscard]] rpl::producer<> pluginsChanged() const {
		return _pluginsChanged.events();
	}
	[[nodiscard]] rpl::producer<QString> logsChanged() const {
		return _logsChanged.events();
	}

private:
	PluginEngine() = default;
	~PluginEngine();

	void readAvailableLines();
	void handleIncomingLine(const QByteArray &line);
	void handleEvent(const QString &type, const QJsonObject &data);
	void showPluginDialog(const QJsonObject &data);
	void handleRpcCommand(const QJsonObject &data);
	[[nodiscard]] QString findPythonExecutable() const;
	[[nodiscard]] QString findBridgeScript() const;
	[[nodiscard]] QString resolveDefaultPluginsDir() const;

	std::unique_ptr<QProcess> _proc;
	QByteArray _stdoutBuf;
	QHash<int64, QJsonObject> _responses;
	int64 _nextId = 1;
	bool _ready = false;
	bool _stopping = false;
	QString _lastError;
	rpl::event_stream<> _pluginsChanged;
	rpl::event_stream<QString> _logsChanged;

};

void FillMessageContextMenu(
	not_null<Ui::PopupMenu*> menu,
	not_null<HistoryItem*> item);

void FillDrawerPluginItems(
	not_null<Ui::VerticalLayout*> menu,
	not_null<Window::SessionController*> controller);

} // namespace Extera
