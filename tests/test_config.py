"""配置：全部来自环境变量，缺失时有明确默认值与校验。"""
from __future__ import annotations

import pytest

from app.config import Settings


def test_defaults() -> None:
    s = Settings.from_env({})
    assert s.upstream_url == "http://192.168.2.8:8021"
    assert s.listen_port == 8022
    assert s.log_level == "INFO"
    assert s.played_threshold == 0.9
    assert s.db_path.endswith(".db")


def test_env_overrides_and_url_normalized() -> None:
    s = Settings.from_env(
        {
            "UPSTREAM_URL": "http://10.0.0.9:8021/",
            "LISTEN_PORT": "9100",
            "DB_PATH": "data/x.db",
            "LOG_LEVEL": "debug",
            "PLAYED_THRESHOLD": "0.95",
        }
    )
    assert s.upstream_url == "http://10.0.0.9:8021"
    assert s.listen_port == 9100
    assert s.db_path == "data/x.db"
    assert s.log_level == "DEBUG"
    assert s.played_threshold == 0.95


def test_invalid_port_rejected() -> None:
    with pytest.raises(ValueError):
        Settings.from_env({"LISTEN_PORT": "not-a-port"})


def test_threshold_out_of_range_rejected() -> None:
    with pytest.raises(ValueError):
        Settings.from_env({"PLAYED_THRESHOLD": "1.5"})


def test_interval_and_grace_reject_negative_or_non_finite() -> None:
    for name in ("NATIVE_MIN_INTERVAL", "SYNC_GRACE_SECONDS"):
        for raw in ("-1", "nan", "inf"):
            with pytest.raises(ValueError):
                Settings.from_env({name: raw})


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ValueError):
        Settings.from_env({"LOG_LEVEL": "TRACE"})


def test_user_map_parsed() -> None:
    settings = Settings.from_env({"NATIVE_USER_MAP": "uid1=user1, uid2=user2,bad,=x,y="})
    assert settings.native_user_map == {"uid1": "user1", "uid2": "user2"}
