"""
Push-to-talk (walkie-talkie) over WebSocket.

Officers are grouped into a channel by their org **area** (else their supervisor
unit, else a shared command net) so a supervisor and their field officers share
one radio net. Transport: while a talker holds the button they stream raw 16 kHz
PCM frames; the server relays them live to the rest of the net. A per-channel
floor lock enforces one-talker-at-a-time, like a real walkie-talkie.

Each officer may have MULTIPLE live connections at once (the in-app WebView and
the native background service both connect as the same officer) — so members are
keyed by a unique connection id, while the roster and the floor are keyed by
officer id. Control-room "monitors" hear every net and can dispatch to any.
"""
import json
import time

import org

# channel_id -> { conn_id -> {"ws","pid","name","rank","role"} }
_channels: dict = {}
# channel_id -> {"officer_id","name","ts"} | None  (who currently holds the floor)
_floor: dict = {}
# monitor_id -> {"ws","talk_channel"}  (control-room listeners)
_monitors: dict = {}
_counter = [0]

# A held floor older than this is considered abandoned (client crashed mid-talk).
FLOOR_TIMEOUT = 30.0


def channel_for(pid: str):
    """
    Return (channel_id, human_name) — the net an officer belongs to.
    Grouping = "same area OR same supervisor", so a supervisor and their field
    officers always share one channel.
    """
    o = org.get(pid)
    if not o:
        return None, None
    aid = o.get("area_id")
    if aid:
        return f"area:{aid}", (org.area_name(aid) or aid)
    role = o.get("role")
    sup = o.get("supervisor_id")
    if role == "field_officer" and sup:
        so = org.get(sup)
        return f"sup:{sup}", f"{(so.get('name') if so else sup)}'s Unit"
    if role == "area_supervisor":
        return f"sup:{pid}", f"{o.get('name', pid)}'s Unit"
    return "command", "Command Net"


def channel_name(cid: str):
    if cid == "command":
        return "Command Net"
    if cid.startswith("area:"):
        aid = cid[5:]
        return org.area_name(aid) or aid
    if cid.startswith("sup:"):
        sid = cid[4:]
        so = org.get(sid)
        return f"{(so.get('name') if so else sid)}'s Unit"
    return cid


def _roster(channel_id: str):
    """One entry per officer (dedupe across that officer's connections)."""
    seen = {}
    for conn in _channels.get(channel_id, {}).values():
        seen[conn["pid"]] = {"officer_id": conn["pid"], "name": conn["name"],
                             "rank": conn.get("rank", ""), "role": conn.get("role", "")}
    return list(seen.values())


def _name_of(channel_id: str, pid: str):
    for conn in _channels.get(channel_id, {}).values():
        if conn["pid"] == pid:
            return conn["name"]
    return pid


def all_channels_info():
    out = []
    for cid, mem in _channels.items():
        f = _current_floor(cid)
        out.append({"channel": cid, "name": channel_name(cid), "members": len(_roster(cid)),
                    "roster": _roster(cid), "talking": (f.get("name") if f else None)})
    return out


def _current_floor(channel_id: str):
    f = _floor.get(channel_id)
    if f and (time.time() - f.get("ts", 0)) > FLOOR_TIMEOUT:
        _floor[channel_id] = None
        return None
    return f


async def _send(ws, obj):
    try:
        await ws.send_text(json.dumps(obj))
    except Exception:
        pass


async def broadcast(channel_id: str, obj: dict, exclude_conn: str = None, exclude_pid: str = None):
    for cid_key, conn in list(_channels.get(channel_id, {}).items()):
        if cid_key == exclude_conn or (exclude_pid and conn["pid"] == exclude_pid):
            continue
        await _send(conn["ws"], obj)


async def _to_monitors(obj: dict = None, data: bytes = None, exclude: str = None):
    for mid, c in list(_monitors.items()):
        if mid == exclude:
            continue
        if data is not None:
            try:
                await c["ws"].send_bytes(data)
            except Exception:
                pass
        if obj is not None:
            await _send(c["ws"], obj)


async def _notify_monitor_channels():
    await _to_monitors({"type": "mon_channels", "channels": all_channels_info()})


# ---- officer connections ----------------------------------------------------

async def connect(ws, pid: str):
    """Register an already-accepted WebSocket. Returns (channel_id, conn_id) or (None, None)."""
    o = org.get(pid)
    if not o:
        await _send(ws, {"type": "error", "error": "unknown officer"})
        return None, None
    cid, cname = channel_for(pid)
    _counter[0] += 1
    conn_id = f"{pid}#{_counter[0]}"
    _channels.setdefault(cid, {})[conn_id] = {
        "ws": ws, "pid": pid, "name": o.get("name", pid),
        "rank": o.get("rank", ""), "role": o.get("role", "")}
    await _send(ws, {"type": "hello", "channel": cid, "channel_name": cname, "you": pid,
                     "roster": _roster(cid), "floor": _current_floor(cid)})
    await broadcast(cid, {"type": "join", "officer_id": pid, "name": o.get("name", pid),
                          "rank": o.get("rank", ""), "role": o.get("role", ""),
                          "roster": _roster(cid)}, exclude_conn=conn_id)
    await _notify_monitor_channels()
    return cid, conn_id


async def disconnect(channel_id: str, conn_id: str):
    ch = _channels.get(channel_id)
    pid = None
    if ch and conn_id in ch:
        pid = ch[conn_id]["pid"]
        del ch[conn_id]
    # release the floor only if this officer has no remaining connections holding it
    if pid is not None:
        f = _floor.get(channel_id)
        still_here = any(c["pid"] == pid for c in (ch or {}).values())
        if f and f.get("officer_id") == pid and not still_here:
            _floor[channel_id] = None
            await broadcast(channel_id, {"type": "floor_release", "officer_id": pid})
            await _to_monitors({"type": "rx_end", "channel": channel_id, "officer_id": pid})
        if not still_here:
            await broadcast(channel_id, {"type": "leave", "officer_id": pid, "roster": _roster(channel_id)})
    if ch is not None and not ch:
        _channels.pop(channel_id, None)
    await _notify_monitor_channels()


async def handle(channel_id: str, pid: str, msg: dict):
    t = msg.get("type")
    name = _name_of(channel_id, pid)

    if t == "talk_start":
        cur = _current_floor(channel_id)
        if cur and cur.get("officer_id") != pid:
            # busy — tell every connection of the would-be talker
            await broadcast(channel_id, {"type": "busy", "officer_id": cur.get("officer_id"),
                                         "by": cur.get("name")}, exclude_pid=None)
            return
        _floor[channel_id] = {"officer_id": pid, "name": name, "ts": time.time()}
        await broadcast(channel_id, {"type": "talk_start", "officer_id": pid, "name": name}, exclude_pid=pid)
        await _to_monitors({"type": "rx_start", "channel": channel_id, "channel_name": channel_name(channel_id),
                            "officer_id": pid, "name": name})

    elif t == "talk_end":
        cur = _floor.get(channel_id)
        if cur and cur.get("officer_id") == pid:
            _floor[channel_id] = None
            await broadcast(channel_id, {"type": "talk_end", "officer_id": pid})
            await _to_monitors({"type": "rx_end", "channel": channel_id, "officer_id": pid})

    elif t == "ping":
        pass


async def relay_audio(channel_id: str, pid: str, data: bytes):
    """Relay a live PCM frame to the rest of the net (only the floor holder may talk)."""
    f = _floor.get(channel_id)
    if not (f and f.get("officer_id") == pid):
        return
    f["ts"] = time.time()
    for conn in list(_channels.get(channel_id, {}).values()):
        if conn["pid"] == pid:
            continue
        try:
            await conn["ws"].send_bytes(data)
        except Exception:
            pass
    await _to_monitors(data=data)


# ---- control-room monitor (dispatch console) --------------------------------

async def connect_monitor(ws, mid: str):
    _monitors[mid] = {"ws": ws, "talk_channel": None}
    await _send(ws, {"type": "mon_hello", "monitor": mid, "channels": all_channels_info()})
    return mid


async def disconnect_monitor(mid: str):
    c = _monitors.pop(mid, None)
    if c and c.get("talk_channel"):
        cid = c["talk_channel"]
        f = _floor.get(cid)
        if f and f.get("officer_id") == mid:
            _floor[cid] = None
            await broadcast(cid, {"type": "talk_end", "officer_id": mid})
            await _to_monitors({"type": "rx_end", "channel": cid, "officer_id": mid})


async def monitor_handle(mid: str, msg: dict):
    c = _monitors.get(mid)
    if not c:
        return
    t = msg.get("type")
    if t == "talk_start":
        cid = msg.get("channel")
        if not cid or cid not in _channels:
            await _send(c["ws"], {"type": "busy", "by": "(no units on that net)"})
            return
        cur = _current_floor(cid)
        if cur and cur.get("officer_id") != mid:
            await _send(c["ws"], {"type": "busy", "by": cur.get("name")})
            return
        _floor[cid] = {"officer_id": mid, "name": "Control Room", "ts": time.time()}
        c["talk_channel"] = cid
        await broadcast(cid, {"type": "talk_start", "officer_id": mid, "name": "Control Room"})
        await _to_monitors({"type": "rx_start", "channel": cid, "channel_name": channel_name(cid),
                            "officer_id": mid, "name": "Control Room"})
    elif t == "talk_end":
        cid = c.get("talk_channel")
        c["talk_channel"] = None
        if cid:
            f = _floor.get(cid)
            if f and f.get("officer_id") == mid:
                _floor[cid] = None
            await broadcast(cid, {"type": "talk_end", "officer_id": mid})
            await _to_monitors({"type": "rx_end", "channel": cid, "officer_id": mid})


async def monitor_audio(mid: str, data: bytes):
    c = _monitors.get(mid)
    if not c:
        return
    cid = c.get("talk_channel")
    if not cid:
        return
    f = _floor.get(cid)
    if not (f and f.get("officer_id") == mid):
        return
    f["ts"] = time.time()
    for conn in list(_channels.get(cid, {}).values()):
        try:
            await conn["ws"].send_bytes(data)
        except Exception:
            pass
    await _to_monitors(data=data, exclude=mid)
