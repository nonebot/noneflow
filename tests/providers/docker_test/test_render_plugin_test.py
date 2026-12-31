import runpy
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest
from inline_snapshot import snapshot
from nonebug import App


@pytest.mark.parametrize(
    ("plugin_type", "marker", "should_warn"),
    [
        ("library", None, True),
        ("library", "demo/sub", False),
        ("library", "demo", False),
        ("application", None, False),
    ],
)
async def test_runner_typing_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    plugin_type: str,
    marker: str | None,
    should_warn: bool,
):
    from src.providers.docker_test.render import render_runner

    monkeypatch.chdir(tmp_path)
    package = tmp_path / "demo" / "sub"
    package.mkdir(parents=True)
    if marker:
        (tmp_path / marker / "py.typed").touch()

    for name, path in (("demo", package.parent), ("demo.sub", package)):
        module = ModuleType(name)
        module.__path__ = [str(path)]
        monkeypatch.setitem(sys.modules, name, module)
    metadata = SimpleNamespace(
        name="demo",
        description="",
        usage="",
        type=plugin_type,
        homepage=None,
        supported_adapters=None,
        config=None,
    )
    plugin = SimpleNamespace(metadata=metadata, module=sys.modules["demo.sub"])
    logger = Mock()
    monkeypatch.setattr("nonebot.init", Mock())
    monkeypatch.setattr("nonebot.load_plugin", Mock(return_value=plugin))
    monkeypatch.setattr("nonebot.logger", logger)
    runner = tmp_path / "runner.py"
    runner.write_text(await render_runner("demo.sub", []), encoding="utf-8")
    runpy.run_path(str(runner))

    assert (tmp_path / "metadata.json").is_file()
    if should_warn:
        logger.warning.assert_called_once()
        assert "py.typed" in logger.warning.call_args.args[0]
    else:
        logger.warning.assert_not_called()


async def test_render_runner(app: App):
    """测试生成 runner.py 文件内容"""
    from src.providers.docker_test.render import render_runner

    comment = await render_runner("nonebot_plugin_treehelp", ["nonebot_plugin_alconna"])
    assert comment == snapshot(
        """\
import json
import sys
from pathlib import Path

from nonebot import init, load_plugin, logger, require
from pydantic import BaseModel


class SetEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, set):
            return list(o)
        return json.JSONEncoder.default(self, o)


def has_typing_marker(module):
    name = module.__name__
    while name:
        paths = getattr(sys.modules.get(name), "__path__", ())
        if any((Path(path) / "py.typed").is_file() for path in paths):
            return True
        name = name.rpartition(".")[0]
    return False


init()
plugin = load_plugin("nonebot_plugin_treehelp")

if not plugin:
    exit(1)
else:
    if plugin.metadata:
        if plugin.metadata.type == "library" and not has_typing_marker(plugin.module):
            logger.warning("未找到 py.typed，请检查库插件的安装包是否包含 PEP 561 类型标记")

        metadata = {
            "name": plugin.metadata.name,
            "desc": plugin.metadata.description,
            "usage": plugin.metadata.usage,
            "type": plugin.metadata.type,
            "homepage": plugin.metadata.homepage,
            "supported_adapters": plugin.metadata.supported_adapters,
        }
        with open("metadata.json", "w", encoding="utf-8") as f:
            try:
                f.write(f"{json.dumps(metadata, cls=SetEncoder)}")
            except Exception:
                f.write("{}")

        if plugin.metadata.config and not issubclass(plugin.metadata.config, BaseModel):
            logger.error("插件配置项不是 Pydantic BaseModel 的子类")
            exit(1)

require("nonebot_plugin_alconna")
"""
    )


async def test_render_fake(app: App):
    """测试生成 fake.py 文件内容"""
    from src.providers.docker_test.render import render_fake

    comment = await render_fake()
    assert comment == snapshot(
        """\
from typing import Optional, Union
from collections.abc import AsyncGenerator
from nonebot import logger
from nonebot.drivers import (
    ASGIMixin,
    HTTPClientMixin,
    HTTPClientSession,
    HTTPVersion,
    Request,
    Response,
    WebSocketClientMixin,
)
from nonebot.drivers import Driver as BaseDriver
from nonebot.internal.driver.model import (
    CookieTypes,
    HeaderTypes,
    QueryTypes,
)
from typing_extensions import override


class Driver(BaseDriver, ASGIMixin, HTTPClientMixin, WebSocketClientMixin):
    @property
    @override
    def type(self) -> str:
        return "fake"

    @property
    @override
    def logger(self):
        return logger

    @override
    def run(self, *args, **kwargs):
        super().run(*args, **kwargs)

    @property
    @override
    def server_app(self):
        return None

    @property
    @override
    def asgi(self):
        raise NotImplementedError

    @override
    def setup_http_server(self, setup):
        raise NotImplementedError

    @override
    def setup_websocket_server(self, setup):
        raise NotImplementedError

    @override
    async def request(self, setup: Request) -> Response:
        raise NotImplementedError

    @override
    async def websocket(self, setup: Request) -> Response:
        raise NotImplementedError

    @override
    async def stream_request(
        self,
        setup: Request,
        *,
        chunk_size: int = 1024,
    ) -> AsyncGenerator[Response, None]:
        raise NotImplementedError

    @override
    def get_session(
        self,
        params: QueryTypes = None,
        headers: HeaderTypes = None,
        cookies: CookieTypes = None,
        version: Union[str, HTTPVersion] = HTTPVersion.H11,
        timeout: Optional[float] = None,
        proxy: Optional[str] = None,
    ) -> HTTPClientSession:
        raise NotImplementedError
"""
    )
