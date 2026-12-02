#!/usr/bin/env python3
"""Data layer for TabDeck: ConversationService client, transcript parser,
installed theme plugin detector (e.g. Obsidian Prism), and layout persistence.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
GEMINI_HOME = Path.home() / ".gemini"
APP_DATA_DIR = GEMINI_HOME / "antigravity"
BRAIN_DIR = APP_DATA_DIR / "brain"
CONFIG_DIR = GEMINI_HOME / "config"
PROJECTS_DIR = CONFIG_DIR / "projects"

USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.S)


def resolve_data_dir(cli_data_dir: Optional[str] = None) -> Path:
    if cli_data_dir:
        return Path(cli_data_dir).expanduser()
    explicit = os.environ.get("TABDECK_DATA_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    plugin_data = os.environ.get("PLUGIN_DATA", "").strip()
    if plugin_data:
        return Path(plugin_data).expanduser()
    return APP_DATA_DIR / "plugin_data" / "tabdeck"


def read_ls_env(data_dir: Path) -> Tuple[str, str]:
    """Return (ls_address, csrf_token) from process env or synced $PLUGIN_DATA/ls_env.json."""
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if addr and csrf:
        return addr, csrf

    candidates = [
        data_dir / "ls_env.json",
        APP_DATA_DIR / "plugin_data" / "tabdeck" / "ls_env.json",
    ]
    for p in candidates:
        if p.is_file():
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
                a = str(obj.get("lsAddress", "")).strip()
                t = str(obj.get("csrfToken", "")).strip()
                if a and t:
                    return a, t
            except Exception:
                continue
    return "", ""


def call_conversation_service(
    method: str,
    body: Dict[str, Any],
    data_dir: Path,
    timeout: float = 5.0,
) -> Optional[Dict[str, Any]]:
    """Invoke official product.v1.ConversationService over Connect HTTP+JSON."""
    addr, csrf = read_ls_env(data_dir)
    if not addr or not csrf:
        return None
    url = f"http://{addr}/product.v1.ConversationService/{method}"
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except Exception:
        return None


def load_project_names() -> Dict[str, str]:
    mapping: Dict[str, str] = {"outside-of-project": "Global"}
    if not PROJECTS_DIR.is_dir():
        return mapping
    for p in PROJECTS_DIR.glob("*.json"):
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
            pid = str(obj.get("id") or p.stem)
            name = str(obj.get("name") or pid)
            if pid:
                mapping[pid] = name
        except Exception:
            continue
    return mapping


def _extract_user_text(raw_content: str) -> str:
    if not raw_content:
        return ""
    m = USER_REQUEST_RE.search(raw_content)
    if m:
        return m.group(1).strip()
    cleaned = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", raw_content, flags=re.S)
    cleaned = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", cleaned, flags=re.S)
    return cleaned.strip()


def _fallback_list_from_brain(limit: int = 40) -> List[Dict[str, Any]]:
    """Offline fallback reading ~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript.jsonl."""
    if not BRAIN_DIR.is_dir():
        return []
    entries: List[Tuple[float, Path]] = []
    for d in BRAIN_DIR.iterdir():
        if not d.is_dir():
            continue
        tfile = d / ".system_generated" / "logs" / "transcript.jsonl"
        if tfile.is_file():
            try:
                entries.append((tfile.stat().st_mtime, d))
            except OSError:
                continue
    entries.sort(key=lambda x: x[0], reverse=True)
    result: List[Dict[str, Any]] = []
    for mtime, d in entries[:limit]:
        cid = d.name
        tfile = d / ".system_generated" / "logs" / "transcript.jsonl"
        first_prompt = ""
        try:
            with tfile.open("r", encoding="utf-8", errors="replace") as f:
                for _ in range(15):
                    line = f.readline()
                    if not line:
                        break
                    obj = json.loads(line)
                    if obj.get("type") == "USER_INPUT":
                        first_prompt = _extract_user_text(str(obj.get("content", "")))
                        if first_prompt:
                            break
        except Exception:
            pass
        title = first_prompt.splitlines()[0][:64] if first_prompt else cid[:12]
        result.append(
            {
                "id": cid,
                "title": title,
                "summary": first_prompt[:140],
                "runState": "RUN_STATE_IDLE",
                "updateTime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime)),
                "createTime": "",
                "projectId": "outside-of-project",
                "projectName": "Global",
                "pinned": False,
                "starred": False,
                "archived": False,
                "tags": [],
            }
        )
    return result


def list_conversations(
    data_dir: Path,
    page_size: int = 50,
    include_archived: bool = False,
) -> Dict[str, Any]:
    projects = load_project_names()
    resp = call_conversation_service(
        "ListConversations",
        {"pageSize": min(max(1, int(page_size)), 100), "includeArchived": bool(include_archived)},
        data_dir,
    )
    if resp is not None and isinstance(resp.get("conversations"), list):
        items: List[Dict[str, Any]] = []
        for c in resp["conversations"]:
            cid = str(c.get("id", ""))
            meta = c.get("metadata") or {}
            ann = c.get("annotations") or {}
            st = c.get("state") or {}
            pid = str(meta.get("projectId") or "outside-of-project")
            title = str(ann.get("title") or "").strip()
            summary = str(st.get("summary") or "").strip()
            if not title:
                title = (summary.splitlines()[0][:64] if summary else cid[:12])
            items.append(
                {
                    "id": cid,
                    "title": title,
                    "summary": summary,
                    "runState": str(st.get("runState") or "RUN_STATE_IDLE"),
                    "updateTime": str(st.get("updateTime") or meta.get("createTime") or ""),
                    "createTime": str(meta.get("createTime") or ""),
                    "projectId": pid,
                    "projectName": projects.get(pid, "Global" if pid == "outside-of-project" else pid[:10]),
                    "pinned": bool(ann.get("pinned", False)),
                    "starred": bool(ann.get("starred", False)),
                    "archived": bool(ann.get("archived", False)),
                    "tags": list(ann.get("tags") or meta.get("tags") or []),
                }
            )
        return {
            "source": "conversation_service",
            "apiConnected": True,
            "conversations": items,
            "projects": [{"id": k, "name": v} for k, v in projects.items()],
        }

    return {
        "source": "local_brain_fallback",
        "apiConnected": False,
        "conversations": _fallback_list_from_brain(limit=page_size),
        "projects": [{"id": k, "name": v} for k, v in projects.items()],
    }


def _safe_conv_id(conv_id: str) -> str:
    cleaned = conv_id.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise ValueError("Invalid conversation ID")
    return cleaned


def get_transcript(
    conv_id: str,
    data_dir: Path,
    max_messages: int = 80,
) -> Dict[str, Any]:
    """Parse local transcript.jsonl into clean conversational messages + tool summaries."""
    cid = _safe_conv_id(conv_id)
    meta_resp = call_conversation_service("GetConversation", {"conversationId": cid}, data_dir)
    run_state = "RUN_STATE_IDLE"
    title = cid[:12]
    if meta_resp:
        ann = meta_resp.get("annotations") or {}
        st = meta_resp.get("state") or {}
        run_state = str(st.get("runState") or "RUN_STATE_IDLE")
        title = str(ann.get("title") or st.get("summary") or cid[:12]).strip()

    t_compact = BRAIN_DIR / cid / ".system_generated" / "logs" / "transcript.jsonl"
    t_full = BRAIN_DIR / cid / ".system_generated" / "logs" / "transcript_full.jsonl"
    t_path = t_compact if t_compact.is_file() else (t_full if t_full.is_file() else None)

    if not t_path:
        return {
            "conversationId": cid,
            "title": title,
            "runState": run_state,
            "totalSteps": 0,
            "messages": [],
            "updatedAt": "",
        }

    messages: List[Dict[str, Any]] = []
    total_steps = 0
    last_ts = ""

    try:
        with t_path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                total_steps += 1
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                step_type = str(obj.get("type", ""))
                ts = str(obj.get("created_at", ""))
                if ts:
                    last_ts = ts

                if step_type == "USER_INPUT":
                    text = _extract_user_text(str(obj.get("content", "")))
                    if text:
                        messages.append(
                            {
                                "role": "user",
                                "stepIndex": obj.get("step_index", total_steps),
                                "timestamp": ts,
                                "text": text[:6000],
                            }
                        )
                elif step_type == "PLANNER_RESPONSE":
                    content = str(obj.get("content") or obj.get("response") or "").strip()
                    thinking = str(obj.get("thinking") or "").strip()
                    raw_tools = obj.get("tool_calls") or []
                    tool_names: List[str] = []
                    if isinstance(raw_tools, list):
                        for tc in raw_tools:
                            if isinstance(tc, dict):
                                nm = tc.get("name") or tc.get("tool_name") or tc.get("function", {}).get("name")
                                if nm:
                                    tool_names.append(str(nm))
                    if content or tool_names:
                        # Collapse consecutive tool-only steps into the previous assistant tool activity card
                        if not content and tool_names and messages and messages[-1].get("role") == "activity":
                            messages[-1]["tools"].extend(tool_names)
                            messages[-1]["timestamp"] = ts
                            if thinking and not messages[-1].get("thinking"):
                                messages[-1]["thinking"] = thinking[:400]
                        elif not content and tool_names:
                            messages.append(
                                {
                                    "role": "activity",
                                    "stepIndex": obj.get("step_index", total_steps),
                                    "timestamp": ts,
                                    "model": str(obj.get("model") or ""),
                                    "tools": tool_names,
                                    "thinking": thinking[:400],
                                }
                            )
                        else:
                            messages.append(
                                {
                                    "role": "assistant",
                                    "stepIndex": obj.get("step_index", total_steps),
                                    "timestamp": ts,
                                    "model": str(obj.get("model") or ""),
                                    "text": content[:8000],
                                    "thinking": thinking[:600],
                                    "tools": tool_names,
                                }
                            )
    except Exception:
        pass

    # Keep most recent N messages to stay fast & well under 1 MiB CallToolResult cap
    trimmed = messages[-max(10, min(max_messages, 150)) :]
    return {
        "conversationId": cid,
        "title": title,
        "runState": run_state,
        "totalSteps": total_steps,
        "messageCount": len(messages),
        "truncated": len(messages) > len(trimmed),
        "updatedAt": last_ts,
        "messages": trimmed,
    }


def detect_beautification_theme() -> Dict[str, Any]:
    """Read-only auto-detection of installed UI beautification plugins (e.g. Obsidian Prism)."""
    detected: Dict[str, Any] = {
        "plugin": None,
        "displayName": "Host Native",
        "palette": "default",
        "lightPreset": "default",
        "darkAuraStyle": "default",
        "cornerStyle": "balanced",
        "motionLevel": "subtle",
        "ambientIntensity": 60,
        "language": None,
        "hostThemeMode": "light",
    }

    # Check Antigravity userSettings themeMode
    agy_cfg_path = CONFIG_DIR / "config.json"
    if agy_cfg_path.is_file():
        try:
            agy_cfg = json.loads(agy_cfg_path.read_text(encoding="utf-8"))
            tm = str((agy_cfg.get("userSettings") or {}).get("themeMode") or "")
            if "DARK" in tm.upper():
                detected["hostThemeMode"] = "dark"
            elif "LIGHT" in tm.upper():
                detected["hostThemeMode"] = "light"
        except Exception:
            pass

    # Detect Obsidian Prism plugin configuration
    prism_dir = CONFIG_DIR / "plugins" / "obsidian-prism"
    prism_cfg_path = prism_dir / "config.json"
    if prism_cfg_path.is_file():
        try:
            pcfg = json.loads(prism_cfg_path.read_text(encoding="utf-8"))
            # Check if obsidian-prism is not explicitly disabled in global config
            enabled = True
            if agy_cfg_path.is_file():
                try:
                    agy_cfg = json.loads(agy_cfg_path.read_text(encoding="utf-8"))
                    p_state = (agy_cfg.get("plugins") or {}).get("obsidian-prism")
                    if isinstance(p_state, dict) and p_state.get("enabled") is False:
                        enabled = False
                except Exception:
                    pass
            if enabled:
                detected.update(
                    {
                        "plugin": "obsidian-prism",
                        "displayName": "Obsidian Prism",
                        "palette": str(pcfg.get("palette") or "obsidian"),
                        "lightPreset": str(pcfg.get("lightPreset") or "crystal"),
                        "darkAuraStyle": str(pcfg.get("darkAuraStyle") or "prism"),
                        "cornerStyle": str(pcfg.get("cornerStyle") or "balanced"),
                        "motionLevel": str(pcfg.get("motionLevel") or "subtle"),
                        "ambientIntensity": int(str(pcfg.get("ambientIntensity") or "70")),
                        "accentTone": str(pcfg.get("accentTone") or "follow"),
                        "language": str(pcfg.get("language") or pcfg.get("lang") or "") or None,
                    }
                )
        except Exception:
            pass

    return detected


def detect_remote_control_info() -> Dict[str, Any]:
    """Read-only check of Antigravity's Remote Control settings in ~/.gemini/config/config.json."""
    info: Dict[str, Any] = {
        "enabled": False,
        "hostname": "",
        "dashboardUrl": "https://antigravity.google.com",
    }
    agy_cfg_path = CONFIG_DIR / "config.json"
    if agy_cfg_path.is_file():
        try:
            agy_cfg = json.loads(agy_cfg_path.read_text(encoding="utf-8"))
            us = agy_cfg.get("userSettings") or {}
            info["enabled"] = bool(us.get("remoteControlEnabled", False))
            info["hostname"] = str(us.get("remoteControlHostname") or "")
        except Exception:
            pass
    return info


def normalize_remote_control_base(raw: str) -> str:
    """Validate and normalize a user-supplied Remote Control instance URL or ID."""
    s = (raw or "").strip()
    if not s:
        return ""
    m = re.match(r"^https://antigravity\.google\.com/r/([A-Za-z0-9._\-]+)", s)
    if m:
        return f"https://antigravity.google.com/r/{m.group(1)}"
    if re.match(r"^[A-Za-z0-9._\-]{4,128}$", s):
        return f"https://antigravity.google.com/r/{s}"
    if s.rstrip("/") == "https://antigravity.google.com":
        return "https://antigravity.google.com"
    return ""


def build_remote_conversation_url(remote_base_url: str, conv_id: str) -> str:
    base = normalize_remote_control_base(remote_base_url)
    cid = conv_id.strip() if conv_id else ""
    if base.startswith("https://antigravity.google.com/r/") and cid:
        return f"{base}?p=c%2F{cid}"
    if base:
        return base
    return "https://antigravity.google.com"


def default_layout(conversations: List[Dict[str, Any]]) -> Dict[str, Any]:
    initial_tabs = [c["id"] for c in conversations[:4] if c.get("id")]
    active_tab = initial_tabs[0] if initial_tabs else None
    return {
        "version": 1,
        "workspaceMode": "sidebar-detach",
        "detachMode": "auto",  # auto | remote_app | remote_tab | native
        "remoteControlUrl": "",
        "themeMode": "auto",  # auto | host | crystal | obsidian-prism | chrome
        "language": "auto",   # auto | zh | en | fr | it | es | de | ru | ja | ko
        "drawerOpen": True,
        "autoRefreshSec": 3,
        "root": {
            "type": "pane",
            "id": "pane-1",
            "tabs": initial_tabs,
            "activeTab": active_tab,
        },
        "activePaneId": "pane-1",
        "floatingWindows": [],
    }


def load_layout(data_dir: Path, conversations: List[Dict[str, Any]]) -> Dict[str, Any]:
    p = data_dir / "layout.json"
    if not p.is_file():
        return default_layout(conversations)
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(saved, dict) and isinstance(saved.get("root"), dict):
            return saved
    except Exception:
        pass
    return default_layout(conversations)


def save_layout(data_dir: Path, layout: Dict[str, Any]) -> Dict[str, Any]:
    data_dir.mkdir(parents=True, exist_ok=True)
    p = data_dir / "layout.json"
    tmp = data_dir / "layout.json.tmp"
    tmp.write_text(json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return {"saved": True, "path": str(p)}


def create_conversation(
    data_dir: Path,
    title: str = "",
    prompt: str = "",
    project_id: str = "",
    model: str = "flash",
) -> Dict[str, Any]:
    body: Dict[str, Any] = {}
    if title.strip():
        body["title"] = title.strip()
    if project_id.strip() and project_id.strip() != "outside-of-project":
        body["projectId"] = project_id.strip()
    if model.strip():
        body["model"] = model.strip()
    if prompt.strip():
        body["prompt"] = [{"text": prompt.strip()}]

    resp = call_conversation_service("CreateConversation", body, data_dir, timeout=10.0)
    if resp is None:
        return {"ok": False, "error": "ConversationService unavailable. Start or send a message in any Antigravity chat once to sync the local session token."}
    return {"ok": True, "conversation": resp.get("conversation") or resp}


def update_conversation(
    data_dir: Path,
    conv_id: str,
    annotations: Dict[str, Any],
) -> Dict[str, Any]:
    cid = _safe_conv_id(conv_id)
    allowed = {k: v for k, v in annotations.items() if k in ("title", "pinned", "starred", "archived", "tags")}
    if not allowed:
        return {"ok": False, "error": "No valid annotation fields provided."}
    resp = call_conversation_service(
        "UpdateConversation",
        {"conversationId": cid, "annotations": allowed},
        data_dir,
    )
    if resp is None:
        return {"ok": False, "error": "ConversationService unavailable."}
    return {"ok": True, "conversation": resp}


def send_message_via_official_api(
    data_dir: Path,
    message: str,
    source_conv_id: str = "",
    mode: str = "continue",
    model: str = "flash",
    project_id: str = "",
) -> Dict[str, Any]:
    """Send a message via official ConversationService/CreateConversation.

    - mode == 'continue' with source_conv_id: carries the recent turns of source_conv_id
      as compact context into a linked continuation conversation in the same project.
    - mode == 'new': starts a clean new conversation in the same (or selected) project.
    """
    text = (message or "").strip()
    if not text:
        return {"ok": False, "error": "Message cannot be empty."}

    resolved_project = (project_id or "").strip()
    base_title = ""
    context_block = ""

    if source_conv_id.strip():
        try:
            cid = _safe_conv_id(source_conv_id)
            meta = call_conversation_service("GetConversation", {"conversationId": cid}, data_dir)
            if meta:
                if not resolved_project:
                    resolved_project = str((meta.get("metadata") or {}).get("projectId") or "")
                ann = meta.get("annotations") or {}
                st = meta.get("state") or {}
                base_title = str(ann.get("title") or st.get("summary") or "").strip()
            if mode == "continue":
                tr_data = get_transcript(cid, data_dir, max_messages=16)
                recent = [m for m in tr_data.get("messages", []) if m.get("role") in ("user", "assistant")][-6:]
                if recent:
                    lines: List[str] = []
                    for m in recent:
                        role_tag = "User" if m.get("role") == "user" else "Assistant"
                        snippet = str(m.get("text") or "").strip().replace("\n", " ")[:480]
                        if snippet:
                            lines.append(f"- {role_tag}: {snippet}")
                    if lines:
                        context_block = (
                            f"[Continuing from conversation \"{base_title or cid[:12]}\" (ID: {cid})]\n"
                            "Recent conversation context:\n"
                            + "\n".join(lines)
                            + "\n\nFollow-up request:\n"
                        )
        except Exception:
            pass

    if mode == "continue" and base_title:
        clean_title = base_title[2:].strip() if base_title.startswith("↳ ") else base_title
        title = f"↳ {clean_title}"[:72]
    else:
        title = text.splitlines()[0][:60]

    prompt_text = f"{context_block}{text}" if context_block else text
    res = create_conversation(
        data_dir,
        title=title,
        prompt=prompt_text,
        project_id=resolved_project,
        model=model or "flash",
    )
    if not res.get("ok"):
        return res
    conv = res.get("conversation") or {}
    return {
        "ok": True,
        "conversationId": str(conv.get("id") or ""),
        "title": title,
        "mode": mode,
        "conversation": conv,
    }
