/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#include "extera/extera_plugin_engine.h"

#include "api/api_common.h"
#include "apiwrap.h"
#include "core/application.h"
#include "data/data_peer.h"
#include "data/data_session.h"
#include "extera/extera_config.h"
#include "history/history.h"
#include "history/history_item.h"
#include "lang/lang_keys.h"
#include "main/main_session.h"
#include "settings/settings_common.h"
#include "ui/layers/generic_box.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/widgets/popup_menu.h"
#include "ui/wrap/vertical_layout.h"
#include "window/window_controller.h"
#include "window/window_session_controller.h"

#include "styles/style_extera.h"
#include "styles/style_layers.h"
#include "styles/style_menu_icons.h"
#include "styles/style_settings.h"
#include "styles/style_window.h"
#include "styles/style_window_main_menu.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QDir>
#include <QtCore/QElapsedTimer>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonDocument>
#include <QtCore/QProcess>
#include <QtCore/QStandardPaths>
#include <QtGui/QClipboard>
#include <QtGui/QGuiApplication>

namespace Extera {

PluginEngine &PluginEngine::Instance() {
	static PluginEngine instance;
	return instance;
}

PluginEngine::~PluginEngine() {
	stop();
}

QString PluginEngine::findPythonExecutable() const {
	const auto appDir = QCoreApplication::applicationDirPath();
	const auto bundled = QDir(appDir).filePath(u"python/python.exe"_q);
	if (QFileInfo::exists(bundled)) {
		return bundled;
	}
	const auto py = QStandardPaths::findExecutable(u"python"_q);
	if (!py.isEmpty()) {
		return py;
	}
	return QStandardPaths::findExecutable(u"python3"_q);
}

QString PluginEngine::findBridgeScript() const {
	const auto appDir = QCoreApplication::applicationDirPath();
	const QStringList candidates = {
		QDir(appDir).filePath(u"extera_runtime/bridge_stdio.py"_q),
		QDir(QDir::currentPath()).filePath(u"extera_runtime/bridge_stdio.py"_q),
		QDir(appDir).filePath(u"../extera_runtime/bridge_stdio.py"_q),
	};
	for (const auto &path : candidates) {
		if (QFileInfo::exists(path)) {
			return QFileInfo(path).absoluteFilePath();
		}
	}
	return {};
}

QString PluginEngine::resolveDefaultPluginsDir() const {
	const auto appDir = QCoreApplication::applicationDirPath();
	const QStringList candidates = {
		QDir(appDir).filePath(u"extera_runtime/default_plugins"_q),
		QDir(QDir::currentPath()).filePath(u"extera_runtime/default_plugins"_q),
	};
	for (const auto &path : candidates) {
		if (QFileInfo(path).isDir()) {
			return QFileInfo(path).absoluteFilePath();
		}
	}
	return {};
}

void PluginEngine::start() {
	if (_proc && _proc->state() != QProcess::NotRunning) {
		return;
	}
	_stopping = false;
	_ready = false;
	_lastError.clear();

	const auto python = findPythonExecutable();
	const auto script = findBridgeScript();
	if (python.isEmpty()) {
		_lastError = u"Python 3 не найден рядом с приложением или в PATH"_q;
		return;
	}
	if (script.isEmpty()) {
		_lastError = u"Файл extera_runtime/bridge_stdio.py не найден"_q;
		return;
	}

	const auto appDir = QCoreApplication::applicationDirPath();
	const auto dataDir = cWorkingDir() + u"tdata/extera"_q;
	const auto pluginsDir = QDir(appDir).filePath(u"plugins"_q);
	const auto defaultsDir = resolveDefaultPluginsDir();

	_proc = std::make_unique<QProcess>();
	auto env = QProcessEnvironment::systemEnvironment();
	env.insert(u"PYTHONIOENCODING"_q, u"utf-8"_q);
	env.insert(u"PYTHONUTF8"_q, u"1"_q);
	_proc->setProcessEnvironment(env);
	_proc->setProcessChannelMode(QProcess::SeparateChannels);

	QObject::connect(
		_proc.get(),
		&QProcess::readyReadStandardOutput,
		[this] { readAvailableLines(); });
	QObject::connect(
		_proc.get(),
		&QProcess::errorOccurred,
		[this](QProcess::ProcessError) {
			if (!_stopping && _proc) {
				_lastError = _proc->errorString();
				_ready = false;
			}
		});
	QObject::connect(
		_proc.get(),
		qOverload<int, QProcess::ExitStatus>(&QProcess::finished),
		[this](int code, QProcess::ExitStatus) {
			_ready = false;
			if (!_stopping) {
				_lastError = u"Процесс плагинов завершился с кодом %1"_q.arg(code);
			}
		});

	QStringList args = {
		script,
		u"--data-dir"_q,
		dataDir,
		u"--plugins-dir"_q,
		pluginsDir,
	};
	if (!defaultsDir.isEmpty()) {
		args << u"--default-plugins-dir"_q << defaultsDir;
	}
	_proc->start(python, args);
	if (!_proc->waitForStarted(3000)) {
		_lastError = u"Не удалось запустить процесс Python-плагинов"_q;
		_proc.reset();
		return;
	}
	// Drain initial ready event quickly without stalling startup.
	QElapsedTimer timer;
	timer.start();
	while (!_ready && timer.elapsed() < 1500 && _proc->state() == QProcess::Running) {
		if (_proc->waitForReadyRead(100)) {
			readAvailableLines();
		}
	}
	syncConfig();
}

void PluginEngine::stop() {
	_stopping = true;
	_ready = false;
	if (!_proc) {
		return;
	}
	if (_proc->state() == QProcess::Running) {
		const auto line = QByteArray(R"({"id":0,"method":"shutdown","params":{}})" "\n");
		_proc->write(line);
		_proc->waitForBytesWritten(300);
		if (!_proc->waitForFinished(1200)) {
			_proc->kill();
			_proc->waitForFinished(500);
		}
	}
	_proc.reset();
	_stdoutBuf.clear();
	_responses.clear();
}

bool PluginEngine::isRunning() const {
	return _proc && _proc->state() == QProcess::Running;
}

void PluginEngine::readAvailableLines() {
	if (!_proc) {
		return;
	}
	_stdoutBuf.append(_proc->readAllStandardOutput());
	while (true) {
		const auto nl = _stdoutBuf.indexOf('\n');
		if (nl < 0) {
			break;
		}
		const auto line = _stdoutBuf.left(nl).trimmed();
		_stdoutBuf.remove(0, nl + 1);
		if (!line.isEmpty()) {
			handleIncomingLine(line);
		}
	}
}

void PluginEngine::handleIncomingLine(const QByteArray &line) {
	const auto doc = QJsonDocument::fromJson(line);
	if (!doc.isObject()) {
		return;
	}
	const auto obj = doc.object();
	if (obj.contains(u"event"_q)) {
		const auto ev = obj.value(u"event"_q).toString();
		const auto data = obj.value(u"data"_q).toObject();
		if (ev == u"ready"_q) {
			_ready = true;
		}
		crl::on_main([this, ev, data] {
			handleEvent(ev, data);
		});
		return;
	}
	if (obj.contains(u"id"_q)) {
		const auto id = obj.value(u"id"_q).toInteger();
		_responses.insert(id, obj);
	}
}

QJsonObject PluginEngine::callSync(
		const QString &method,
		const QJsonObject &params,
		int timeoutMs) {
	if (!isRunning()) {
		return {};
	}
	const auto id = _nextId++;
	const QJsonObject req{
		{ u"id"_q, qint64(id) },
		{ u"method"_q, method },
		{ u"params"_q, params },
	};
	const auto payload = QJsonDocument(req).toJson(QJsonDocument::Compact) + '\n';
	if (_proc->write(payload) <= 0) {
		return {};
	}
	_proc->waitForBytesWritten(200);

	QElapsedTimer timer;
	timer.start();
	while (timer.elapsed() < timeoutMs && isRunning()) {
		readAvailableLines();
		if (_responses.contains(id)) {
			const auto resp = _responses.take(id);
			if (resp.value(u"ok"_q).toBool()) {
				return resp.value(u"result"_q).toObject();
			}
			_lastError = resp.value(u"error"_q).toString();
			return {};
		}
		const auto left = std::max(10, int(timeoutMs - timer.elapsed()));
		_proc->waitForReadyRead(std::min(left, 50));
	}
	return {};
}

SendMessageHookResult PluginEngine::dispatchSendMessage(
		int account,
		const QString &peerId,
		const QString &message,
		bool silent) {
	SendMessageHookResult out;
	out.message = message;
	const auto &cfg = Config::Instance();
	if (!cfg.pluginsEngine() || cfg.pluginsSafeMode() || !isRunning()) {
		return out;
	}
	const auto res = callSync(u"dispatch_send_message"_q, QJsonObject{
		{ u"account"_q, account },
		{ u"peer"_q, peerId },
		{ u"message"_q, message },
		{ u"silent"_q, silent },
	}, 450);
	if (res.isEmpty()) {
		return out;
	}
	out.cancelled = res.value(u"cancelled"_q).toBool(false);
	out.modified = res.value(u"modified"_q).toBool(false);
	if (out.modified) {
		out.message = res.value(u"message"_q).toString(message);
	}
	return out;
}

bool PluginEngine::shouldCancelPreRequest(
		const QString &tlName,
		const QJsonObject &request) {
	const auto &cfg = Config::Instance();
	if (!cfg.pluginsEngine() || cfg.pluginsSafeMode() || !isRunning()) {
		return false;
	}
	const auto res = callSync(u"dispatch_pre_request"_q, QJsonObject{
		{ u"request_name"_q, tlName },
		{ u"account"_q, 0 },
		{ u"request"_q, request },
	}, 250);
	return res.value(u"cancelled"_q).toBool(false)
		|| res.value(u"strategy"_q).toString() == u"CANCEL"_q;
}

bool PluginEngine::shouldPreserveUpdate(
		const QString &updateName,
		const QJsonObject &update) {
	const auto &cfg = Config::Instance();
	if (!cfg.pluginsEngine() || cfg.pluginsSafeMode() || !isRunning()) {
		return false;
	}
	const auto res = callSync(u"dispatch_update"_q, QJsonObject{
		{ u"update_name"_q, updateName },
		{ u"account"_q, 0 },
		{ u"update"_q, update },
	}, 250);
	return res.value(u"preserve"_q).toBool(false)
		|| res.value(u"cancelled"_q).toBool(false);
}

void PluginEngine::syncConfig() {
	if (!isRunning()) {
		return;
	}
	const auto &d = Config::Instance().data();
	callSync(u"patch_config"_q, QJsonObject{
		{ u"pluginsEngine"_q, d.pluginsEngine },
		{ u"pluginsSafeMode"_q, d.pluginsSafeMode },
		{ u"pluginsDevMode"_q, d.pluginsDevMode },
		{ u"translationProvider"_q, d.translationProvider },
		{ u"targetLang"_q, d.targetLang },
		{ u"inlineResults"_q, d.inlineResults },
		{ u"filterZalgo"_q, d.filterZalgo },
	}, 350);
}

QVector<PluginSummary> PluginEngine::listPlugins() {
	QVector<PluginSummary> out;
	const auto res = callSync(u"get_plugins"_q, {}, 1200);
	for (const auto &v : res.value(u"plugins"_q).toArray()) {
		const auto o = v.toObject();
		PluginSummary s;
		s.id = o.value(u"id"_q).toString();
		s.name = o.value(u"name"_q).toString();
		s.description = o.value(u"description"_q).toString();
		s.author = o.value(u"author"_q).toString();
		s.version = o.value(u"version"_q).toString();
		s.riskLevel = o.value(u"risk_level"_q).toString(u"safe"_q);
		s.errorMessage = o.value(u"error_message"_q).toString();
		s.enabled = o.value(u"enabled"_q).toBool();
		s.loaded = o.value(u"loaded"_q).toBool();
		s.hasSettings = o.value(u"has_settings"_q).toBool();
		for (const auto &h : o.value(u"hooks"_q).toArray()) {
			s.hooks.append(h.toString());
		}
		out.append(std::move(s));
	}
	return out;
}

QVector<PluginMenuItem> PluginEngine::menuItems(const QString &menuType) {
	QVector<PluginMenuItem> out;
	QJsonObject params;
	if (!menuType.isEmpty()) {
		params.insert(u"menu_type"_q, menuType);
	}
	const auto res = callSync(u"get_menu_items"_q, params, 500);
	for (const auto &v : res.value(u"items"_q).toArray()) {
		const auto o = v.toObject();
		out.append(PluginMenuItem{
			.itemId = o.value(u"item_id"_q).toString(),
			.pluginId = o.value(u"plugin_id"_q).toString(),
			.menuType = o.value(u"menu_type"_q).toString(),
			.text = o.value(u"text"_q).toString(),
			.subtext = o.value(u"subtext"_q).toString(),
		});
	}
	return out;
}

void PluginEngine::invokeMenuItem(
		const QString &itemId,
		const QJsonObject &context) {
	callSync(u"invoke_menu_item"_q, QJsonObject{
		{ u"item_id"_q, itemId },
		{ u"context"_q, context },
	}, 2000);
}

void PluginEngine::handleEvent(const QString &type, const QJsonObject &data) {
	if (type == u"plugins_changed"_q) {
		_pluginsChanged.fire({});
		return;
	}
	if (type == u"plugin_log"_q) {
		_logsChanged.fire(data.value(u"text"_q).toString());
		return;
	}
	if (type == u"clipboard_copy"_q) {
		const auto text = data.value(u"text"_q).toString();
		if (!text.isEmpty()) {
			QGuiApplication::clipboard()->setText(text);
		}
		return;
	}
	if (type == u"bulletin"_q) {
		if (const auto window = Core::App().activeWindow()) {
			const auto msg = data.value(u"message"_q).toString();
			const auto duration = crl::time(
				std::clamp(data.value(u"duration"_q).toInt(3000), 1000, 8000));
			if (!msg.isEmpty()) {
				window->showToast(msg, duration);
			}
		}
		return;
	}
	if (type == u"plugin_dialog"_q) {
		showPluginDialog(data);
		return;
	}
	if (type == u"rpc_command"_q) {
		handleRpcCommand(data);
		return;
	}
}

void PluginEngine::showPluginDialog(const QJsonObject &data) {
	const auto window = Core::App().activeWindow();
	if (!window) {
		return;
	}
	const auto dialogId = data.value(u"id"_q).toString();
	const auto title = data.value(u"title"_q).toString(u"Плагин"_q);
	const auto message = data.value(u"message"_q).toString();
	const auto items = data.value(u"items"_q).toArray();
	const auto buttons = data.value(u"buttons"_q).toArray();

	window->show(Box([=](not_null<Ui::GenericBox*> box) {
		box->setTitle(rpl::single(title));
		if (!message.isEmpty()) {
			box->addRow(object_ptr<Ui::FlatLabel>(
				box,
				rpl::single(message),
				st::exteraMonoBox));
		}
		for (auto i = 0; i < items.size(); ++i) {
			const auto itemText = items.at(i).toString();
			const auto btn = box->addRow(object_ptr<Ui::SettingsButton>(
				box,
				rpl::single(itemText),
				st::exteraButtonRow));
			btn->setClickedCallback([=] {
				callSync(u"dialog_action"_q, QJsonObject{
					{ u"dialog_id"_q, dialogId },
					{ u"action"_q, u"item"_q },
					{ u"value"_q, i },
				}, 500);
				box->closeBox();
			});
		}
		if (buttons.isEmpty()) {
			box->addButton(tr::lng_box_ok(), [=] {
				callSync(u"dialog_action"_q, QJsonObject{
					{ u"dialog_id"_q, dialogId },
					{ u"action"_q, u"dismiss"_q },
				}, 500);
				box->closeBox();
			});
		} else {
			for (const auto &bv : buttons) {
				const auto bo = bv.toObject();
				const auto bText = bo.value(u"text"_q).toString(u"OK"_q);
				const auto bType = bo.value(u"type"_q).toInt(-1);
				box->addButton(rpl::single(bText), [=] {
					callSync(u"dialog_action"_q, QJsonObject{
						{ u"dialog_id"_q, dialogId },
						{ u"action"_q, u"button"_q },
						{ u"value"_q, bType },
					}, 500);
					box->closeBox();
				});
			}
		}
	}));
}

void PluginEngine::handleRpcCommand(const QJsonObject &data) {
	const auto action = data.value(u"action"_q).toString();
	if (action != u"send_message"_q) {
		return;
	}
	const auto session = Core::App().maybePrimarySession();
	if (!session) {
		return;
	}
	const auto peerStr = data.value(u"peer"_q).toString();
	const auto text = data.value(u"text"_q).toString();
	bool ok = false;
	const auto rawId = peerStr.toULongLong(&ok);
	if (!ok || text.isEmpty()) {
		return;
	}
	if (const auto peer = session->data().peerLoaded(PeerId(rawId))) {
		auto msg = Api::MessageToSend(
			Api::SendAction(session->data().history(peer)));
		msg.textWithTags = { text, {} };
		session->api().sendMessage(std::move(msg));
	}
}

void FillMessageContextMenu(
		not_null<Ui::PopupMenu*> menu,
		not_null<HistoryItem*> item) {
	if (!Config::Instance().pluginsEngine()
		|| Config::Instance().pluginsSafeMode()) {
		return;
	}
	const auto items = PluginEngine::Instance().menuItems(
		u"message_context_menu"_q);
	if (items.isEmpty()) {
		return;
	}
	const auto peerId = QString::number(item->history()->peer->id.value);
	const auto msgId = qint64(item->id.bare);
	const auto text = item->originalText().text;
	const auto isOut = item->out();
	menu->addSeparator();
	for (const auto &entry : items) {
		const auto id = entry.itemId;
		menu->addAction(entry.text, [=] {
			PluginEngine::Instance().invokeMenuItem(id, QJsonObject{
				{ u"chat_id"_q, peerId },
				{ u"message"_q, QJsonObject{
					{ u"id"_q, msgId },
					{ u"chat_id"_q, peerId },
					{ u"text"_q, text },
					{ u"out"_q, isOut },
				} },
			});
		}, &st::menuIconBot);
	}
}

void FillDrawerPluginItems(
		not_null<Ui::VerticalLayout*> menu,
		not_null<Window::SessionController*> controller) {
	Q_UNUSED(controller);
	if (!Config::Instance().pluginsEngine()
		|| Config::Instance().pluginsSafeMode()) {
		return;
	}
	const auto items = PluginEngine::Instance().menuItems(u"drawer_menu"_q);
	for (const auto &entry : items) {
		const auto id = entry.itemId;
		Settings::AddButtonWithIcon(
			menu,
			rpl::single(entry.text),
			st::mainMenuButton,
			{ &st::menuIconBot }
		)->setClickedCallback([=] {
			PluginEngine::Instance().invokeMenuItem(id);
		});
	}
}

} // namespace Extera
