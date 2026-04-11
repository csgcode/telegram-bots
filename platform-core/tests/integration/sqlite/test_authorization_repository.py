from __future__ import annotations

import sqlite3

import pytest

from telegram_bots.adapters.sqlite.authorization_repository import SQLiteAuthorizationRepository
from telegram_bots.adapters.sqlite.migrations import MigrationRunner
from telegram_bots.adapters.sqlite.repositories import SQLiteIdentityRepository
from telegram_bots.application.policies.authorization_policy import AuthorizationPolicy


@pytest.mark.integration
@pytest.mark.sqlite
def test_group_grant_resolves_effective_permission(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    auth = SQLiteAuthorizationRepository(sqlite_test_db_path)

    user = identities.create_user(telegram_user_id=101, display_name="alice")
    group = identities.create_group(name="friends")
    identities.add_user_to_group(user.id, group.id)
    app = identities.create_app(key="codex_chat", name="Codex")

    permission_id = auth.create_permission("app.invoke")
    role_id = auth.create_role(scope="app", name="app_user")
    auth.add_permission_to_role(role_id=role_id, permission_id=permission_id)
    auth.grant_app_role(principal_type="group", principal_id=group.id, app_id=app.id, role_id=role_id)

    permissions = auth.get_effective_permissions(user_id=user.id, app_id=app.id)
    assert permissions == {"app.invoke"}


@pytest.mark.integration
@pytest.mark.sqlite
def test_disabled_group_does_not_confer_permissions(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    auth = SQLiteAuthorizationRepository(sqlite_test_db_path)

    user = identities.create_user(telegram_user_id=101, display_name="alice")
    group = identities.create_group(name="suspended", status="disabled")
    identities.add_user_to_group(user.id, group.id)
    app = identities.create_app(key="codex_chat", name="Codex")

    permission_id = auth.create_permission("app.invoke")
    role_id = auth.create_role(scope="app", name="app_user")
    auth.add_permission_to_role(role_id=role_id, permission_id=permission_id)
    auth.grant_app_role(principal_type="group", principal_id=group.id, app_id=app.id, role_id=role_id)

    permissions = auth.get_effective_permissions(user_id=user.id, app_id=app.id)
    assert permissions == set()


@pytest.mark.integration
@pytest.mark.sqlite
def test_global_grant_resolves_platform_admin(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    auth = SQLiteAuthorizationRepository(sqlite_test_db_path)

    user = identities.create_user(telegram_user_id=101, display_name="alice")
    permission_id = auth.create_permission("platform.admin")
    role_id = auth.create_role(scope="global", name="platform_admin")
    auth.add_permission_to_role(role_id=role_id, permission_id=permission_id)
    auth.grant_global_role(principal_type="user", principal_id=user.id, role_id=role_id)

    permissions = auth.get_effective_permissions(user_id=user.id, app_id=None)
    assert permissions == {"platform.admin"}


@pytest.mark.integration
@pytest.mark.sqlite
def test_grant_scope_mismatch_rejected(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    identities = SQLiteIdentityRepository(sqlite_test_db_path)
    auth = SQLiteAuthorizationRepository(sqlite_test_db_path)
    app = identities.create_app(key="codex_chat", name="Codex")
    user = identities.create_user(telegram_user_id=101, display_name="alice")

    permission_id = auth.create_permission("app.invoke")
    app_role_id = auth.create_role(scope="app", name="app_user")
    global_role_id = auth.create_role(scope="global", name="platform_admin")
    auth.add_permission_to_role(role_id=app_role_id, permission_id=permission_id)
    auth.add_permission_to_role(role_id=global_role_id, permission_id=permission_id)

    with pytest.raises(ValueError):
        auth.grant_global_role(principal_type="user", principal_id=user.id, role_id=app_role_id)

    with pytest.raises(ValueError):
        auth.grant_app_role(principal_type="user", principal_id=user.id, app_id=app.id, role_id=global_role_id)


@pytest.mark.integration
@pytest.mark.sqlite
def test_policy_denial_persists_audit_event(sqlite_test_db_path) -> None:
    MigrationRunner(sqlite_test_db_path).apply()
    auth = SQLiteAuthorizationRepository(sqlite_test_db_path)
    policy = AuthorizationPolicy(auth)

    decision = policy.authorize(
        telegram_user_id=999,
        required_permission="app.invoke",
        action="app.command",
        app_id=1,
    )

    assert decision.allowed is False
    with sqlite3.connect(sqlite_test_db_path) as conn:
        row = conn.execute("SELECT action, reason FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
    assert row is not None
    assert row[0] == "app.command"
    assert row[1] == "unknown_user"
