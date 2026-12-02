"""End-to-end test of live backup progress against a fake Duplicati server."""

import time
from datetime import timedelta
from unittest.mock import patch

import jwt
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.const import CONF_PASSWORD, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.duplicati.const import CONF_BACKUPS, DOMAIN

BACKUP = {
    "Backup": {
        "ID": "1",
        "Name": "Docs",
        "Description": "",
        "TargetURL": "file:///backups/docs",
        "Metadata": {
            "LastBackupStarted": "20261123T020000Z",
            "LastBackupFinished": "20261123T020500Z",
            "LastBackupDuration": "00:05:00.0000000",
            "SourceFilesSize": "1048576000",
            "SourceFilesCount": "1234",
            "TargetFilesSize": "524288000",
            "TargetFilesCount": "42",
        },
    },
    "Schedule": None,
}


def running(phase, processed, total, psize, tsize, **extra):
    """Build a progressstate payload for a running backup."""
    return {
        "BackupID": "1",
        "TaskID": 7,
        "BackendAction": "Put",
        "BackendPath": "duplicati-b1.dblock.zip.aes",
        "BackendFileSize": 52428800,
        "BackendFileProgress": 1048576,
        "BackendSpeed": 2097152,
        "BackendIsBlocking": False,
        "CurrentFilename": "/source/docs/report.pdf",
        "CurrentFilesize": 1000,
        "CurrentFileoffset": 0,
        "CurrentFilecomplete": False,
        "Phase": phase,
        "OverallProgress": 0.0,
        "ProcessedFileCount": processed,
        "ProcessedFileSize": psize,
        "TotalFileCount": total,
        "TotalFileSize": tsize,
        "StillCounting": False,
        **extra,
    }


@pytest.fixture
async def fake_duplicati(socket_enabled):
    """Run a minimal fake Duplicati server."""
    state = {"progress": None}

    async def login(_req):
        token = jwt.encode(
            {"exp": int(time.time()) + 3600}, "test-key-" + "x" * 32, algorithm="HS256"
        )
        return web.json_response({"AccessToken": token})

    async def systeminfo(_req):
        return web.json_response({"ServerVersion": "2.2.0.3", "APIVersion": 1})

    async def backup(_req):
        return web.json_response(BACKUP)

    async def progressstate(_req):
        if state["progress"] is None:
            # What Duplicati 2.1+ returns when idle
            return web.json_response(
                {"Error": "No active backup", "Code": 404}, status=404
            )
        return web.json_response(state["progress"])

    app = web.Application()
    app.router.add_post("/api/v1/auth/login", login)
    app.router.add_get("/api/v1/systeminfo", systeminfo)
    app.router.add_get("/api/v1/backup/1", backup)
    app.router.add_get("/api/v1/progressstate", progressstate)
    server = TestServer(app)
    await server.start_server()
    yield server, state
    await server.close()


def _state(hass, registry, host, key):
    entity_id = registry.async_get_entity_id(
        "sensor" if key != "current_backup_status" else "binary_sensor",
        DOMAIN,
        f"{host}/1-{key}",
    )
    assert entity_id, key
    return hass.states.get(entity_id)


@patch("custom_components.duplicati.coordinator.MONITORING_UPDATE_DATA_WAIT_SECONDS", 0)
async def test_live_progress(hass: HomeAssistant, fake_duplicati) -> None:
    """Progress sensors follow a backup from idle, through running, to done."""
    server, state = fake_duplicati
    host = f"{server.host}:{server.port}"
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=3,
        data={
            CONF_URL: f"http://{host}",
            CONF_PASSWORD: "pw",
            CONF_VERIFY_SSL: False,
            CONF_BACKUPS: {"1": "Docs"},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reg = er.async_get(hass)

    def s(key):
        return _state(hass, reg, host, key)

    # Idle
    assert s("current_backup_phase").state == "idle"
    assert s("current_backup_progress").state == "unknown"
    assert s("current_backup_status").state == "off"
    assert s("last_backup_source_files_count").state == "1234"
    # Current-file sensor is disabled by default
    assert (
        reg.async_get(
            reg.async_get_entity_id("sensor", DOMAIN, f"{host}/1-current_backup_file")
        ).disabled_by
        is not None
    )

    # Backup starts (detected on the next regular poll)
    state["progress"] = running(
        "Backup_ProcessingFiles", 0, 0, 0, 0, StillCounting=True
    )
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinators"]["1"]
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert s("current_backup_status").state == "on"
    assert s("current_backup_phase").state == "processing_files"
    assert s("current_backup_progress").state == "unknown"  # still counting
    assert s("current_backup_phase").attributes["still_counting"] is True

    # Five seconds later, counting is done and work progressed
    state["progress"] = running(
        "Backup_ProcessingFiles", 300, 1200, 250_000_000, 1_000_000_000
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert s("current_backup_processed_files").state == "300"
    assert s("current_backup_total_files").state == "1200"
    # Counts must be numeric sensors (not text) so HA graphs them
    for key in ("current_backup_processed_files", "current_backup_total_files"):
        assert s(key).attributes.get("state_class") == "measurement"
    assert float(s("current_backup_progress").state) == 25.0
    assert float(s("current_backup_processed_size").state) == pytest.approx(250.0)
    phase = s("current_backup_phase")
    assert phase.attributes["backend_action"] == "Put"
    assert phase.attributes["duplicati_phase"] == "Backup_ProcessingFiles"

    # Later phase: uses Duplicati's own OverallProgress
    state["progress"] = running(
        "Backup_WaitForUpload",
        1200,
        1200,
        1_000_000_000,
        1_000_000_000,
        OverallProgress=0.9,
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=12))
    await hass.async_block_till_done()
    assert s("current_backup_phase").state == "wait_for_upload"
    assert float(s("current_backup_progress").state) == 90.0

    # Done
    state["progress"] = running(
        "Backup_Complete", 1200, 1200, 1_000_000_000, 1_000_000_000
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=18))
    await hass.async_block_till_done()
    assert s("current_backup_status").state == "off"
    assert s("current_backup_phase").state == "idle"
    assert s("current_backup_processed_files").state == "unknown"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_other_backup_running_is_ignored(hass: HomeAssistant, fake_duplicati):
    """Progress of a different backup job must not show up on this device."""
    server, state = fake_duplicati
    host = f"{server.host}:{server.port}"
    state["progress"] = {
        **running("Backup_ProcessingFiles", 5, 10, 5, 10),
        "BackupID": "2",
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=3,
        data={
            CONF_URL: f"http://{host}",
            CONF_PASSWORD: "pw",
            CONF_VERIFY_SSL: False,
            CONF_BACKUPS: {"1": "Docs"},
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    reg = er.async_get(hass)
    assert _state(hass, reg, host, "current_backup_phase").state == "idle"
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
