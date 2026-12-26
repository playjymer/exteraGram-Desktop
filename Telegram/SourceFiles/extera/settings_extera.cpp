/*
This file is part of exteraGram PC,
a fork of Telegram Desktop with exteraGram 13.2.2 features and Python plugins.
*/
#include "extera/settings_extera.h"

#include "core/application.h"
#include "core/file_utilities.h"
#include "extera/extera_config.h"
#include "extera/extera_plugin_engine.h"
#include "extera/extera_theme.h"
#include "extera/settings_extera_plugins.h"
#include "lang/lang_keys.h"
#include "settings/settings_common.h"
#include "settings/settings_common_session.h"
#include "ui/boxes/confirm_box.h"
#include "ui/boxes/single_choice_box.h"
#include "ui/ui_utility.h"
#include "ui/vertical_list.h"
#include "ui/widgets/buttons.h"
#include "ui/widgets/labels.h"
#include "ui/wrap/vertical_layout.h"
#include "window/window_controller.h"
#include "window/window_session_controller.h"

#include "styles/style_extera.h"
#include "styles/style_menu_icons.h"
#include "styles/style_settings.h"

#include <QtCore/QFile>

namespace Settings {
namespace {

using namespace Extera;

class ExteraSection : public Section<ExteraSection> {
public:
	ExteraSection(
		QWidget *parent,
		not_null<Window::SessionController*> controller);

	[[nodiscard]] rpl::producer<QString> title() override;

private:
	void setupContent(not_null<Window::SessionController*> controller);

};

ExteraSection::ExteraSection(
		QWidget *parent,
		not_null<Window::SessionController*> controller)
: Section(parent, controller) {
	setupContent(controller);
}

rpl::producer<QString> ExteraSection::title() {
	return rpl::single(u"exteraGram 13.2.2"_q);
}

void ExteraSection::setupContent(
		not_null<Window::SessionController*> controller) {
	const auto content = Ui::CreateChild<Ui::VerticalLayout>(this);
	auto &cfg = Config::Instance();

	const auto addToggle = [&](
			const QString &title,
			bool initial,
			Fn<void(bool)> onToggle,
			const style::icon *icon = nullptr) {
		const auto btn = icon
			? AddButtonWithIcon(
				content,
				rpl::single(title),
				st::settingsButton,
				{ icon })
			: AddButtonWithIcon(
				content,
				rpl::single(title),
				st::settingsButtonNoIcon);
		btn->toggleOn(rpl::single(initial));
		btn->toggledChanges(
		) | rpl::on_next([=](bool value) {
			onToggle(value);
		}, btn->lifetime());
		return btn;
	};

	// Quiet status summary (/unslop: neutral text, tabular versions, no pills)
	const auto plugins = PluginEngine::Instance().listPlugins();
	auto activeCount = 0;
	for (const auto &p : plugins) {
		if (p.loaded) {
			++activeCount;
		}
	}
	const auto summary = u"exteraGram %1  ·  tdesktop 7.5.4  ·  Python SDK %2  ·  Плагины: %3/%4"_q
		.arg(QString::fromLatin1(kVersion))
		.arg(QString::fromLatin1(kSdkVersion))
		.arg(activeCount)
		.arg(plugins.size());
	content->add(
		object_ptr<Ui::FlatLabel>(
			content,
			rpl::single(summary),
			st::exteraStatusLabel),
		st::exteraStatusPadding);

	AddButtonWithIcon(
		content,
		rpl::single(u"Плагины Python"_q),
		st::settingsButton,
		{ &st::menuIconBotCommands }
	)->setClickedCallback([=] {
		showOther(ExteraPluginsId());
	});

	Ui::AddSkip(content);
	Ui::AddDivider(content);
	Ui::AddSkip(content);

	// Privacy & Ghost Mode
	Ui::AddSubsectionTitle(content, rpl::single(u"Приватность и Ghost Mode"_q));

	addToggle(
		u"Ghost Mode"_q,
		cfg.data().ghostMode,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.ghostMode = v; });
		},
		&st::menuIconStealth);
	addToggle(
		u"Не отмечать сообщения прочитанными"_q,
		cfg.data().dontReadMessages,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.dontReadMessages = v; });
		});
	addToggle(
		u"Не отправлять статус набора текста"_q,
		cfg.data().dontSendTyping,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.dontSendTyping = v; });
		});
	addToggle(
		u"Всегда оставаться офлайн"_q,
		cfg.data().keepOffline,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.keepOffline = v; });
		});
	addToggle(
		u"Сохранять удалённые сообщения (Anti-Recall)"_q,
		cfg.data().antiRecall,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.antiRecall = v; });
		},
		&st::menuIconDelete);
	addToggle(
		u"Скрывать рекламу в каналах"_q,
		cfg.data().enableAdBlock,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.enableAdBlock = v; });
		},
		&st::menuIconBlock);
	addToggle(
		u"Скрывать номер телефона в профиле"_q,
		cfg.data().hidePhoneNumber,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.hidePhoneNumber = v; });
		},
		&st::menuIconLock);

	Ui::AddSkip(content);
	Ui::AddDividerText(
		content,
		rpl::single(u"Сохранено удалённых сообщений за всё время: %1"_q
			.arg(cfg.deletedCount())));
	Ui::AddSkip(content);

	// Appearance (/unslop Graphite + #E83030)
	Ui::AddSubsectionTitle(content, rpl::single(u"Внешний вид"_q));

	const auto themeLabel = [](const QString &preset) {
		if (preset == u"amoled"_q) return u"AMOLED"_q;
		if (preset == u"telegram"_q) return u"Стандартная"_q;
		return u"Graphite"_q;
	};
	const auto themeBtn = AddButtonWithLabel(
		content,
		rpl::single(u"Палитра оформления"_q),
		rpl::single(themeLabel(cfg.data().themePreset)),
		st::settingsButton,
		{ &st::menuIconPalette });
	themeBtn->setClickedCallback([=] {
		const auto options = std::vector<QString>{
			u"Graphite (#141415 + #E83030)"_q,
			u"AMOLED (#000000 + #E83030)"_q,
			u"Стандартная Telegram"_q,
		};
		const auto presetAt = [](int idx) {
			if (idx == 1) return u"amoled"_q;
			if (idx == 2) return u"telegram"_q;
			return u"graphite"_q;
		};
		const auto cur = (Config::Instance().data().themePreset == u"amoled"_q)
			? 1
			: (Config::Instance().data().themePreset == u"telegram"_q ? 2 : 0);
		controller->show(Box([=](not_null<Ui::GenericBox*> box) {
			SingleChoiceBox(box, {
				.title = rpl::single(u"Палитра оформления"_q),
				.options = options,
				.initialSelection = cur,
				.callback = [=](int idx) {
					const auto preset = presetAt(idx);
					Config::Instance().update([preset](SettingsData &d) {
						d.themePreset = preset;
					});
					ApplyThemePreset(preset, Config::Instance().data().accentColor);
				},
			});
		}));
	});

	addToggle(
		u"Показывать секунды в метках времени"_q,
		cfg.data().formatTimeWithSeconds,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) {
				d.formatTimeWithSeconds = v;
			});
		});
	addToggle(
		u"Не округлять большие счётчики"_q,
		cfg.data().disableNumberRounding,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) {
				d.disableNumberRounding = v;
			});
		});

	Ui::AddSkip(content);
	Ui::AddDivider(content);
	Ui::AddSkip(content);

	// Chats & Utilities
	Ui::AddSubsectionTitle(content, rpl::single(u"Чаты и утилиты"_q));

	const auto idLabel = [](int mode) {
		if (mode == 0) return u"Скрыто"_q;
		if (mode == 2) return u"Bot API"_q;
		return u"Telegram API"_q;
	};
	AddButtonWithLabel(
		content,
		rpl::single(u"ID, DC и дата регистрации в профиле"_q),
		rpl::single(idLabel(cfg.data().showIdAndDc)),
		st::settingsButton,
		{ &st::menuIconInfo }
	)->setClickedCallback([=] {
		controller->show(Box([=](not_null<Ui::GenericBox*> box) {
			const auto options = std::vector<QString>{
				u"Скрыто"_q,
				u"Telegram API"_q,
				u"Bot API (-100...)"_q,
			};
			SingleChoiceBox(box, {
				.title = rpl::single(u"Отображение ID в профиле"_q),
				.options = options,
				.initialSelection = Config::Instance().data().showIdAndDc,
				.callback = [](int idx) {
					Config::Instance().update([idx](SettingsData &d) {
						d.showIdAndDc = idx;
					});
				},
			});
		}));
	});

	addToggle(
		u"Фильтр Zalgo-символов при отправке"_q,
		cfg.data().filterZalgo,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.filterZalgo = v; });
			PluginEngine::Instance().syncConfig();
		});
	addToggle(
		u"Inline-вычисления и конвертер"_q,
		cfg.data().inlineResults,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.inlineResults = v; });
			PluginEngine::Instance().syncConfig();
		});
	addToggle(
		u"Подпись при экспорте сообщений"_q,
		cfg.data().exportWatermark,
		[](bool v) {
			Config::Instance().update([v](SettingsData &d) { d.exportWatermark = v; });
		});

	Ui::AddSkip(content);
	Ui::AddDivider(content);
	Ui::AddSkip(content);

	// Backup & Reset
	Ui::AddSubsectionTitle(content, rpl::single(u"Конфигурация"_q));

	AddButtonWithIcon(
		content,
		rpl::single(u"Экспортировать настройки"_q),
		st::settingsButton,
		{ &st::menuIconExport }
	)->setClickedCallback([=] {
		FileDialog::GetWritePath(
			Core::App().getFileDialogParent(),
			u"Сохранить бэкап exteraGram"_q,
			u"JSON (*.json)"_q,
			u"exteragram-pc-backup.json"_q,
			[=](QString &&path) {
				if (path.isEmpty()) {
					return;
				}
				QFile file(path);
				if (file.open(QIODevice::WriteOnly)) {
					file.write(Config::Instance().exportBackupJson());
					controller->showToast(u"Настройки экспортированы"_q);
				}
			});
	});

	AddButtonWithIcon(
		content,
		rpl::single(u"Импортировать настройки"_q),
		st::settingsButton,
		{ &st::menuIconImportTheme }
	)->setClickedCallback([=] {
		FileDialog::GetOpenPath(
			Core::App().getFileDialogParent(),
			u"Открыть бэкап exteraGram"_q,
			u"JSON (*.json)"_q,
			[=](const FileDialog::OpenResult &res) {
				if (res.paths.isEmpty()) {
					return;
				}
				QFile file(res.paths.front());
				if (file.open(QIODevice::ReadOnly)
					&& Config::Instance().importBackupJson(file.readAll())) {
					PluginEngine::Instance().syncConfig();
					controller->showToast(u"Настройки импортированы"_q);
				} else {
					controller->showToast(u"Не удалось прочитать файл бэкапа"_q);
				}
			});
	});

	AddButtonWithIcon(
		content,
		rpl::single(u"Сбросить настройки exteraGram"_q),
		st::settingsAttentionButtonWithIcon,
		{ &st::menuIconRestoreAttention }
	)->setClickedCallback([=] {
		controller->show(Ui::MakeConfirmBox({
			.text = rpl::single(u"Сбросить все параметры exteraGram к значениям по умолчанию"_q),
			.confirmed = [=](Fn<void()> close) {
				Config::Instance().resetToDefaults();
				PluginEngine::Instance().syncConfig();
				controller->showToast(u"Настройки сброшены"_q);
				close();
			},
			.confirmText = rpl::single(u"Сбросить"_q),
		}));
	});

	Ui::AddSkip(content);
	Ui::ResizeFitChild(this, content);
}

} // namespace

Type ExteraId() {
	return ExteraSection::Id();
}

} // namespace Settings
