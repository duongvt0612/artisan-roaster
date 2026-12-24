#!/usr/bin/python
#
# profiles.py
#
# ABOUT
# The standard roast profile the ERP keeps for (roasted item, roaster): looked up when a command is chosen at START, downloaded and
# checked, and stored on this computer so that Artisan can show it as the background. No Qt; the calls block, run them in a thread.
# A stored file is never deleted: the .alog of a roast refers to its background by path.

# LICENSE
# This program or module is free software: you can redistribute it and/or
# modify it under the terms of the GNU General Public License as published
# by the Free Software Foundation, either version 2 of the License, or
# version 3 of the License, or (at your option) any later version. It is
# provided for educational purposes and is distributed in the hope that
# it will be useful, but WITHOUT ANY WARRANTY; without even the implied
# warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See
# the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import hashlib
import logging
import os
import uuid
from dataclasses import dataclass
from typing import Any, Final

from erp import config, roasters

_log: Final[logging.Logger] = logging.getLogger(__name__)

DIR_NAME: Final[str] = 'erp_profiles'

READY: Final[str] = 'ready'                    # there is a profile and its file is on this computer
NO_FILE: Final[str] = 'no_file'                # the standard was typed in: numbers only, no curve
NOT_CONFIGURED: Final[str] = 'not_configured'  # no profile for this item on this roaster
UNSUPPORTED: Final[str] = 'unsupported'        # the ERP is older than this feature

# errors[0] of a 404 that means "no such item / roaster"; any other 404 of the lookup means that the ERP does not know the route
_TARGET_NOT_FOUND: Final[str] = 'PROFILE_TARGET_NOT_FOUND'


@dataclass(frozen=True)
class StandardProfile:
    status:str
    version:int = 0
    path:str = ''  # READY only: the verified .alog on this computer


def _data_directory() -> str:
    base:str|None = None
    try:
        from artisanlib.util import getDataDirectory # pylint: disable=import-outside-toplevel
        base = getDataDirectory()
    except Exception as e: # pylint: disable=broad-except
        _log.info('no data directory: %s', type(e).__name__)
    return base or os.path.join(os.path.expanduser('~'), '.lvg-artisan')


def directory() -> str:
    """<Artisan's local data directory>/erp_profiles/<environment>"""
    return os.path.join(_data_directory(), DIR_NAME, config.environment())


def is_ours(path:str) -> bool:
    """True if `path` is a file this module stored, for whichever ERP and in whichever run of Artisan."""
    if not path:
        return False
    root = os.path.normcase(os.path.abspath(os.path.join(_data_directory(), DIR_NAME)))
    return os.path.normcase(os.path.abspath(path)).startswith(root + os.sep)


def _bad_reply() -> roasters.RoasterError:
    return roasters.RoasterUnavailable('server', 'Phản hồi của ERP không đúng định dạng')


def _has_sha256(path:str, sha256:str) -> bool:
    try:
        with open(path, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest() == sha256
    except OSError:
        return False


def _store(path:str, content:bytes) -> None:
    """Written under a temporary name and renamed: a crash never leaves half a profile under the real name."""
    tmp = f'{path}.{uuid.uuid4().hex[:8]}.tmp'
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, 'wb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise roasters.RoasterError(f'Không lưu được profile trên máy này: {e}') from e


def _file(data:dict[str, Any], directory_path:str) -> str:
    """The path of the verified file of a READY reply, downloaded if it is not here yet (a version of a profile never changes)."""
    try:
        profile_id = str(uuid.UUID(data['profileId']))  # it becomes a file name: nothing but a UUID will do
        sha256 = data['fileSha256'].lower()
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise _bad_reply() from e
    path = os.path.join(directory_path, f'{profile_id}.alog')
    if _has_sha256(path, sha256):
        return path
    content = roasters.download(f'{config.get_artisan_url()}/profile-standards/{profile_id}/file')
    if hashlib.sha256(content).hexdigest() != sha256:
        raise roasters.RoasterUnavailable('server', 'File profile tải về không nguyên vẹn')
    _store(path, content)
    return path


def fetch(roaster_id:str, inventory_id:str, *, directory_path:str|None = None) -> StandardProfile:
    """The current standard profile of the item on the roaster. The ERP is asked every time, the file is downloaded once per version.

    Raises a RoasterError if the ERP could not be asked or the file could not be had: that is not the same as having no profile."""
    if not inventory_id:
        return StandardProfile(UNSUPPORTED)
    try:
        data = roasters.request('GET', f'{config.get_artisan_url()}/roasters/{roaster_id}/profile-standard', params={'inventoryId': inventory_id})
    except roasters.RoasterNotFound as e:
        if e.code == _TARGET_NOT_FOUND:
            raise
        return StandardProfile(UNSUPPORTED)
    if not isinstance(data, dict):
        raise _bad_reply()
    status = data.get('status')
    if status == NOT_CONFIGURED:
        return StandardProfile(NOT_CONFIGURED)
    try:
        version = int(data.get('version') or 0)
    except (TypeError, ValueError) as e:
        raise _bad_reply() from e
    if status == NO_FILE:
        return StandardProfile(NO_FILE, version)
    if status != READY:
        raise _bad_reply()
    return StandardProfile(READY, version, _file(data, directory_path if directory_path is not None else directory()))
