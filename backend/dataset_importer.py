import io
import json
import os
import re
import zipfile
from typing import Dict, List, Tuple

EDGE_TYPES = {
    "MemberOf": 0,
    "GenericAll": 1,
    "WriteDacl": 2,
    "ForceChangePassword": 3,
    "HasSession": 4,
    "AllowedToDelegate": 5,
}

HVT_GROUP_HINTS = (
    "DOMAIN ADMINS",
    "ENTERPRISE ADMINS",
    "SCHEMA ADMINS",
    "ADMINISTRATORS",
    "ACCOUNT OPERATORS",
    "BACKUP OPERATORS",
    "PRINT OPERATORS",
    "SERVER OPERATORS",
    "DOMAIN CONTROLLERS",
)


MAX_ZIP_UNCOMPRESSED_BYTES = 256 * 1024 * 1024  # 256 MB safety cap


def sanitize_dataset_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()
    if not cleaned:
        raise ValueError("Dataset name must contain alphanumeric characters.")
    return cleaned


def _infer_type_from_filename(filename: str) -> str:
    low = filename.lower()
    if "user" in low:
        return "User"
    if "group" in low:
        return "Group"
    if "computer" in low:
        return "Computer"
    if "ou" in low:
        return "OU"
    if "gpo" in low:
        return "GPO"
    if "domain" in low:
        return "Domain"
    if "container" in low:
        return "Container"
    return "Principal"


def _map_edge_type(raw_right: str) -> int:
    if raw_right in EDGE_TYPES:
        return EDGE_TYPES[raw_right]
    low = raw_right.lower()
    if "genericall" in low or "all" in low:
        return EDGE_TYPES["GenericAll"]
    if "writedacl" in low or "writeowner" in low or "dacl" in low:
        return EDGE_TYPES["WriteDacl"]
    if "password" in low:
        return EDGE_TYPES["ForceChangePassword"]
    if "session" in low:
        return EDGE_TYPES["HasSession"]
    if "delegate" in low:
        return EDGE_TYPES["AllowedToDelegate"]
    return EDGE_TYPES["GenericAll"]


def _parse_bloodhound_json_blobs(
    blobs: List[Tuple[str, bytes]]
) -> Tuple[List[Tuple[str, str, int]], List[Tuple[int, int, int]]]:
    nodes: List[Tuple[str, str, int]] = []
    sid_to_idx: Dict[str, int] = {}
    raw_edges: List[Tuple[str, str, int]] = []

    def ensure_node(sid: str, name: str, ntype: str, is_hvt: int = 0) -> int:
        if sid not in sid_to_idx:
            sid_to_idx[sid] = len(nodes)
            nodes.append((name or sid, ntype or "Principal", is_hvt))
        else:
            idx = sid_to_idx[sid]
            old_name, old_type, old_hvt = nodes[idx]
            new_name = name if (name and old_name == sid) else old_name
            new_type = ntype if (ntype and old_type == "Principal") else old_type
            new_hvt = max(old_hvt, is_hvt)
            nodes[idx] = (new_name, new_type, new_hvt)
        return sid_to_idx[sid]

    for fname, content in blobs:
        try:
            payload = json.loads(content.decode("utf-8-sig"))
        except Exception as exc:
            raise ValueError(f"Invalid JSON in '{fname}': {exc}")

        items = payload.get("data")
        if not isinstance(items, list):
            continue

        default_type = _infer_type_from_filename(fname)

        for item in items:
            if not isinstance(item, dict):
                continue
            oid = item.get("ObjectIdentifier")
            if not oid:
                continue

            props = item.get("Properties") or {}
            name = str(props.get("name") or oid)
            ntype = str(item.get("ObjectType") or default_type)

            highvalue = bool(props.get("highvalue"))
            admincount = bool(props.get("admincount"))
            upper_name = name.upper()
            is_hvt = 1 if (highvalue or any(h in upper_name for h in HVT_GROUP_HINTS) or (ntype == "Group" and admincount and "ADMIN" in upper_name)) else 0

            ensure_node(oid, name, ntype, is_hvt)

            for ace in item.get("Aces") or []:
                if isinstance(ace, dict) and ace.get("PrincipalSID") and ace.get("RightName"):
                    src_sid = str(ace["PrincipalSID"])
                    src_type = str(ace.get("PrincipalType") or "Principal")
                    ensure_node(src_sid, src_sid, src_type, 0)
                    raw_edges.append((src_sid, oid, _map_edge_type(str(ace["RightName"]))))

            sessions = item.get("Sessions")
            session_list = sessions.get("Results") if isinstance(sessions, dict) else (sessions if isinstance(sessions, list) else [])
            for s in session_list or []:
                if isinstance(s, dict) and s.get("UserSID"):
                    uid = str(s["UserSID"])
                    ensure_node(uid, uid, "User", 0)
                    raw_edges.append((oid, uid, EDGE_TYPES["HasSession"]))

            for m in item.get("Members") or []:
                if isinstance(m, dict) and m.get("ObjectIdentifier"):
                    mid = str(m["ObjectIdentifier"])
                    mtype = str(m.get("ObjectType") or "Principal")
                    ensure_node(mid, mid, mtype, 0)
                    raw_edges.append((mid, oid, EDGE_TYPES["MemberOf"]))

            for d in item.get("AllowedToDelegate") or []:
                if isinstance(d, dict) and d.get("ObjectIdentifier"):
                    tid = str(d["ObjectIdentifier"])
                    ttype = str(d.get("ObjectType") or "Computer")
                    ensure_node(tid, tid, ttype, 0)
                    raw_edges.append((oid, tid, EDGE_TYPES["AllowedToDelegate"]))
                elif isinstance(d, str) and d.strip():
                    tid = d.strip()
                    ensure_node(tid, tid, "Computer", 0)
                    raw_edges.append((oid, tid, EDGE_TYPES["AllowedToDelegate"]))

    if not nodes:
        raise ValueError("No valid BloodHound nodes found in uploaded JSON files.")

    edges = [(sid_to_idx[s], sid_to_idx[t], et) for (s, t, et) in raw_edges if s in sid_to_idx and t in sid_to_idx]
    return nodes, edges


def _parse_edgelist_blobs(blobs: List[bytes]) -> Tuple[List[Tuple[str, str, int]], List[Tuple[int, int, int]]]:
    raw_edges: List[Tuple[int, int, int]] = []
    node_map: Dict[str, int] = {}
    nodes: List[Tuple[str, str, int]] = []

    def get_id(tok: str) -> int:
        if tok not in node_map:
            node_map[tok] = len(nodes)
            is_hvt = 1 if ("ADMIN" in tok.upper() or "HVT" in tok.upper()) else 0
            nodes.append((tok, "Principal", is_hvt))
        return node_map[tok]

    for content in blobs:
        text = content.decode("utf-8-sig", errors="replace")
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = re.split(r"[\t,\s]+", s)
            if len(parts) < 2:
                continue
            if parts[0].lower() in ("src", "source", "from") and parts[1].lower() in ("dst", "target", "to"):
                continue
            u = get_id(parts[0])
            v = get_id(parts[1])
            if len(parts) >= 3:
                et = int(parts[2]) if parts[2].isdigit() else _map_edge_type(parts[2])
            else:
                et = 0
            raw_edges.append((u, v, et))

    if not nodes:
        raise ValueError("No valid edges found in edgelist/TSV file.")
    return nodes, raw_edges


def import_uploaded_dataset(
    data_root: str,
    dataset_name: str,
    files: List[Tuple[str, bytes]],
) -> str:
    safe_name = sanitize_dataset_name(dataset_name)
    out_dir = os.path.join(data_root, safe_name)

    json_blobs: List[Tuple[str, bytes]] = []
    tsv_files: Dict[str, bytes] = {}
    edgelist_blobs: List[bytes] = []

    for fname, data in files:
        low = fname.lower()
        if low.endswith(".zip"):
            try:
                zf_ctx = zipfile.ZipFile(io.BytesIO(data))
            except zipfile.BadZipFile as exc:
                raise ValueError(f"Invalid zip archive '{fname}': {exc}")
            with zf_ctx as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError(
                        f"Zip archive '{fname}' exceeds {MAX_ZIP_UNCOMPRESSED_BYTES // (1024 * 1024)} MB uncompressed limit."
                    )
                for zname in zf.namelist():
                    if zname.endswith("/"):
                        continue
                    zdata = zf.read(zname)
                    zlow = zname.lower()
                    if zlow.endswith(".json"):
                        json_blobs.append((os.path.basename(zname), zdata))
                    elif os.path.basename(zlow) in ("nodes.tsv", "edges.tsv"):
                        tsv_files[os.path.basename(zlow)] = zdata
                    elif zlow.endswith((".edgelist", ".txt", ".csv")):
                        edgelist_blobs.append(zdata)
        elif low.endswith(".json"):
            json_blobs.append((fname, data))
        elif os.path.basename(low) in ("nodes.tsv", "edges.tsv"):
            tsv_files[os.path.basename(low)] = data
        elif low.endswith((".edgelist", ".txt", ".csv", ".tsv")):
            edgelist_blobs.append(data)

    # Validate & parse completely before touching disk or removing existing cache
    use_raw_tsv = "nodes.tsv" in tsv_files and "edges.tsv" in tsv_files
    nodes: List[Tuple[str, str, int]] = []
    edges: List[Tuple[int, int, int]] = []
    if not use_raw_tsv:
        if json_blobs:
            nodes, edges = _parse_bloodhound_json_blobs(json_blobs)
        elif edgelist_blobs:
            nodes, edges = _parse_edgelist_blobs(edgelist_blobs)
        else:
            raise ValueError("Upload BloodHound .json files, a .zip archive, nodes.tsv+edges.tsv, or an .edgelist/.csv file.")

    os.makedirs(out_dir, exist_ok=True)
    csr_bin = os.path.join(out_dir, "graph.csrbin")
    if os.path.exists(csr_bin):
        os.remove(csr_bin)

    if use_raw_tsv:
        with open(os.path.join(out_dir, "nodes.tsv"), "wb") as f:
            f.write(tsv_files["nodes.tsv"])
        with open(os.path.join(out_dir, "edges.tsv"), "wb") as f:
            f.write(tsv_files["edges.tsv"])
        return safe_name

    with open(os.path.join(out_dir, "nodes.tsv"), "w", encoding="utf-8") as fn:
        fn.write("id\tname\ttype\tis_hvt\n")
        for idx, (name, ntype, is_hvt) in enumerate(nodes):
            clean = name.replace("\t", " ").replace("\n", " ")
            fn.write(f"{idx}\t{clean}\t{ntype}\t{is_hvt}\n")

    with open(os.path.join(out_dir, "edges.tsv"), "w", encoding="utf-8") as fe:
        fe.write("src\tdst\tedge_type\n")
        for u, v, et in edges:
            fe.write(f"{u}\t{v}\t{et}\n")

    return safe_name
