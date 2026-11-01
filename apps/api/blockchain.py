"""
The certificate registry's blockchain: an Ethereum chain (py-evm, through eth-tester) running inside the API
process, with the CertificateRegistry contract (contracts/CertificateRegistry.sol, compiled into
contracts/CertificateRegistry.json). Only hashes go on-chain.

The chain is kept on disk in settings.chain_dir: every write py-evm makes is appended to chain.db, and the next
start reads it back, so blocks, transactions and the contract carry over from run to run. Nothing on the chain is
recreated from the database: a certificate is anchored once, when it is issued or verified. The Reset button
deletes the chain (reset_chain) and the demo seed anchors the seeded certificates on the new one.

A first-party certificate is anchored as record_hash(record): the SHA-256 of the fields it was issued with. A
verification recomputes it from the registry record, so a record changed afterwards no longer matches the chain.
"""
import atexit
import hashlib
import json
import logging
import os
import struct
import threading
from functools import lru_cache
from pathlib import Path

import psutil
from eth.db.atomic import AtomicDB
from eth.db.backends.base import BaseDB
from eth_tester import EthereumTester, PyEVMBackend
from eth_tester.backends.pyevm.main import generate_genesis_state_for_keys, get_default_genesis_params
from web3 import EthereumTesterProvider, Web3
from web3.utils import get_create_address

from settings import ROOT, settings

COMPILED = Path(__file__).parent / "contracts" / "CertificateRegistry.json"
NO_WALLET = "0x0000000000000000000000000000000000000000"
# The fields a first-party certificate is issued with: its anchored hash covers exactly these
ISSUED_FIELDS = ("cert_id", "university_id", "student_name", "student_id", "course_name", "grade", "issue_date", "certificate_type")

log = logging.getLogger("uvicorn.error")
_w3 = None
_contract = None
_store = None  # the API chain's ChainFile, closed by reset_chain
# eth-tester is not thread-safe and the API serves requests from a thread pool: one chain call at a time
_lock = threading.RLock()


class ChainFile(BaseDB):
    """
    py-evm's key-value store, held in memory and appended to a file as it is written, one record per write
    (set or delete, key length, value length, key, value). Opening the file replays it; a record cut short by a
    crash is dropped.
    """
    RECORD = struct.Struct(">BII")

    def __init__(self, path: Path):
        self.kv = {}
        data = path.read_bytes() if path.exists() else b""
        pos = 0
        while pos + self.RECORD.size <= len(data):
            is_set, key_length, value_length = self.RECORD.unpack_from(data, pos)
            key_start = pos + self.RECORD.size
            end = key_start + key_length + value_length
            if end > len(data):
                break
            key = data[key_start:key_start + key_length]
            if is_set:
                self.kv[key] = data[key_start + key_length:end]
            else:
                self.kv.pop(key, None)
            pos = end
        self.file = path.open("ab")
        self.file.truncate(pos)

    def _append(self, is_set: int, key: bytes, value: bytes = b"") -> None:
        self.file.write(self.RECORD.pack(is_set, len(key), len(value)) + key + value)
        self.file.flush()

    def __getitem__(self, key: bytes) -> bytes:
        return self.kv[key]

    def __setitem__(self, key: bytes, value: bytes) -> None:
        self.kv[key] = value
        self._append(1, key, value)

    def __delitem__(self, key: bytes) -> None:
        del self.kv[key]
        self._append(0, key)

    def _exists(self, key: bytes) -> bool:
        return key in self.kv


def hold_lock(directory: Path) -> None:
    """One process writes the chain at a time: the API, or the seed script before the API starts."""
    lock = directory / "lock"
    owner = int(lock.read_text() or 0) if lock.exists() else 0
    if owner and owner != os.getpid() and psutil.pid_exists(owner):
        raise RuntimeError(f"The blockchain in {directory} is in use by process {owner}: stop it first "
                           f"(or delete {lock} if no ARTPortal process is running).")
    lock.write_text(str(os.getpid()))
    atexit.register(lock.unlink, missing_ok=True)


def open_store(directory: Path) -> ChainFile:
    """The chain's file in the directory (chain.db), for this process alone."""
    directory.mkdir(parents=True, exist_ok=True)
    hold_lock(directory)
    return ChainFile(directory / "chain.db")


def open_chain(directory: Path) -> Web3:
    """The chain stored in the directory, read back from disk, or a new chain (genesis block) the first time."""
    return chain_on(open_store(directory))


def chain_on(store: ChainFile) -> Web3:
    """The chain kept in the store, or a new chain (genesis block) when the store is empty."""
    backend = PyEVMBackend()  # the default accounts and chain class, on an in-memory genesis replaced below
    chain_class, db = type(backend.chain), AtomicDB(store)
    if store.kv:
        backend.chain = chain_class(db)
    else:
        backend.chain = chain_class.from_genesis(db, get_default_genesis_params(),
                                                 generate_genesis_state_for_keys(backend.account_keys))
    w3 = Web3(EthereumTesterProvider(EthereumTester(backend)))
    w3.eth.default_account = w3.eth.accounts[0]
    return w3


def web3() -> Web3:
    """The API's chain, opened on first use."""
    global _w3, _store
    with _lock:
        if _w3 is None:
            _store = open_store(settings.chain_dir)
            _w3 = chain_on(_store)
        return _w3


def reset_chain() -> None:
    """
    Deletes the API's chain; the next call starts a new one (genesis block, then the contract deployed again).
    The file is closed first: Windows cannot delete an open file.
    """
    global _w3, _contract, _store
    with _lock:
        if _store is not None:
            _store.file.close()
        _w3 = _contract = _store = None
        (settings.chain_dir / "chain.db").unlink(missing_ok=True)


@lru_cache
def _compiled() -> dict:
    return json.loads(COMPILED.read_text(encoding="utf-8"))


def ensure_contract():
    """The CertificateRegistry contract: the chain's first transaction deploys it, every later start finds it there."""
    global _contract
    with _lock:
        if _contract is None:
            w3, compiled = web3(), _compiled()
            address = get_create_address(w3.eth.default_account, 0)
            if not w3.eth.get_code(address):
                tx_hash = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"]).constructor().transact()
                address = w3.eth.get_transaction_receipt(tx_hash)["contractAddress"]
            _contract = w3.eth.contract(address=address, abi=compiled["abi"])
        return _contract


def _transact(function_name, *args):
    """Sends a contract transaction, mined at once, and returns its hash."""
    with _lock:
        tx_hash = ensure_contract().functions[function_name](*args).transact()
        block = web3().eth.get_transaction_receipt(tx_hash)["blockNumber"]
    log.info("Blockchain: %s in block %s, tx %s", function_name, block, Web3.to_hex(tx_hash))
    return Web3.to_hex(tx_hash)


def record_hash(record: dict) -> str:
    """The hash a first-party record is anchored under: SHA-256 of its issued fields."""
    issued = {field: record.get(field) for field in ISSUED_FIELDS}
    # Preserve existing anchors; new custom documents also bind the original file.
    if record.get("issued_document_hash"):
        issued["issued_document_hash"] = record["issued_document_hash"]
    return "0x" + hashlib.sha256(json.dumps(issued, sort_keys=True).encode("utf-8")).hexdigest()


def issue_first_party(cert_hash_hex, student_wallet, ipfs_cid=""):
    return _transact(
        "issueCertificate",
        Web3.to_bytes(hexstr=cert_hash_hex),
        Web3.to_checksum_address(student_wallet or NO_WALLET),
        ipfs_cid,
    )


def log_third_party(cert_hash_hex, student_wallet, platform, ipfs_cid, verdict):
    return _transact(
        "logThirdPartyCertificate",
        Web3.to_bytes(hexstr=cert_hash_hex),
        Web3.to_checksum_address(student_wallet or NO_WALLET),
        platform,
        ipfs_cid,
        verdict,
    )


def revoke_certificate(cert_hash_hex, reason=None):
    # The reason stays in the database record; the contract only marks the hash revoked
    return _transact("revokeCertificate", Web3.to_bytes(hexstr=cert_hash_hex))


def verify_cert(cert_hash_hex):
    """(exists, is_revoked, verdict, cert_type, platform, issued_at) of a hash."""
    with _lock:
        return ensure_contract().functions.verifyCertificate(Web3.to_bytes(hexstr=cert_hash_hex)).call()


def chain_status() -> str:
    """One line on the chain for the startup log."""
    address, directory = ensure_contract().address, settings.chain_dir
    where = directory.relative_to(ROOT).as_posix() if directory.is_relative_to(ROOT) else directory.name
    return f"{web3().eth.block_number + 1} blocks in {where}, CertificateRegistry at {address[:6]}...{address[-4:]}"
