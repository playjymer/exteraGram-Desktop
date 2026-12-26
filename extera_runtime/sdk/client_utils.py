"""client_utils matching exteraGram SDK client_utils.pyi — wired to RuntimeBridge & Gateways."""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Generator
from typing import Any, Callable

from _bridge import bridge
from _tl_compat import SendMessageParams, TLRPC
from extera_utils.text_formatting import parse_text

STAGE_QUEUE = "stageQueue"
GLOBAL_QUEUE = "globalQueue"
CACHE_CLEAR_QUEUE = "cacheClearQueue"
SEARCH_QUEUE = "searchQueue"
PHONE_BOOK_QUEUE = "phoneBookQueue"
THEME_QUEUE = "themeQueue"
EXTERNAL_NETWORK_QUEUE = "externalNetworkQueue"
PLUGINS_QUEUE = "pluginsQueue"


def get_selected_account() -> int:
    return bridge.active_account


def get_hook_account() -> int | None:
    return bridge.hook_account_ctx.get()


@contextlib.contextmanager
def account_scope(account: int | None) -> Generator[None]:
    token = bridge.hook_account_ctx.set(account)
    try:
        yield
    finally:
        bridge.hook_account_ctx.reset(token)


class _DispatchQueueProxy:
    def __init__(self, name: str) -> None:
        self.name = name

    def postRunnable(self, fn: Callable[..., Any], delay: int = 0) -> None:
        run_on_queue(fn, self.name, delay)


def get_queue_by_name(queue_name: str) -> _DispatchQueueProxy:
    return _DispatchQueueProxy(queue_name)


def run_on_queue(fn: Callable[..., Any], queue_name: str = PLUGINS_QUEUE, delay: int = 0) -> None:
    if delay and delay > 0:
        timer = threading.Timer(delay / 1000.0, lambda: bridge.executor.submit(fn))
        timer.daemon = True
        timer.start()
        return
    bridge.executor.submit(fn)


class RequestCallback:
    def __init__(self, fn: Callable[..., Any], account: int | None = None) -> None:
        self._fn = fn
        self._account = account

    def run(self, response: Any, error: Any) -> None:
        with account_scope(self._account):
            self._fn(response, error)


def send_request(request: Any, fn: Callable[..., Any], *, account: int | None = None) -> int:
    acc = get_selected_account() if account is None else account
    req_name = type(request).__name__ if not isinstance(request, str) else request
    pm = bridge.plugin_manager
    if pm is not None:
        res = pm.dispatch_pre_request(req_name, acc, request)
        if res.strategy.value == "CANCEL":
            fn(None, TLRPC.TL_error(code=499, text="CANCELLED_BY_PLUGIN"))
            return 0
    fn(request, None)
    return 1


def _resolve_peer_id(peer: Any) -> int | str:
    return peer


def send_message(params: dict[str, Any] | SendMessageParams, parse_mode: str | None = None, *, account: int | None = None) -> Any:
    if isinstance(params, SendMessageParams):
        data = {"peer": params.peer, "message": params.message, "replyToMsg": params.replyToMsg, "path": params.path}
    else:
        data = dict(params)
    text = str(data.get("message") or data.get("caption") or "")
    if parse_mode:
        parsed = parse_text(text, parse_mode)
        text = parsed["text"]
    peer = data.get("peer", 0)
    reply_to = data.get("replyToMsg")
    reply_id = reply_to.id if hasattr(reply_to, "id") else reply_to

    gw = bridge.get_gateway()
    if gw is not None:
        return bridge.run_coro(gw.send_message(str(peer), text, reply_to=reply_id, skip_plugins=False))

    payload = {
        "action": "send_message",
        "account": get_selected_account() if account is None else account,
        "peer": str(peer),
        "text": text,
        "reply_to": reply_id,
    }
    bridge.emit_event({"type": "rpc_command", "data": payload})
    return payload


def send_text(peer: int | str, text: str, *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    params = {"peer": peer, "message": text, **kwargs}
    return send_message(params, parse_mode=parse_mode, account=account)


def send_photo(peer: int | str, file_path: str, caption: str = "", high_quality: bool = False, *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    return send_text(peer, caption or f"[Photo: {file_path}]", account=account, parse_mode=parse_mode, path=file_path, **kwargs)


def send_document(peer: int | str, file_path: str, caption: str = "", *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    return send_text(peer, caption or f"[Document: {file_path}]", account=account, parse_mode=parse_mode, path=file_path, **kwargs)


def send_video(peer: int | str, file_path: str, caption: str = "", *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    return send_text(peer, caption or f"[Video: {file_path}]", account=account, parse_mode=parse_mode, path=file_path, **kwargs)


def send_audio(peer: int | str, file_path: str, caption: str = "", *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    return send_text(peer, caption or f"[Audio: {file_path}]", account=account, parse_mode=parse_mode, path=file_path, **kwargs)


def edit_message(message_obj: Any, text: str | None = None, file_path: str | None = None, with_spoiler: bool = False, *, account: int | None = None, parse_mode: str | None = None, **kwargs: Any) -> Any:
    if text is None:
        return None
    chat_id = getattr(message_obj, "chat_id", None) or (message_obj.get("chat_id") if isinstance(message_obj, dict) else None)
    msg_id = getattr(message_obj, "id", None) or (message_obj.get("id") if isinstance(message_obj, dict) else None)
    if chat_id is None or msg_id is None:
        return None
    if parse_mode:
        text = parse_text(text, parse_mode)["text"]

    gw = bridge.get_gateway()
    if gw is not None:
        return bridge.run_coro(gw.edit_message(str(chat_id), int(msg_id), text))

    payload = {
        "action": "edit_message",
        "account": get_selected_account() if account is None else account,
        "peer": str(chat_id),
        "message_id": int(msg_id),
        "text": text,
    }
    bridge.emit_event({"type": "rpc_command", "data": payload})
    return payload


class _ControllerProxy:
    def __init__(self, name: str, account: int) -> None:
        self._name = name
        self._account = account

    def __repr__(self) -> str:
        return f"<{self._name} account={self._account}>"


class _UserConfigProxy:
    def __init__(self, account: int) -> None:
        self.account = account

    def getClientUserId(self) -> int:
        gw = bridge.get_gateway()
        if gw and getattr(gw, "current_user", None):
            return int(gw.current_user.get("id", 712345678))
        return 712345678

    def getCurrentUser(self) -> dict[str, Any]:
        gw = bridge.get_gateway()
        if gw and getattr(gw, "current_user", None):
            return dict(gw.current_user)
        return {"id": 712345678, "first_name": "Вы", "username": "extera_user"}


def get_last_fragment() -> Any:
    return _ControllerProxy("DesktopChatFragment", get_selected_account())


def get_account_instance(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("AccountInstance", get_selected_account() if account is None else account)


def get_messages_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("MessagesController", get_selected_account() if account is None else account)


def get_contacts_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("ContactsController", get_selected_account() if account is None else account)


def get_media_data_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("MediaDataController", get_selected_account() if account is None else account)


def get_connections_manager(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("ConnectionsManager", get_selected_account() if account is None else account)


def get_location_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("LocationController", get_selected_account() if account is None else account)


def get_notifications_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("NotificationsController", get_selected_account() if account is None else account)


def get_messages_storage(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("MessagesStorage", get_selected_account() if account is None else account)


def get_send_messages_helper(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("SendMessagesHelper", get_selected_account() if account is None else account)


def get_file_loader(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("FileLoader", get_selected_account() if account is None else account)


def get_secret_chat_helper(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("SecretChatHelper", get_selected_account() if account is None else account)


def get_download_controller(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("DownloadController", get_selected_account() if account is None else account)


def get_notifications_settings(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("NotificationsSettings", get_selected_account() if account is None else account)


def get_notification_center(account: int | None = None) -> _ControllerProxy:
    return _ControllerProxy("NotificationCenter", get_selected_account() if account is None else account)


def get_media_controller() -> _ControllerProxy:
    return _ControllerProxy("MediaController", get_selected_account())


def get_user_config(account: int | None = None) -> _UserConfigProxy:
    return _UserConfigProxy(get_selected_account() if account is None else account)


class AccountClient:
    def __init__(self, account: int) -> None:
        self.account = account

    def __eq__(self, other: object) -> bool:
        return isinstance(other, AccountClient) and self.account == other.account

    def __hash__(self) -> int:
        return hash(self.account)

    def get_account_instance(self) -> Any:
        return get_account_instance(self.account)

    def get_messages_controller(self) -> Any:
        return get_messages_controller(self.account)

    def get_contacts_controller(self) -> Any:
        return get_contacts_controller(self.account)

    def get_media_data_controller(self) -> Any:
        return get_media_data_controller(self.account)

    def get_connections_manager(self) -> Any:
        return get_connections_manager(self.account)

    def get_location_controller(self) -> Any:
        return get_location_controller(self.account)

    def get_notifications_controller(self) -> Any:
        return get_notifications_controller(self.account)

    def get_messages_storage(self) -> Any:
        return get_messages_storage(self.account)

    def get_send_messages_helper(self) -> Any:
        return get_send_messages_helper(self.account)

    def get_file_loader(self) -> Any:
        return get_file_loader(self.account)

    def get_secret_chat_helper(self) -> Any:
        return get_secret_chat_helper(self.account)

    def get_download_controller(self) -> Any:
        return get_download_controller(self.account)

    def get_notifications_settings(self) -> Any:
        return get_notifications_settings(self.account)

    def get_notification_center(self) -> Any:
        return get_notification_center(self.account)

    def get_user_config(self) -> Any:
        return get_user_config(self.account)

    def send_request(self, request: Any, fn: Callable[..., Any]) -> int:
        return send_request(request, fn, account=self.account)

    def send_message(self, params: dict[str, Any] | SendMessageParams, parse_mode: str | None = None) -> Any:
        return send_message(params, parse_mode=parse_mode, account=self.account)

    def send_text(self, peer: int | str, text: str, *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return send_text(peer, text, account=self.account, parse_mode=parse_mode, **kwargs)

    def send_photo(self, peer: int | str, file_path: str, caption: str = "", high_quality: bool = False, *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return send_photo(peer, file_path, caption, high_quality, account=self.account, parse_mode=parse_mode, **kwargs)

    def send_document(self, peer: int | str, file_path: str, caption: str = "", *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return send_document(peer, file_path, caption, account=self.account, parse_mode=parse_mode, **kwargs)

    def send_video(self, peer: int | str, file_path: str, caption: str = "", *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return send_video(peer, file_path, caption, account=self.account, parse_mode=parse_mode, **kwargs)

    def send_audio(self, peer: int | str, file_path: str, caption: str = "", *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return send_audio(peer, file_path, caption, account=self.account, parse_mode=parse_mode, **kwargs)

    def edit_message(self, message_obj: Any, text: str | None = None, file_path: str | None = None, with_spoiler: bool = False, *, parse_mode: str | None = None, **kwargs: Any) -> Any:
        return edit_message(message_obj, text, file_path, with_spoiler, account=self.account, parse_mode=parse_mode, **kwargs)


def get_client(account: int | None = None) -> AccountClient:
    return AccountClient(get_selected_account() if account is None else account)


class NotificationCenterDelegate:
    def __init__(self) -> None:
        pass

    def didReceivedNotification(self, id: int, account: int, args: Any = None) -> None:
        pass
