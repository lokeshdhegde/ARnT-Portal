"""The API's blockchain (blockchain.py): anchoring, revocation, and the chain kept on disk between runs. No database."""
import os
import secrets
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "apps", "api")))
os.environ.setdefault("CHAIN_DIR", tempfile.mkdtemp(prefix="artportal-test-chain-"))  # tests never touch the app's own chain

from web3 import Web3

import blockchain


def new_hash():
    return "0x" + secrets.token_hex(32)


class TestChain(unittest.TestCase):
    def test_issue_then_revoke(self):
        cert_hash = new_hash()
        self.assertFalse(blockchain.verify_cert(cert_hash)[0])
        tx_hash = blockchain.issue_first_party(cert_hash, None, "ipfs://artportal/test")
        self.assertRegex(tx_hash, r"^0x[0-9a-f]{64}$")
        self.assertEqual(tuple(blockchain.verify_cert(cert_hash)[:2]), (True, False))
        blockchain.revoke_certificate(cert_hash)
        self.assertEqual(tuple(blockchain.verify_cert(cert_hash)[:2]), (True, True))

    def test_the_contract_holds_each_hash_once(self):
        cert_hash = new_hash()
        blockchain.log_third_party(cert_hash, None, "coursera", "", 1)
        with self.assertRaises(Exception):
            blockchain.log_third_party(cert_hash, None, "coursera", "", 1)

    def test_the_chain_is_kept_on_disk(self):
        directory = Path(tempfile.mkdtemp(prefix="artportal-test-chain-"))
        compiled = blockchain._compiled()
        first_run = blockchain.open_chain(directory)
        deploy = first_run.eth.contract(abi=compiled["abi"], bytecode=compiled["bytecode"]).constructor().transact()
        address = first_run.eth.get_transaction_receipt(deploy)["contractAddress"]
        cert_hash = new_hash()
        issue = first_run.eth.contract(address=address, abi=compiled["abi"]).functions.issueCertificate(
            Web3.to_bytes(hexstr=cert_hash), blockchain.NO_WALLET, "ipfs://artportal/test").transact()

        next_run = blockchain.open_chain(directory)  # what the next start does: read the blocks back from disk
        self.assertEqual(next_run.eth.block_number, first_run.eth.block_number)
        self.assertEqual(next_run.eth.get_transaction_receipt(issue)["blockNumber"], first_run.eth.block_number)
        registry = next_run.eth.contract(address=address, abi=compiled["abi"])
        self.assertTrue(registry.functions.verifyCertificate(Web3.to_bytes(hexstr=cert_hash)).call()[0])

    def test_one_process_holds_the_chain(self):
        directory = Path(tempfile.mkdtemp(prefix="artportal-test-chain-"))
        (directory / "lock").write_text(str(os.getppid()))  # a live process other than this one
        with self.assertRaises(RuntimeError):
            blockchain.open_chain(directory)


if __name__ == "__main__":
    unittest.main()
