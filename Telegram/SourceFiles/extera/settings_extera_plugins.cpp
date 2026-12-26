/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#include "extera/settings_extera_plugins.h"

#include "core/application.h"
#include "core/file_utilities.h"
#include "extera/extera_config.h"
#include "extera/extera_plugin_engine.h"
#include "lang/lang_keys.h"
#include "settings/settings_common.h"
#include "settings/settings_common_session.h"
#include "ui/boxes/confirm_box.h"
#include "ui/boxes/single_choice_box.h"
#include "ui/layers/generic_box.h"
#include "ui/ui_utility.h"
#include "ui/vertical_list.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/fields/input_field.h"
#include "ui/widgets/labels.h"
#include "ui/wrap/vertical_layout.h"
#include "window/window_controller.h"
#include "window/window_session_controller.h"

#include "styles/style_extera.h"
#include "styles/style_layers.h"
#include "styles/style_menu_icons.h"
#include "styles/style_settings.h"

#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonObject>

namespace Settings {
namespace {

using namespace Extera;

[[nodiscard]] QString DefaultPluginTemplate() {
	return uR"(__id__ = "custom_plugin"
__name__ = "Custom Plugin"
__description__ = "Плагин для exteraGram PC 13.2.2"
__author__ = "@you"
__version__ = "1.0.0"
__min_version__ = "13.2.2"
__sdk_version__ = ">=1.4.6.5"

from base_plugin import BasePlugin, HookResult, HookStrategy
from ui.bulletin import BulletinHelper
from ui.settings import Header, Switch


class CustomPlugin(BasePlugin):
    def on_plugin_load(self):
        self.add_on_send_message_hook()

    def on_send_message_hook(self, account, params):
        if self.get_setting("enabled", True) and params.message == ".ping":
            params.message = "pong"
            BulletinHelper.show_info("Хук сработал")
            return HookResult(strategy=HookStrategy.MODIFY, params=params)
        return HookResult()

    def create_settings(self):
        return [
            Header(text="Настройки"),
            Switch(key="enabled", text="Обрабатывать .ping", default=True),
        ]
)"_q;
}

void ShowCodeEditorBox(
		not_null<Window::SessionController*> controller,
		const QString &pluginId,
		const QString &filename,
		const QString &initialCode,
		bool isNew,
		Fn<void()> onSaved) {
	controller->show(Box([=](not_null<Ui::GenericBox*> box) {
		box->setTitle(rpl::single(isNew
			? u"Новый плагин"_q
			: u"Код: %1"_q.arg(filename)));

		const auto nameField = isNew
			? box->addRow(object_ptr<Ui::InputField>(
				box,
				st::defaultInputField,
				Ui::InputField::Mode::NoNewlines,
				rpl::single(u"Имя файла (.plugin)"_q),
				filename))
			: nullptr;

		const auto codeField = box->addRow(object_ptr<Ui::InputField>(
			box,
			st::exteraCodeField,
			Ui::InputField::Mode::MultiLine,
			rpl::single(u"Python-код плагина"_q),
			initialCode));

		box->addButton(rpl::single(u"Сохранить"_q), [=] {
			const auto code = codeField->getLastText();
			if (isNew) {
				const auto fname = nameField
					? nameField->getLastText().trimmed()
					: filename;
				PluginEngine::Instance().callSync(u"install_plugin"_q, QJsonObject{
					{ u"filename"_q, fname.isEmpty() ? u"custom.plugin"_q : fname },
					{ u"code"_q, code },
					{ u"enable"_q, true },
				}, 2000);
			} else {
				PluginEngine::Instance().callSync(u"update_code"_q, QJsonObject{
					{ u"id"_q, pluginId },
					{ u"code"_q, code },
				}, 2000);
			}
			box->closeBox();
			if (onSaved) {
				onSaved();
			}
		});
		box->addButton(tr::lng_cancel(), [=] {
			box->closeBox();
		});
	}));
}

void ShowAnalyzerAndInstallBox(
		not_null<Window::SessionController*> controller,
		const QString &filename,
		const QString &code,
		Fn<void()> onInstalled) {
	const auto report = PluginEngine::Instance().callSync(
		u"analyze_plugin"_q,
		QJsonObject{
			{ u"filename"_q, filename },
			{ u"code"_q, code },
		},
		2000);
	const auto risk = report.value(u"risk_level"_q).toString(u"safe"_q);
	const auto meta = report.value(u"metadata"_q).toObject();
	const auto name = meta.value(u"name"_q).toString(filename);
	const auto desc = meta.value(u"description"_q).toString();
	const auto findings = report.value(u"findings"_q).toArray();

	QStringList lines;
	lines.append(u"Плагин: %1"_q.arg(name));
	lines.append(u"Уровень риска: %1"_q.arg(risk));
	if (!desc.isEmpty()) {
		lines.append(desc);
	}
	if (!findings.isEmpty()) {
		lines.append(QString());
		for (const auto &fv : findings) {
			const auto f = fv.toObject();
			lines.append(u"L%1 [%2] %3 — %4"_q
				.arg(f.value(u"line"_q).toInt())
				.arg(f.value(u"severity"_q).toString())
				.arg(f.value(u"symbol"_q).toString())
				.arg(f.value(u"message"_q).toString()));
		}
	}

	controller->show(Box([=](not_null<Ui::GenericBox*> box) {
		box->setTitle(rpl::single(u"AST-проверка плагина"_q));
		box->addRow(object_ptr<Ui::FlatLabel>(
			box,
			rpl::single(lines.join('\n')),
			st::exteraMonoBox));
		box->addButton(rpl::single(u"Установить"_q), [=] {
			PluginEngine::Instance().callSync(u"install_plugin"_q, QJsonObject{
				{ u"filename"_q, filename },
				{ u"code"_q, code },
				{ u"enable"_q, true },
			}, 2500);
			box->closeBox();
			if (onInstalled) {
				onInstalled();
			}
		});
		box->addButton(tr::lng_cancel(), [=] {
			box->closeBox();
		});
	}));
}

void ShowPluginSettingsBox(
		not_null<Window::SessionController*> controller,
		const PluginSummary &plugin,
		Fn<void()> onChanged) {
	const auto res = PluginEngine::Instance().callSync(
		u"get_settings"_q,
		QJsonObject{ { u"id"_q, plugin.id } },
		1500);
	const auto items = res.value(u"items"_q).toArray();

	controller->show(Box([=](not_null<Ui::GenericBox*> box) {
		box->setTitle(rpl::single(plugin.name));
		const auto layout = box->verticalLayout();

		if (!plugin.description.isEmpty()) {
			layout->add(
				object_ptr<Ui::FlatLabel>(
					layout,
					rpl::single(plugin.description),
					st::exteraMetaLabel),
				st::exteraRowPadding);
		}
		if (!plugin.errorMessage.isEmpty()) {
			layout->add(
				object_ptr<Ui::FlatLabel>(
					layout,
					rpl::single(plugin.errorMessage),
					st::exteraMetaLabel),
				st::exteraRowPadding);
		}

		const auto enableBtn = AddButtonWithIcon(
			layout,
			rpl::single(u"Включить плагин"_q),
			st::exteraButtonRow);
		enableBtn->toggleOn(rpl::single(plugin.enabled));
		enableBtn->toggledChanges(
		) | rpl::on_next([=, id = plugin.id](bool on) {
			PluginEngine::Instance().callSync(
				u"toggle_plugin"_q,
				QJsonObject{
					{ u"id"_q, id },
					{ u"enabled"_q, on },
				},
				1500);
			if (onChanged) {
				onChanged();
			}
		}, enableBtn->lifetime());
		Ui::AddDivider(layout);

		for (const auto &iv : items) {
			const auto it = iv.toObject();
			const auto type = it.value(u"type"_q).toString();
			const auto text = it.value(u"text"_q).toString();
			const auto key = it.value(u"key"_q).toString();
			const auto index = it.value(u"index"_q).toInt();

			if (type == u"header"_q) {
				Ui::AddSubsectionTitle(layout, rpl::single(text));
			} else if (type == u"divider"_q) {
				Ui::AddDivider(layout);
			} else if (type == u"switch"_q) {
				const auto initial = it.value(u"value"_q).toBool(
					it.value(u"default"_q).toBool());
				const auto btn = AddButtonWithIcon(
					layout,
					rpl::single(text),
					st::exteraButtonRow);
				btn->toggleOn(rpl::single(initial));
				btn->toggledChanges(
				) | rpl::on_next([=](bool v) {
					if (!key.isEmpty()) {
						PluginEngine::Instance().callSync(
							u"change_setting"_q,
							QJsonObject{
								{ u"id"_q, plugin.id },
								{ u"key"_q, key },
								{ u"value"_q, v },
							},
							1000);
						if (onChanged) {
							onChanged();
						}
					}
				}, btn->lifetime());
			} else if (type == u"selector"_q) {
				std::vector<QString> opts;
				for (const auto &ov : it.value(u"items"_q).toArray()) {
					opts.push_back(ov.toString());
				}
				const auto cur = it.value(u"value"_q).toInt(
					it.value(u"default"_q).toInt());
				const auto curText = (cur >= 0 && cur < int(opts.size()))
					? opts.at(cur)
					: QString();
				AddButtonWithLabel(
					layout,
					rpl::single(text),
					rpl::single(curText),
					st::exteraButtonRow
				)->setClickedCallback([=] {
					controller->show(Box([=](not_null<Ui::GenericBox*> sbox) {
						SingleChoiceBox(sbox, {
							.title = rpl::single(text),
							.options = opts,
							.initialSelection = cur,
							.callback = [=](int selected) {
								PluginEngine::Instance().callSync(
									u"change_setting"_q,
									QJsonObject{
										{ u"id"_q, plugin.id },
										{ u"key"_q, key },
										{ u"value"_q, selected },
									},
									1000);
							},
						});
					}));
				});
			} else if (type == u"input"_q || type == u"edit_text"_q) {
				const auto val = it.value(u"value"_q).toString(
					it.value(u"default"_q).toString());
				const auto field = layout->add(
					object_ptr<Ui::InputField>(
						layout,
						st::defaultInputField,
						Ui::InputField::Mode::NoNewlines,
						rpl::single(text),
						val),
					st::exteraRowPadding);
				field->submits() | rpl::on_next([=] {
					PluginEngine::Instance().callSync(
						u"change_setting"_q,
						QJsonObject{
							{ u"id"_q, plugin.id },
							{ u"key"_q, key },
							{ u"value"_q, field->getLastText() },
						},
						1000);
					controller->showToast(u"Параметр сохранён"_q);
				}, field->lifetime());
			} else {
				const auto clickable = it.value(u"has_on_click"_q).toBool();
				const auto btn = AddButtonWithIcon(
					layout,
					rpl::single(text),
					st::exteraButtonRow);
				if (clickable) {
					btn->setClickedCallback([=] {
						PluginEngine::Instance().callSync(
							u"click_setting"_q,
							QJsonObject{
								{ u"id"_q, plugin.id },
								{ u"index"_q, index },
							},
							1500);
					});
				}
			}
		}

		Ui::AddSkip(layout);
		Ui::AddDivider(layout);
		AddButtonWithIcon(
			layout,
			rpl::single(u"Открыть исходный код"_q),
			st::settingsButton,
			{ &st::menuIconEdit }
		)->setClickedCallback([=] {
			const auto codeRes = PluginEngine::Instance().callSync(
				u"get_code"_q,
				QJsonObject{ { u"id"_q, plugin.id } },
				1200);
			ShowCodeEditorBox(
				controller,
				plugin.id,
				codeRes.value(u"filename"_q).toString(plugin.id + u".plugin"_q),
				codeRes.value(u"code"_q).toString(),
				false,
				onChanged);
		});
		AddButtonWithIcon(
			layout,
			rpl::single(u"Удалить плагин"_q),
			st::settingsAttentionButtonWithIcon,
			{ &st::menuIconDeleteAttention }
		)->setClickedCallback([=] {
			PluginEngine::Instance().callSync(
				u"delete_plugin"_q,
				QJsonObject{ { u"id"_q, plugin.id } },
				1500);
			box->closeBox();
			if (onChanged) {
				onChanged();
			}
		});
		box->addButton(tr::lng_box_ok(), [=] { box->closeBox(); });
	}));
}

class ExteraPluginsSection : public Section<ExteraPluginsSection> {
public:
	ExteraPluginsSection(
		QWidget *parent,
		not_null<Window::SessionController*> controller);

	[[nodiscard]] rpl::producer<QString> title() override;

private:
	void rebuild();

	const not_null<Window::SessionController*> _controller;
	Ui::VerticalLayout *_content = nullptr;

};

ExteraPluginsSection::ExteraPluginsSection(
		QWidget *parent,
		not_null<Window::SessionController*> controller)
: Section(parent, controller)
, _controller(controller)
, _content(Ui::CreateChild<Ui::VerticalLayout>(this)) {
	rebuild();
	PluginEngine::Instance().pluginsChanged(
	) | rpl::on_next([=] {
		rebuild();
	}, lifetime());
}

rpl::producer<QString> ExteraPluginsSection::title() {
	return rpl::single(u"Плагины Python"_q);
}

void ExteraPluginsSection::rebuild() {
	_content->clear();
	auto &cfg = Config::Instance();
	auto &engine = PluginEngine::Instance();
	const auto plugins = engine.listPlugins();
	auto loadedCount = 0;
	for (const auto &p : plugins) {
		if (p.loaded) {
			++loadedCount;
		}
	}

	const auto stateLine = engine.isRunning()
		? u"SDK %1  ·  Активно %2 из %3"_q
			.arg(QString::fromLatin1(kSdkVersion))
			.arg(loadedCount)
			.arg(plugins.size())
		: (engine.lastError().isEmpty()
			? u"Движок плагинов не запущен"_q
			: engine.lastError());
	_content->add(
		object_ptr<Ui::FlatLabel>(
			_content,
			rpl::single(stateLine),
			st::exteraStatusLabel),
		st::exteraStatusPadding);

	const auto addToggle = [&](
			const QString &title,
			bool initial,
			Fn<void(bool)> onToggle) {
		const auto btn = AddButtonWithIcon(
			_content,
			rpl::single(title),
			st::settingsButtonNoIcon);
		btn->toggleOn(rpl::single(initial));
		btn->toggledChanges(
		) | rpl::on_next([=](bool v) {
			onToggle(v);
		}, btn->lifetime());
	};

	addToggle(u"Движок плагинов"_q, cfg.data().pluginsEngine, [=](bool v) {
		Config::Instance().update([v](SettingsData &d) { d.pluginsEngine = v; });
		PluginEngine::Instance().syncConfig();
		rebuild();
	});
	addToggle(u"Safe Mode"_q, cfg.data().pluginsSafeMode, [=](bool v) {
		Config::Instance().update([v](SettingsData &d) { d.pluginsSafeMode = v; });
		PluginEngine::Instance().syncConfig();
		rebuild();
	});
	addToggle(u"Dev Mode (горячая перезагрузка)"_q, cfg.data().pluginsDevMode, [](bool v) {
		Config::Instance().update([v](SettingsData &d) { d.pluginsDevMode = v; });
		PluginEngine::Instance().syncConfig();
	});

	AddButtonWithIcon(
		_content,
		rpl::single(u"Установить .plugin файл"_q),
		st::settingsButton,
		{ &st::menuIconAdd }
	)->setClickedCallback([=] {
		FileDialog::GetOpenPath(
			Core::App().getFileDialogParent(),
			u"Выберите плагин exteraGram"_q,
			u"Plugins (*.plugin *.py)"_q,
			[=](const FileDialog::OpenResult &res) {
				if (res.paths.isEmpty()) {
					return;
				}
				const auto path = res.paths.front();
				QFile file(path);
				if (!file.open(QIODevice::ReadOnly)) {
					return;
				}
				ShowAnalyzerAndInstallBox(
					_controller,
					QFileInfo(path).fileName(),
					QString::fromUtf8(file.readAll()),
					[=] { rebuild(); });
			});
	});

	AddButtonWithIcon(
		_content,
		rpl::single(u"Создать плагин"_q),
		st::settingsButton,
		{ &st::menuIconEdit }
	)->setClickedCallback([=] {
		ShowCodeEditorBox(
			_controller,
			{},
			u"custom_plugin.plugin"_q,
			DefaultPluginTemplate(),
			true,
			[=] { rebuild(); });
	});

	AddButtonWithIcon(
		_content,
		rpl::single(u"Перезагрузить все плагины"_q),
		st::settingsButton,
		{ &st::menuIconRestartBot }
	)->setClickedCallback([=] {
		PluginEngine::Instance().callSync(u"reload_all"_q, {}, 3000);
		rebuild();
		_controller->showToast(u"Плагины перезагружены"_q);
	});

	AddButtonWithIcon(
		_content,
		rpl::single(u"Консоль логов"_q),
		st::settingsButton,
		{ &st::menuIconGroupLog }
	)->setClickedCallback([=] {
		const auto res = PluginEngine::Instance().callSync(u"get_logs"_q, {}, 1200);
		QStringList lines;
		for (const auto &lv : res.value(u"logs"_q).toArray()) {
			lines.append(lv.toObject().value(u"text"_q).toString());
		}
		_controller->show(Box([=](not_null<Ui::GenericBox*> box) {
			box->setTitle(rpl::single(u"Консоль логов"_q));
			box->addRow(object_ptr<Ui::FlatLabel>(
				box,
				rpl::single(lines.isEmpty()
					? u"Логи пусты"_q
					: lines.join('\n')),
				st::exteraMonoBox));
			box->addButton(rpl::single(u"Очистить"_q), [=] {
				PluginEngine::Instance().callSync(u"clear_logs"_q, {}, 500);
				box->closeBox();
			});
			box->addButton(tr::lng_close(), [=] { box->closeBox(); });
		}));
	});

	AddButtonWithIcon(
		_content,
		rpl::single(u"Активные хуки"_q),
		st::settingsButton,
		{ &st::menuIconStats }
	)->setClickedCallback([=] {
		const auto res = PluginEngine::Instance().callSync(u"get_hooks"_q, {}, 1200);
		QStringList lines;
		for (const auto &hv : res.value(u"hooks"_q).toArray()) {
			const auto h = hv.toObject();
			lines.append(u"%1  ·  %2 (priority %3)"_q
				.arg(h.value(u"hook_name"_q).toString())
				.arg(h.value(u"plugin_name"_q).toString())
				.arg(h.value(u"priority"_q).toInt()));
		}
		_controller->show(Box([=](not_null<Ui::GenericBox*> box) {
			box->setTitle(rpl::single(u"Активные хуки"_q));
			box->addRow(object_ptr<Ui::FlatLabel>(
				box,
				rpl::single(lines.isEmpty()
					? u"Нет активных хуков"_q
					: lines.join('\n')),
				st::exteraMonoBox));
			box->addButton(tr::lng_close(), [=] { box->closeBox(); });
		}));
	});

	Ui::AddSkip(_content);
	Ui::AddDivider(_content);
	Ui::AddSkip(_content);
	Ui::AddSubsectionTitle(
		_content,
		rpl::single(u"Установленные плагины (%1)"_q.arg(plugins.size())));

	for (const auto &plugin : plugins) {
		const auto status = plugin.loaded
			? u"активен"_q
			: (plugin.enabled ? u"ошибка"_q : u"выкл"_q);
		const auto label = u"%1  ·  %2  ·  %3"_q
			.arg(plugin.version, plugin.riskLevel, status);
		const auto row = AddButtonWithLabel(
			_content,
			rpl::single(plugin.name),
			rpl::single(label),
			st::settingsButton,
			{ &st::menuIconBot });
		row->setClickedCallback([=, copy = plugin] {
			ShowPluginSettingsBox(_controller, copy, [=] { rebuild(); });
		});
	}

	Ui::AddSkip(_content);
	Ui::ResizeFitChild(this, _content);
}

} // namespace

Type ExteraPluginsId() {
	return ExteraPluginsSection::Id();
}

} // namespace Settings
