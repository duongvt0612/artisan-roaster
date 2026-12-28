"""Unit tests for erp.profiles: the standard profile of (output item, roaster) from the ERP (HTTP is mocked, files go to a temporary directory)."""

import hashlib
import os
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest

from erp import config, profiles, roasters

PID = 'bbbbbbbb-bbbb-bbbb-bbbb-000000000001'
CONTENT = b"{'mode': 'C', 'title': 'R-ACD'}"
SHA = hashlib.sha256(CONTENT).hexdigest()


def _json(status:int, data:Any = None, *, errors:list[str]|None = None) -> Mock:
    r = Mock(status_code=status, content=b'')
    r.json.return_value = {'success': status < 300, 'errors': errors or [], 'errorMessages': ['x'] if errors else [], 'data': data}
    return r


def _file(content:bytes = CONTENT) -> Mock:
    r = Mock(status_code=200, content=content)
    r.json.side_effect = ValueError('no json')
    return r


def _ready(**kw:Any) -> dict[str, Any]:
    return {'status': 'ready', 'profileId': PID, 'version': 2, 'fileName': 'R-ACD.alog', 'fileSha256': SHA, **kw}


@pytest.fixture
def sess() -> Any:
    with patch.object(roasters, 'session') as s:
        yield s


def _urls(sess:Any) -> list[str]:
    return [c.args[1].removeprefix(config.get_artisan_url()) for c in sess.authed_request.call_args_list]


class TestFetch:
    def test_ready_downloads_verifies_and_stores(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(200, _ready()), _file()]
        p = profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path / 'new'))
        assert (p.status, p.version) == (profiles.READY, 2)
        assert Path(p.path).name == f'{PID}.alog' and Path(p.path).read_bytes() == CONTENT
        assert _urls(sess) == ['/roasters/eq1/profile-standard', f'/profile-standards/{PID}/file']
        assert sess.authed_request.call_args_list[0].kwargs['params'] == {'inventoryId': 'inv1'}

    def test_second_fetch_uses_the_stored_file(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(200, _ready()), _file(), _json(200, _ready())]
        first = profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))
        assert profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path)) == first
        assert sum(u.endswith('/file') for u in _urls(sess)) == 1 and len(_urls(sess)) == 3

    def test_damaged_file_on_disk_is_downloaded_again(self, sess:Any, tmp_path:Path) -> None:
        (tmp_path / f'{PID}.alog').write_bytes(CONTENT[:5])
        sess.authed_request.side_effect = [_json(200, _ready()), _file()]
        p = profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))
        assert Path(p.path).read_bytes() == CONTENT

    def test_wrong_sha256_is_an_error_and_leaves_no_file(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(200, _ready()), _file(CONTENT[:-3])]
        with pytest.raises(roasters.RoasterUnavailable) as exc:
            profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))
        assert exc.value.kind == 'server'
        assert os.listdir(tmp_path) == []

    @pytest.mark.parametrize(('data', 'status', 'version'), [
        ({'status': 'no_file', 'profileId': PID, 'version': 3}, profiles.NO_FILE, 3),
        ({'status': 'not_configured'}, profiles.NOT_CONFIGURED, 0),
    ])
    def test_no_file_and_not_configured(self, sess:Any, tmp_path:Path, data:dict[str, Any], status:str, version:int) -> None:
        sess.authed_request.side_effect = [_json(200, data)]
        p = profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))
        assert (p.status, p.version, p.path) == (status, version, '')

    def test_route_unknown_to_an_old_erp_is_unsupported(self, sess:Any, tmp_path:Path) -> None:
        plain = Mock(status_code=404)
        plain.json.side_effect = ValueError('no json')
        for reply in (_json(404, errors=['Not Found']), plain):
            sess.authed_request.side_effect = [reply]
            assert profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path)).status == profiles.UNSUPPORTED

    def test_unknown_item_or_roaster_is_an_error(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(404, errors=['PROFILE_TARGET_NOT_FOUND'])]
        with pytest.raises(roasters.RoasterNotFound):
            profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))

    def test_a_file_that_is_gone_is_an_error_not_an_old_erp(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(200, _ready()), _json(404, errors=['Not Found'])]
        with pytest.raises(roasters.RoasterNotFound):
            profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))

    def test_command_without_inventory_id_is_unsupported(self, sess:Any) -> None:
        assert profiles.fetch('eq1', '').status == profiles.UNSUPPORTED
        sess.authed_request.assert_not_called()

    @pytest.mark.parametrize('data', [_ready(profileId='../x'), _ready(profileId=None), _ready(fileSha256=None), {'status': 'other'}, [], None])
    def test_a_malformed_reply_is_a_server_error(self, sess:Any, tmp_path:Path, data:Any) -> None:
        sess.authed_request.side_effect = [_json(200, data)]
        with pytest.raises(roasters.RoasterUnavailable):
            profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path / 'd'))
        assert os.listdir(tmp_path) == []

    def test_a_full_disk_is_reported_as_an_erp_error(self, sess:Any, tmp_path:Path) -> None:
        sess.authed_request.side_effect = [_json(200, _ready()), _file()]
        with patch.object(profiles.os, 'replace', side_effect=OSError('disk full')), pytest.raises(roasters.RoasterError):
            profiles.fetch('eq1', 'inv1', directory_path=str(tmp_path))
        assert os.listdir(tmp_path) == []


class TestDirectory:
    def test_is_ours(self, tmp_path:Path) -> None:
        with patch.object(profiles, '_data_directory', return_value=str(tmp_path)):
            assert profiles.directory() == str(tmp_path / 'erp_profiles' / 'production')
            assert profiles.is_ours(os.path.join(profiles.directory(), f'{PID}.alog'))
            assert profiles.is_ours(str(tmp_path / 'erp_profiles' / 'staging' / 'a.alog'))
            for other in ('', str(tmp_path / 'mine.alog'), str(tmp_path / 'erp_profiles_old' / 'a.alog')):
                assert not profiles.is_ours(other)
