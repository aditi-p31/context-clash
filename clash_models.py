"""Explicit downloads and offline integrity checks for the four local model files."""

import hashlib
import os
import secrets
import stat
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class _Asset(NamedTuple):
    name: str
    url: str
    size: int
    sha256: str


_NLI = ("https://huggingface.co/cross-encoder/nli-deberta-v3-small/resolve/"
        "fa2804872c3b4bd748f38c0185cc85775361e735/")
_ENCODER = ("https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/"
            "1110a243fdf4706b3f48f1d95db1a4f5529b4d41/")
_WEIGHTS = "onnx/model_qint8_arm64.onnx"
_ASSETS = (
    _Asset("model.onnx", _NLI + _WEIGHTS, 172503006,
           "a1da6815c8da542d16381c7d84892d409b4b6604d655bb3054ecb15dd8714e6e"),
    _Asset("tokenizer.json", _NLI + "tokenizer.json", 8656624,
           "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964"),
    _Asset("encoder.onnx", _ENCODER + _WEIGHTS, 23026053,
           "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474"),
    _Asset("encoder.json", _ENCODER + "tokenizer.json", 466247,
           "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"),
)


class _PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        host = url.hostname or ""
        if (url.scheme != "https" or url.username is not None or url.port not in (None, 443)
                or not (host == "huggingface.co" or host.endswith((".huggingface.co", ".hf.co")))):
            raise ValueError("Unexpected download address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _matches(source, asset, destination=None):
    digest = hashlib.sha256()
    remaining = asset.size
    while remaining:
        block = source.read(min(1024 * 1024, remaining))
        if not block or len(block) > remaining:
            return False
        digest.update(block)
        if destination is not None:
            destination.write(block)
        remaining -= len(block)
    return not source.read(1) and digest.hexdigest() == asset.sha256


def _present(folder, asset):
    try:
        info = os.stat(asset.name, dir_fd=folder, follow_symlinks=False)
    except FileNotFoundError:
        return False
    if stat.S_ISREG(info.st_mode) and info.st_size == asset.size:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(asset.name, flags, dir_fd=folder), "rb") as source:
            if stat.S_ISREG(os.fstat(source.fileno()).st_mode) and _matches(source, asset):
                return True
    raise ValueError(f"{asset.name} failed verification. Move it aside before running setup.")


def _download(folder, asset):
    # A private opener avoids ambient proxy credentials and global auth handlers.
    opener = build_opener(ProxyHandler({}), _PublicRedirect())
    temporary = "." + secrets.token_hex(16) + ".part"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=folder)
    try:
        with os.fdopen(fd, "wb") as target, opener.open(asset.url, timeout=30) as response:
            if not _matches(response, asset, target):
                raise ValueError("Invalid download.")
        # A hard link publishes a complete file and fails if the name is taken.
        os.link(temporary, asset.name, src_dir_fd=folder, dst_dir_fd=folder,
                follow_symlinks=False)
    finally:
        os.unlink(temporary, dir_fd=folder)


def _check(directory, install):
    if os.name != "posix":
        raise ValueError("Semantic model storage requires macOS or Linux. The standard checker can run without it.")
    try:
        if install:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise ValueError("Could not open the model folder. Check the folder or run setup.") from None
    try:
        missing = [asset for asset in _ASSETS if not _present(folder, asset)]
        if missing and not install:
            raise ValueError(f"{missing[0].name} is missing. Run model setup first.")
        for asset in missing:
            try:
                _download(folder, asset)
            except Exception:  # noqa: BLE001 - signed redirect URLs must never be logged
                # HTTP errors may contain signed redirect URLs or local paths.
                raise ValueError(f"Could not download and verify {asset.name}. Try setup again.") from None
    except OSError:
        raise ValueError("Could not read the model files. Check the folder permissions.") from None
    finally:
        os.close(folder)


def verify_models(directory: Path) -> None:
    """Check file type, size and SHA-256 locally without writing or using the network."""
    _check(directory, install=False)


def install_models(directory: Path) -> None:
    """Download missing files only, leaving existing files untouched."""
    _check(directory, install=True)
