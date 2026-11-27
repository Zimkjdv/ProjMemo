from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import partial
import json
import os
import sqlite3

import pytest

from app import backup_activity
from app.backup import create_database_backup, recovery_directory
from app.backup_inspection import database_fingerprint, inspect_backup
from app.main import create_app
from app.presentation import local_file_timestamp, local_timestamp, templates
from app.services import backups
from tests.client import TestClient
from tests.test_backup_r11 import sources, token_from
from tests.test_migrations import legacy_database


def test_download_record_is_real_persistent_and_preview_does_not_create_it(sources):
    current, incoming = sources
    before = database_fingerprint(current)
    with TestClient(create_app(), follow_redirects=False) as client:
        assert backup_activity.read_download_activity(current) == {"state": "missing"}
        assert not recovery_directory(current).exists()
        page = client.post('/settings/backup/preview', files={'backup_file': ('fixture.sqlite3', incoming.read_bytes())})
        token_from(page)
        assert backup_activity.read_download_activity(current) == {"state": "missing"}
        assert not recovery_directory(current).exists()
        started = datetime.now(timezone.utc)
        downloaded = client.get('/settings/backup/download')
        assert downloaded.status_code == 200 and downloaded.content.startswith(b'SQLite format 3\0')
        record = backup_activity.read_download_activity(current)
        assert record['state'] == 'recorded'
        assert started <= datetime.fromisoformat(record['iso']) <= datetime.now(timezone.utc)
        assert backups.backup_page_data()['recovery_count'] == 0
        assert database_fingerprint(current) == before
    with TestClient(create_app()) as client:
        assert record['iso'] in client.get('/settings/backup').text


@pytest.mark.parametrize('content', ['{}', 'broken', '{"version":1,"generated_at":"not-a-date"}',
    '{"version":true,"generated_at":"2026-10-22T10:00:00+00:00"}',
    '{"version":1,"generated_at":"2026-10-22T10:00:00"}', 'x' * 1025])
def test_invalid_activity_is_not_presented_as_a_real_backup(sources, content):
    current, _ = sources
    directory = recovery_directory(current); directory.mkdir()
    (directory / 'download-activity.json').write_text(content, encoding='utf-8')
    assert backup_activity.read_download_activity(current) == {'state': 'unavailable'}
    with TestClient(create_app()) as client:
        response = client.get('/settings/backup')
        assert response.status_code == 200
        assert 'data-backup-download-time>紀錄無法讀取</dd>' in response.text


def test_metadata_write_failure_does_not_break_download_or_touch_database(sources, monkeypatch):
    current, _ = sources
    def fail(*args, **kwargs):
        raise OSError('synthetic failure')
    monkeypatch.setattr(backup_activity.os, 'replace', fail)
    before = current.read_bytes()
    with TestClient(create_app()) as client:
        assert client.get('/settings/backup/download').status_code == 200
    assert current.read_bytes() == before
    assert backup_activity.read_download_activity(current) == {'state': 'missing'}
    assert not list(recovery_directory(current).glob('.download-activity-*'))
    assert 'WARNING backup_activity_record_unavailable' in (current.parent / 'logs/projmemo.log').read_text(encoding='utf-8')


def test_failed_snapshot_does_not_create_a_false_download_record(sources, monkeypatch):
    current, _ = sources
    def fail():
        raise OSError('synthetic snapshot failure')
    monkeypatch.setattr(backups, 'database_snapshot', fail)
    with pytest.raises(OSError):
        backups.download_snapshot()
    assert backup_activity.read_download_activity(current) == {'state': 'missing'}
    assert not recovery_directory(current).exists()


def test_activity_rejects_hard_links_without_modifying_the_target(sources):
    current, _ = sources
    target = current.parent / 'outside.json'
    target.write_text(json.dumps({'version': 1, 'generated_at': '2026-10-22T00:00:00+00:00'}), encoding='utf-8')
    directory = recovery_directory(current); directory.mkdir()
    os.link(target, directory / 'download-activity.json')
    before = target.read_bytes()
    assert backup_activity.read_download_activity(current) == {'state': 'unavailable'}
    backup_activity.record_download_generation(current)
    assert target.read_bytes() == before


def test_activity_survives_database_restore_and_does_not_add_recovery_points(sources):
    current, incoming = sources
    with TestClient(create_app(), follow_redirects=False) as client:
        assert client.get('/settings/backup/download').status_code == 200
        record = backup_activity.read_download_activity(current)
        assert client.post('/settings/backup/restore', files={'backup_file': ('fixture.sqlite3', incoming.read_bytes())}).status_code == 303
        assert backup_activity.read_download_activity(current) == record


def test_hard_linked_recovery_is_neither_listed_nor_previewed(sources):
    current, incoming = sources
    directory = recovery_directory(current); directory.mkdir()
    name = 'projmemo-pre-restore-20261022-010000-000001.sqlite3'
    os.link(incoming, directory / name)
    with TestClient(create_app(), follow_redirects=False) as client:
        assert backups.backup_page_data()['recovery_count'] == 0
        assert client.post(f'/settings/backup/files/{name}/preview').status_code == 404


def test_counts_include_all_recovery_points_not_just_the_ten_displayed(sources):
    current, _ = sources
    directory = recovery_directory(current); directory.mkdir()
    for number in range(12):
        create_database_backup(current, directory / f'projmemo-pre-restore-20261022-010000-{number:06d}.sqlite3')
    with TestClient(create_app()):
        page = backups.backup_page_data()
        assert page['recovery_count'] == 12 and len(page['recovery_backups']) == 10


def test_recovery_preview_requires_confirmation_and_keeps_original_snapshot(sources):
    current, incoming = sources
    directory = recovery_directory(current); directory.mkdir()
    snapshot = directory / 'projmemo-pre-restore-20261022-010000-000001.sqlite3'
    create_database_backup(incoming, snapshot)
    original_snapshot = snapshot.read_bytes()
    original_db = database_fingerprint(current)
    app = create_app()
    with TestClient(app, follow_redirects=False) as client:
        response = client.post(f'/settings/backup/files/{snapshot.name}/preview')
        token = token_from(response)
        assert database_fingerprint(current) == original_db and snapshot.read_bytes() == original_snapshot
        assert len(list(directory.glob('*.sqlite3'))) == 1
        assert client.post('/settings/backup/restore/confirm', data={'preview_token': token}).status_code == 400
        assert database_fingerprint(current) == original_db
        assert client.post('/settings/backup/restore/confirm', data={
            'preview_token': token, 'confirmation': 'RESTORE', 'acknowledged': 'yes'}).status_code == 303
        assert snapshot.read_bytes() == original_snapshot
        with sqlite3.connect(current) as connection:
            assert connection.execute('SELECT name FROM projects').fetchone()[0] == 'Incoming fixture'


def test_unlisted_recovery_preview_and_corrupt_snapshot_are_rejected(sources):
    current, _ = sources
    directory = recovery_directory(current); directory.mkdir()
    unknown = directory / 'manual.sqlite3'; create_database_backup(current, unknown)
    invalid = directory / 'projmemo-pre-restore-20261022-010000-000001.sqlite3'; invalid.write_bytes(b'invalid')
    before = database_fingerprint(current)
    with TestClient(create_app(), follow_redirects=False) as client:
        assert client.post('/settings/backup/files/manual.sqlite3/preview').status_code == 404
        assert client.post(f'/settings/backup/files/{invalid.name}/preview').status_code == 400
        assert database_fingerprint(current) == before


@pytest.mark.parametrize('language,hint', [('zh-Hant', '時間以主機本地時區顯示（含 UTC 偏移）。'),
                                          ('en', 'Times use the server’s local time zone (with UTC offsets).')])
@pytest.mark.parametrize('offset,date,clock,legacy_text', [
    (0, '2026-11-27', '16:05:00 +0000', '2026-11-27 15:35:00 +0000'),
    (8, '2026-11-28', '00:05:00 +0800', '2026-11-27 23:35:00 +0800'),
], ids=['utc', 'taipei'])
def test_pages_use_the_same_host_time_without_rewriting_data(sources, tmp_path, monkeypatch,
                                                             language, hint, offset, date, clock, legacy_text):
    current, _ = sources
    zone = timezone(timedelta(hours=offset))
    monkeypatch.setitem(templates.env.filters, 'local_timestamp', partial(local_timestamp, zone=zone))
    monkeypatch.setitem(templates.env.filters, 'local_file_timestamp', partial(local_file_timestamp, zone=zone))
    utc_text = '2026-11-27 16:05:00'
    iso = '2026-11-27T16:05:00+00:00'
    with closing(sqlite3.connect(current)) as connection, connection:
        connection.execute('UPDATE projects SET updated_at=?', (utc_text,))
        connection.executemany('INSERT INTO projects (id,name,updated_at,archived_at,deleted_at) VALUES (?,?,?,?,?)', (
            (2, 'Archived fixture', utc_text, utc_text, ''),
            (3, 'Trashed fixture', utc_text, utc_text, utc_text),
            (4, 'Empty timestamp fixture', '', '', ''),
        ))

    directory = recovery_directory(current)
    directory.mkdir()
    activity = directory / 'download-activity.json'
    activity.write_text(json.dumps({'version': 1, 'generated_at': iso}), encoding='utf-8')
    stamp = int(datetime.fromisoformat(iso).timestamp())
    for order, delta in ((1, 0), (2, 60)):
        snapshot = directory / f'projmemo-pre-restore-20261127-160500-{order:06d}.sqlite3'
        create_database_backup(current, snapshot)
        os.utime(snapshot, (stamp + delta, stamp + delta))

    legacy = legacy_database(tmp_path / 'old.db', version=0, vault=False)
    legacy_iso = '2026-11-28T00:35:00+09:00'
    with closing(sqlite3.connect(legacy)) as connection, connection:
        connection.execute('UPDATE projects SET updated_at=?', (legacy_iso,))
    original = current.read_bytes(), activity.read_bytes(), legacy.read_bytes()
    assert inspect_backup(legacy)['latest_project_update'] == legacy_iso.replace('T', ' ')

    expected = f'<time datetime="{iso}">{date} {clock}</time>'
    with TestClient(create_app(), follow_redirects=False) as client:
        client.post('/settings/language', data={'language': language})
        for collection in ('active', 'archived', 'trash'):
            for view in ('cards', 'list'):
                page = client.get(f'/?collection={collection}&view={view}')
                assert page.status_code == 200 and expected in page.text and hint in page.text
                if collection == 'active':
                    assert page.text.index('Current-only fixture') < page.text.index('Empty timestamp fixture')
                    assert ('No record' if language == 'en' else '無紀錄') in page.text
        for project_id, timestamps in ((2, 1), (3, 2)):
            page = client.get(f'/projects/{project_id}/manage')
            assert page.status_code == 200 and page.text.count(expected) == timestamps and hint in page.text

        page = client.get('/settings/backup')
        assert expected in page.text and hint in page.text
        assert f'<time datetime="{iso}">{date}<small>{clock}</small></time>' in page.text
        assert client.post('/settings/backup/retention', data={
            'mode': 'custom', 'keep_count': '1', 'min_age_days': '0',
        }).status_code == 303
        cleanup = client.post('/settings/backup/cleanup/preview')
        assert cleanup.status_code == 200 and f'{expected} · ' in cleanup.text

        preview = client.post('/settings/backup/preview', files={'backup_file': ('old.db', original[2])})
        token_from(preview)
        legacy_expected = f'<time datetime="{legacy_iso}">{legacy_text}</time>'
        assert f'<td>{expected}</td><td>{legacy_expected}</td>' in preview.text
    assert (current.read_bytes(), activity.read_bytes(), legacy.read_bytes()) == original


def test_restore_comparison_displays_no_record_for_unusable_times(sources):
    current, incoming = sources
    with closing(sqlite3.connect(current)) as connection, connection:
        connection.execute("UPDATE projects SET updated_at=''")
    with closing(sqlite3.connect(incoming)) as connection, connection:
        connection.execute("UPDATE projects SET updated_at='invalid timestamp'")
    with TestClient(create_app(), follow_redirects=False) as client:
        response = client.post('/settings/backup/preview', files={'backup_file': ('fixture.db', incoming.read_bytes())})
        token_from(response)
        assert '<td>無紀錄</td><td>無紀錄</td>' in response.text
        assert 'invalid timestamp' not in response.text
