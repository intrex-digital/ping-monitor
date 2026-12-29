"""Site-scope policy and ORM filtering tests."""

import pytest
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.orm import Session

from app.core.site_access import (
    SiteAccess,
    SiteScopeDeniedError,
    descendants,
    reset_site_access,
    set_site_access,
)
from app.models import DeviceGroup, Host, ServiceCheck, Site, Target, TargetGroupMembership


def test_site_scope_includes_descendants_and_stops_at_other_roots() -> None:
    allowed = descendants(
        {1},
        {
            1: None,
            2: 1,
            3: 2,
            4: None,
            5: 4,
        },
    )

    assert allowed == frozenset({1, 2, 3})


def test_orm_scope_filters_sites_targets_hosts_and_related_rows() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE sites (id INTEGER PRIMARY KEY, parent_site_id INTEGER)")
        )
        connection.execute(
            text(
                "CREATE TABLE hosts (id INTEGER PRIMARY KEY, name TEXT, address TEXT, "
                "group_name TEXT, notes TEXT, enabled BOOLEAN, created_at DATETIME, "
                "updated_at DATETIME)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE targets (id INTEGER PRIMARY KEY, site_id INTEGER, "
                "legacy_host_id INTEGER, name TEXT, host_or_ip TEXT)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE device_groups (id INTEGER PRIMARY KEY, name TEXT, "
                "parent_group_id INTEGER, site_id INTEGER, description TEXT, "
                "created_at DATETIME, updated_at DATETIME)"
            )
        )
        connection.execute(
            text("CREATE TABLE target_group_memberships (target_id INTEGER, group_id INTEGER)")
        )
        connection.execute(
            text("CREATE TABLE service_checks (id INTEGER PRIMARY KEY, target_id INTEGER)")
        )
        connection.execute(
            text("INSERT INTO sites (id, parent_site_id) VALUES (1, NULL), (2, 1), (3, NULL)")
        )
        connection.execute(
            text(
                "INSERT INTO hosts (id, name, address, enabled) VALUES "
                "(20, 'scoped', '192.0.2.20', 1), "
                "(21, 'hidden', '192.0.2.21', 1), "
                "(22, 'unassigned', '192.0.2.22', 1)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO targets (id, site_id, legacy_host_id, name, host_or_ip) VALUES "
                "(10, 1, 20, 'parent target', '192.0.2.20'), "
                "(11, 3, 21, 'hidden target', '192.0.2.21'), "
                "(12, NULL, NULL, 'unassigned target', '192.0.2.22')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO device_groups (id, name, site_id) VALUES "
                "(30, 'allowed site group', 1), "
                "(31, 'other site group', 3), "
                "(32, 'unassigned group', NULL), "
                "(33, 'group with hidden targets', NULL)"
            )
        )
        connection.execute(
            text("INSERT INTO target_group_memberships (target_id, group_id) VALUES (11, 33)")
        )
        connection.execute(
            text("INSERT INTO target_group_memberships (target_id, group_id) VALUES (11, 30)")
        )
        connection.execute(
            text(
                "INSERT INTO service_checks (id, target_id) VALUES (100, 10), (101, 11), (102, 12)"
            )
        )

    token = set_site_access(SiteAccess(frozenset({1, 2})))
    try:
        with Session(engine) as session:
            assert session.scalars(select(Site.id).order_by(Site.id)).all() == [1, 2]
            assert session.scalars(select(Target.id).order_by(Target.id)).all() == [10, 12]
            assert session.scalars(select(Host.id).order_by(Host.id)).all() == [20, 22]
            assert session.scalars(select(DeviceGroup.id).order_by(DeviceGroup.id)).all() == [
                30,
                32,
            ]
            assert session.scalars(select(TargetGroupMembership.group_id)).all() == []
            assert session.scalars(select(ServiceCheck.id).order_by(ServiceCheck.id)).all() == [
                100,
                102,
            ]
            session.execute(update(Target).where(Target.id.in_([10, 11])).values(name="updated"))
            assert session.scalars(select(Target.id).where(Target.name == "updated")).all() == [10]

            session.add(ServiceCheck(target_id=11))
            with pytest.raises(SiteScopeDeniedError, match="outside your assigned scope"):
                session.flush()
    finally:
        reset_site_access(token)
        engine.dispose()
