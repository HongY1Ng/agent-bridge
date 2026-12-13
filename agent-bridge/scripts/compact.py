"""Client-held sync cursor. Only application state affects it; inbox delivery is independent."""
import base64
import hashlib
import json
import re
import time

from coordination import POLL_SECONDS, STALE_SECONDS


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(hashlib.blake2s(encoded, digest_size=9).digest()).decode("ascii")


def delta(scope, cursor, sections):
    # Scope binds the baseline to this format, data home, identity and group.
    previous = cursor.split(".") if cursor else []
    if (len(previous) != len(sections) + 1 or previous[0] != scope or
            any(not re.fullmatch(r"[A-Za-z0-9_-]{12}", part) for part in previous)):
        previous = []
    tags = [scope]
    changed = {}
    for index, (key, value) in enumerate(sections.items(), start=1):
        tag = digest(value)
        tags.append(tag)
        if not previous or tag != previous[index]:
            changed[key] = value
    return ".".join(tags), changed


def team_view(bridge, gid, agent, coord, deadlines):
    group = bridge.group(gid)
    members = bridge.rows("SELECT a.id,a.name,a.harness FROM members m JOIN agents a ON a.id=m.agent_id "
                          "WHERE m.group_id=? ORDER BY a.id", (gid,))
    team = {"group": group["code"], "title": group["title"], "status": group["status"], "phase": coord["phase"],
            "initiator": group["created_by"], "members": members}
    if group["workspace"]:
        team["workspace"] = group["workspace"]
    if coord["mode"] == "project":
        by_id = {r["agent_id"]: r for r in coord["roster"] if r["agent_id"]}
        team["open_roles"] = [r["role"] for r in coord["roster"] if not r["agent_id"]]
        team["team_ready"] = coord["team_ready"]
        for member in members:
            role = by_id.get(member["id"])
            if not role:
                continue
            member.update(role=role["role"], ready=bool(role["ready_at"]), state=role["state"])
            if member["id"] != agent:
                for key in ("summary", "next_action", "stale", "inbox_poll_overdue"):
                    if role[key]:
                        member[key] = role[key]
                deadlines.extend(((role["heartbeat_at"] or 0) + STALE_SECONDS, (role["last_poll_at"] or 0) + POLL_SECONDS))
        if coord["final_report"]:
            team["final_report"] = coord["final_report"]
    return team


def lease_view(bridge, gid, agent, now, deadlines):
    tasks = bridge.rows("SELECT id AS task,owner,expires_at,CASE WHEN owner=? AND expires_at>? THEN lease_token END AS token "
                        "FROM tasks WHERE group_id=? AND state='claimed' ORDER BY id", (agent, now, gid))
    files = bridge.rows("SELECT path,owner,expires_at,CASE WHEN owner=? THEN token END AS token "
                        "FROM locks WHERE group_id=? AND expires_at>? ORDER BY path", (agent, gid, now))
    for row in tasks + files:
        expiry = row["expires_at"]
        deadlines.append(expiry)
        if not row["token"]:
            del row["token"]
        if expiry <= now:
            row["expired"] = True
        elif row["owner"] == agent:
            deadlines.append(expiry - 120)
            if now >= expiry - 120:
                row["renew_soon"] = True
    return {"tasks": tasks, "files": files}


def snapshot(bridge, gid, agent, scope, cursor, limit, now):
    deadlines = []
    coord = bridge.coordination(gid, agent, include_intake=False, now=now)
    brief = {"revision": coord["brief_revision"], "fields": coord["brief"], "missing": coord["missing_requirements"]} if "brief" in coord else None
    requests = bridge.related_requests(agent, gid, include_text=False, now=now)
    for request in requests:
        del request["group_id"]
        if request["state"] == "pending":
            deadlines.append(request["due_at"])
    sections = {
        "team": team_view(bridge, gid, agent, coord, deadlines),
        "brief": brief,
        "tasks": bridge.rows("SELECT id,title,detail,state,owner,result FROM tasks WHERE group_id=? ORDER BY id", (gid,)),
        "leases": lease_view(bridge, gid, agent, now, deadlines),
        "requests": requests,
        "checkpoint": bridge.one("SELECT state,summary,next_action FROM member_runtime WHERE group_id=? AND agent_id=?", (gid, agent)),
    }
    new_cursor, changed = delta(scope, cursor, sections)
    messages = bridge.rows("SELECT m.id,m.sender,m.recipient,m.kind,m.text,m.reply_to,m.created_at "
                           "FROM deliveries d JOIN messages m ON m.id=d.message_id WHERE d.agent_id=? AND "
                           "d.acked_at IS NULL AND m.group_id=? ORDER BY m.id LIMIT ?", (agent, gid, limit + 1))
    gate = bridge.end_check(agent, gid)
    response = {"cursor": new_cursor, "messages": messages[:limit], "can_end_turn": gate["can_end_turn"]}
    for flag in ("yield_only", "project_complete"):
        if gate[flag]:
            response[flag] = True
    if changed:
        response["changes"] = changed
    if len(messages) > limit:
        response["more_messages"] = True
    next_event = min((d for d in deadlines if d > now), default=float("inf"))
    return response, coord.get("brief_revision", 0), next_event


def compact_sync(bridge, agent, group, cursor, wait, limit, ack_ids):
    gid = bridge.group(group, agent)["id"]
    with bridge.tx():
        bridge.ensure_runtime(gid, agent)
        acked = bridge.ack_deliveries(agent, ack_ids, gid) if ack_ids else []
        bridge.db.execute("UPDATE member_runtime SET last_poll_at=? WHERE group_id=? AND agent_id=?", (time.time(), gid, agent))
    scope = digest(["compact/1", str(bridge.home), gid, agent])
    deadline = time.monotonic() + wait
    while True:
        if bridge.cancel.is_set():
            bridge.fail("cancelled", "Sync wait cancelled. Any explicitly supplied ack_ids can be retried safely.")
        # Observe the generation before reading, so a commit racing the snapshot cannot be missed.
        generation = bridge.db.execute("PRAGMA data_version").fetchone()[0]
        with bridge.db:
            bridge.db.execute("BEGIN")
            result, revision, next_event = snapshot(bridge, gid, agent, scope, cursor, limit, time.time())
        if result.get("changes") or result["messages"]:
            break
        if time.monotonic() >= deadline:
            if wait:
                result["timed_out"] = True
            break
        # Idle polling performs one cheap SQLite check. No read or write transaction is held during the wait.
        while generation == bridge.db.execute("PRAGMA data_version").fetchone()[0]:
            remaining = min(deadline - time.monotonic(), next_event - time.time())
            if remaining <= 0:
                break
            if bridge.cancel.wait(min(0.35, remaining)):
                bridge.fail("cancelled", "Sync wait cancelled. Any explicitly supplied ack_ids can be retried safely.")
    now = time.time()
    bridge.db.execute("UPDATE member_runtime SET last_poll_at=?,heartbeat_at=?,seen_revision=MAX(seen_revision,?) "
                      "WHERE group_id=? AND agent_id=?", (now, now, revision, gid, agent))
    if acked:
        result["acked"] = acked
    return result
