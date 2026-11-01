import os
import threading

import psutil
from fastapi import APIRouter, Depends, HTTPException, Request
from pymongo.database import Database

import blockchain
import demo_data
import routes_auth
from deps import get_db
from settings import lan_ip, settings

router = APIRouter()

# The Next.js web portal; the API (with the blockchain inside it) stops itself last.
SERVICE_PORTS = {3000}
LOCAL_ADDRESSES = ("127.0.0.1", "::1")


def listening_processes(ports):
    procs = []
    for proc in psutil.process_iter():
        try:
            conns = proc.net_connections(kind="inet")
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            continue
        if any(c.status == psutil.CONN_LISTEN and c.laddr.port in ports for c in conns):
            procs.append(proc)
    return procs


def kill_tree(proc):
    for child in proc.children(recursive=True):
        child.kill()
    proc.kill()


def from_this_machine(request: Request):
    """This machine: loopback, or its own LAN address (the portal opened through the URL printed for phones)."""
    if request.client is None or request.client.host not in (*LOCAL_ADDRESSES, lan_ip()):
        raise HTTPException(status_code=403, detail="Only allowed from this machine.")


@router.post("/shutdown", dependencies=[Depends(from_this_machine)])
def shutdown_all():
    """Kill switch: stops the web portal and this API (Windows and macOS). Only from this machine."""
    stopped = []
    for proc in listening_processes(SERVICE_PORTS):
        try:
            name = proc.name()
            kill_tree(proc)
            stopped.append({"pid": proc.pid, "name": name})
        except psutil.NoSuchProcess:
            continue

    # Exit after the response has been sent
    threading.Timer(0.5, os._exit, args=(0,)).start()
    return {"success": True, "stopped": stopped, "api": "stopping"}


@router.post("/reset", dependencies=[Depends(from_this_machine)])
def reset_demo(db: Database = Depends(get_db)):
    """
    Reset button: deletes everything created since setup (issued certificates, verifications, new accounts) and
    restores the seeded data on the database and the blockchain. Only from this machine.
    """
    if not settings.demo_data_enabled:
        raise HTTPException(status_code=403, detail="Demo reset is disabled.")
    seeded = demo_data.certificates()
    not_seeded = {
        # anything that is not exactly a seeded record, e.g. a second record that reuses a seeded certificate's ID
        "certificates": {"$or": [{"cert_id": {"$nin": [c["cert_id"] for c in seeded]}}, {"cert_hash": {"$nin": [c["cert_hash"] for c in seeded]}}]},
        "institutions": {"_id": {"$nin": [i["_id"] for i in demo_data.institutions()]}},
        "verification_logs": {"seeded": {"$ne": True}},
        "third_party_verifications": {},
        "government_documents": {},
        "ocr_extraction_logs": {},
        "users": {"email": {"$nin": [account["email"] for account in routes_auth.DEMO_ACCOUNTS]}},
    }
    removed = {name: db[name].delete_many(query).deleted_count for name, query in not_seeded.items()}
    # Replaced in place, so a demo profile signed in on the portal keeps its id and stays signed in
    for account in routes_auth.DEMO_ACCOUNTS:
        db.users.replace_one({"email": account["email"]}, routes_auth.new_user(account), upsert=True)
    blockchain.reset_chain()
    demo_data.seed_database(db)
    return {"success": True, "removed": removed, "blockchain": blockchain.chain_status()}
