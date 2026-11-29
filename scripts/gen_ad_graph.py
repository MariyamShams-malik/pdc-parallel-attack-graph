#!/usr/bin/env python3
import argparse
import csv
import os
import random
import time

EDGE_TYPES = {
    "MemberOf": 0,
    "GenericAll": 1,
    "WriteDacl": 2,
    "ForceChangePassword": 3,
    "HasSession": 4,
    "AllowedToDelegate": 5,
}

PRESETS = {
    "base": (0, 0),            # Unscaled exact TestEnvironment seed (~1,114 nodes)
    "small": (10_000, 60_000),
    "medium": (100_000, 1_000_000),
    "large": (500_000, 5_000_000),
}


def load_csv(path):
    with open(path, mode="r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_base_seed(seed_dir):
    users = load_csv(os.path.join(seed_dir, "ADUsers.csv"))
    groups = load_csv(os.path.join(seed_dir, "ADSecurityGroups.csv"))
    devices = load_csv(os.path.join(seed_dir, "ADDevices.csv"))
    svc_accounts = load_csv(os.path.join(seed_dir, "ADServiceAccounts.csv"))

    nodes = []       # list of (name, type, is_hvt)
    name_to_id = {}  # name -> id
    edges = []       # list of (src_id, dst_id, edge_type_id)

    def get_or_add(name, ntype, is_hvt=0):
        key = f"{ntype}:{name}"
        if key not in name_to_id:
            idx = len(nodes)
            name_to_id[key] = idx
            nodes.append((name, ntype, is_hvt))
        return name_to_id[key]

    # 1. Groups
    for g in groups:
        gname = g["GroupName"].strip()
        info = g.get("Info", "")
        is_hvt = 1 if ("Tier 0" in info or "Domain Admins" in gname or "Enterprise Admins" in gname) else 0
        get_or_add(gname, "Group", is_hvt)

    # 2. Users
    user_ids = []
    it_user_ids = []
    for u in users:
        uname = u["Name"].strip()
        uid = get_or_add(uname, "User", 0)
        user_ids.append(uid)
        dept = u.get("Department", "")
        title = u.get("Title", "")
        if "Operations" in dept or "IT" in dept or "IT" in title or "Admin" in title:
            it_user_ids.append(uid)

    # 3. Service Accounts
    for s in svc_accounts:
        sname = s["Name"].strip()
        sid = get_or_add(sname, "ServiceAccount", 0)
        mgr = s.get("ManagedBy", "").replace("CN=", "").strip()
        if mgr and f"User:{mgr}" in name_to_id:
            edges.append((name_to_id[f"User:{mgr}"], sid, EDGE_TYPES["GenericAll"]))
        delegate = s.get("DelegateTo", "").strip()
        if delegate:
            did = get_or_add(delegate, "Computer", 0)
            edges.append((sid, did, EDGE_TYPES["AllowedToDelegate"]))

    # 4. Devices & Active Sessions
    for d in devices:
        dname = d["DeviceName"].strip()
        did = get_or_add(dname, "Computer", 0)
        assigned = d.get("AssignedUser", "").strip()
        if assigned and f"User:{assigned}" in name_to_id:
            uid = name_to_id[f"User:{assigned}"]
            edges.append((did, uid, EDGE_TYPES["HasSession"]))

    # 5. Group Hierarchy & Management (MemberOf, GenericAll)
    for g in groups:
        gname = g["GroupName"].strip()
        gid = name_to_id[f"Group:{gname}"]

        parent_grp = g.get("MemberOfGroup", "").strip()
        if parent_grp and f"Group:{parent_grp}" in name_to_id:
            edges.append((gid, name_to_id[f"Group:{parent_grp}"], EDGE_TYPES["MemberOf"]))

        mgr = g.get("ManagedBy", "").strip()
        if mgr and f"User:{mgr}" in name_to_id:
            edges.append((name_to_id[f"User:{mgr}"], gid, EDGE_TYPES["WriteDacl"]))

        # Assign matching users based on TestEnvironment criteria
        if it_user_ids and ("Domain Admins" in gname or "IT" in g.get("MemberFilter", "")):
            for uid in it_user_ids[:5]:
                edges.append((uid, gid, EDGE_TYPES["MemberOf"]))

    # Connect regular users into department/general groups to ensure graph connectivity
    group_ids = [idx for idx, (_, t, _) in enumerate(nodes) if t == "Group"]
    rng = random.Random(42)
    for uid in user_ids:
        # Each user is member of 1-2 non-Tier0 groups
        non_hvt_groups = [gid for gid in group_ids if nodes[gid][2] == 0]
        if non_hvt_groups:
            for gid in rng.sample(non_hvt_groups, min(2, len(non_hvt_groups))):
                edges.append((uid, gid, EDGE_TYPES["MemberOf"]))

    return nodes, edges


def scale_graph(base_nodes, base_edges, target_nodes, target_edges, seed=42):
    if target_nodes <= len(base_nodes):
        return base_nodes, base_edges

    rng = random.Random(seed)
    nodes = list(base_nodes)
    edges = list(base_edges)

    base_n = len(base_nodes)
    num_clones = (target_nodes - base_n) // base_n + 1

    # Replicate enterprise units across synthetic OUs
    hub_candidates = [i for i, (_, t, _) in enumerate(base_nodes) if t == "Group"]
    hvt_nodes = [i for i, (_, _, hvt) in enumerate(base_nodes) if hvt == 1]

    for c in range(1, num_clones + 1):
        if len(nodes) >= target_nodes:
            break
        offset = len(nodes)
        limit = min(base_n, target_nodes - offset)
        prefix = f"OU{c:04d}_"

        for i in range(limit):
            name, ntype, is_hvt = base_nodes[i]
            scaled_hvt = is_hvt if (c % 25 == 0) else 0
            nodes.append((prefix + name, ntype, scaled_hvt))
            if scaled_hvt:
                hvt_nodes.append(offset + i)
            if ntype == "Group":
                hub_candidates.append(offset + i)

        for src, dst, etype in base_edges:
            if src < limit and dst < limit:
                edges.append((offset + src, offset + dst, etype))

        if limit > 10 and hub_candidates:
            for _ in range(max(4, limit // 50)):
                u = offset + rng.randrange(limit)
                v = rng.choice(hub_candidates)
                etype = rng.choice([0, 1, 2, 3, 4])
                edges.append((u, v, etype))

    total_n = len(nodes)

    if len(edges) < target_edges:
        needed = target_edges - len(edges)
        weighted_targets = list(hub_candidates) * 4 + hvt_nodes * 2
        if not weighted_targets:
            weighted_targets = list(range(total_n))

        non_hvt_pool = [i for i in range(total_n) if nodes[i][2] == 0]
        if not non_hvt_pool:
            non_hvt_pool = list(range(total_n))

        for _ in range(needed):
            u = rng.randrange(total_n)
            if rng.random() < 0.65:
                v = rng.choice(weighted_targets)
            else:
                v = rng.randrange(total_n)
            if u != v:
                etype = rng.choices([0, 1, 2, 3, 4, 5], weights=[45, 15, 10, 10, 15, 5])[0]
                edges.append((u, v, etype))

    return nodes, edges


def write_dataset(out_dir, nodes, edges, seed_source):
    os.makedirs(out_dir, exist_ok=True)
    nodes_path = os.path.join(out_dir, "nodes.tsv")
    edges_path = os.path.join(out_dir, "edges.tsv")
    meta_path = os.path.join(out_dir, "meta.txt")

    with open(nodes_path, "w", encoding="utf-8") as f:
        f.write("id\tname\ttype\tis_hvt\n")
        for idx, (name, ntype, is_hvt) in enumerate(nodes):
            clean_name = name.replace("\t", " ").replace("\n", " ")
            f.write(f"{idx}\t{clean_name}\t{ntype}\t{is_hvt}\n")

    with open(edges_path, "w", encoding="utf-8") as f:
        f.write("src\tdst\tedge_type\n")
        for src, dst, etype in edges:
            f.write(f"{src}\t{dst}\t{etype}\n")

    hvt_ids = [i for i, (_, _, h) in enumerate(nodes) if h == 1]
    user_ids = [i for i, (_, t, h) in enumerate(nodes) if t == "User" and h == 0]

    with open(meta_path, "w", encoding="utf-8") as f:
        f.write(f"seed_source={seed_source}\n")
        f.write(f"num_nodes={len(nodes)}\n")
        f.write(f"num_edges={len(edges)}\n")
        f.write(f"num_hvts={len(hvt_ids)}\n")
        f.write(f"sample_source={user_ids[0] if user_ids else 0}\n")
        f.write(f"sample_target={hvt_ids[0] if hvt_ids else len(nodes)-1}\n")


def main():
    parser = argparse.ArgumentParser(description="Generate scaled AD attack graphs from fadwen/TestEnvironment")
    parser.add_argument("--seed-dir", default="external/TestEnvironment_AD", help="Path to TestEnvironment AD CSVs")
    parser.add_argument("--scale", choices=PRESETS.keys(), default="small", help="Dataset size preset")
    parser.add_argument("--out-dir", default=None, help="Output directory (defaults to data/<scale>)")
    parser.add_argument("--nodes", type=int, default=None, help="Override target nodes")
    parser.add_argument("--edges", type=int, default=None, help="Override target edges")
    args = parser.parse_args()

    t0 = time.perf_counter()
    base_nodes, base_edges = build_base_seed(args.seed_dir)
    target_n, target_e = PRESETS[args.scale]
    if args.nodes is not None:
        target_n = args.nodes
    if args.edges is not None:
        target_e = args.edges

    nodes, edges = scale_graph(base_nodes, base_edges, target_n, target_e)
    out_dir = args.out_dir or os.path.join("data", args.scale)
    write_dataset(out_dir, nodes, edges, "fadwen/TestEnvironment")
    elapsed = time.perf_counter() - t0

    print(f"[gen_ad_graph] Scale={args.scale} | Nodes={len(nodes):,} | Edges={len(edges):,} | Out={out_dir} | Time={elapsed:.2f}s")


if __name__ == "__main__":
    main()
