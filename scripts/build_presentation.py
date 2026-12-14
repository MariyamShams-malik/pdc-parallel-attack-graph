#!/usr/bin/env python3
import csv
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(BASE_DIR, "benchmarks", "omp_scaling.csv")
OUT_PPTX = os.path.join(BASE_DIR, "docs", "CS426_Final_Presentation.pptx")
CHART_DIR = os.path.join(BASE_DIR, "docs", "_charts")

# Warm Creamy Scandinavian Editorial Palette
C_BG = RGBColor(0xFA, 0xF9, 0xF5)       # #FAF9F5 Warm Chalk Cream
C_ALABASTER = RGBColor(0xEF, 0xEC, 0xE4) # #EFECE4 Alabaster Panel
C_BORDER = RGBColor(0xDB, 0xD6, 0xCA)   # #DBD6CA Sandstone Hairline
C_INK = RGBColor(0x1C, 0x20, 0x1E)      # #1C201E Pine Charcoal
C_MUTED = RGBColor(0x5C, 0x61, 0x5D)    # #5C615D Slate-Moss
C_PETROL = RGBColor(0x2B, 0x4C, 0x59)   # #2B4C59 Fjord Petrol
C_TERRA = RGBColor(0x9E, 0x3B, 0x33)    # #9E3B33 Oxblood Terracotta
C_SPRUCE = RGBColor(0x3B, 0x62, 0x4C)   # #3B624C Spruce Green
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_HEAD = "Georgia"
FONT_BODY = "Calibri"
FONT_MONO = "Consolas"


def load_scaling_csv():
    rows = []
    if not os.path.exists(CSV_PATH):
        return rows
    with open(CSV_PATH, "r", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "dataset": r["dataset"],
                "V": int(r["V"]),
                "E": int(r["E"]),
                "K": int(r["K"]),
                "threads": int(r["threads"]),
                "load_ms": float(r["load_ms"]),
                "seq_reach_ms": float(r["seq_reach_ms"]),
                "omp_reach_ms": float(r["omp_reach_ms"]),
                "reach_speedup": float(r["reach_speedup"]),
                "seq_batch_ms": float(r["seq_batch_ms"]),
                "omp_batch_ms": float(r["omp_batch_ms"]),
                "batch_speedup": float(r["batch_speedup"]),
                "batch_efficiency_pct": float(r["batch_efficiency_pct"]),
            })
    return rows


def generate_charts(rows):
    os.makedirs(CHART_DIR, exist_ok=True)
    plt.rcParams.update({
        "figure.facecolor": "#FAF9F5",
        "axes.facecolor": "#FAF9F5",
        "axes.edgecolor": "#DBD6CA",
        "axes.labelcolor": "#1C201E",
        "xtick.color": "#5C615D",
        "ytick.color": "#5C615D",
        "font.family": "sans-serif",
        "font.size": 10,
    })

    # Chart 1: Batch Speedup & Reachability Speedup from benchmarks/omp_scaling.csv
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=300)
    colors = {"small": "#3B624C", "medium": "#2B4C59", "large": "#9E3B33"}
    threads = [1, 2, 4, 8, 16]

    for ds in ["small", "medium", "large"]:
        sub = [r for r in rows if r["dataset"] == ds]
        sub.sort(key=lambda x: x["threads"])
        if sub:
            ax1.plot(
                [r["threads"] for r in sub],
                [r["batch_speedup"] for r in sub],
                marker="o",
                linewidth=2.2,
                color=colors[ds],
                label=f"{ds.capitalize()} ({sub[0]['V']//1000}K nodes)",
            )
    ax1.set_title("Multi-Source Batch Speedup (K = 2,000)", fontsize=11.5, fontweight="bold", color="#1C201E", pad=10)
    ax1.set_xlabel("OpenMP Threads (p)")
    ax1.set_ylabel("Speedup (T1 / Tp)")
    ax1.set_xticks(threads)
    ax1.grid(True, color="#E6E1D6", linestyle="-", linewidth=0.7)
    ax1.legend(frameon=True, facecolor="#EFECE4", edgecolor="#DBD6CA", fontsize=8.5)

    for ds in ["medium", "large"]:
        sub = [r for r in rows if r["dataset"] == ds]
        sub.sort(key=lambda x: x["threads"])
        if sub:
            ax2.plot(
                [r["threads"] for r in sub],
                [r["batch_efficiency_pct"] for r in sub],
                marker="s",
                linewidth=2.2,
                color=colors[ds],
                label=f"{ds.capitalize()} Batch Eff (%)",
            )
    ax2.axhline(100, color="#8C918D", linestyle="--", linewidth=1.0, label="Ideal (100%)")
    ax2.set_title("Parallel Efficiency vs. Thread Count", fontsize=11.5, fontweight="bold", color="#1C201E", pad=10)
    ax2.set_xlabel("OpenMP Threads (p)")
    ax2.set_ylabel("Efficiency (%)")
    ax2.set_xticks(threads)
    ax2.set_ylim(0, 118)
    ax2.grid(True, color="#E6E1D6", linestyle="-", linewidth=0.7)
    ax2.legend(frameon=True, facecolor="#EFECE4", edgecolor="#DBD6CA", fontsize=8.5)

    plt.tight_layout(pad=1.6)
    scaling_img = os.path.join(CHART_DIR, "scaling_curves.png")
    plt.savefig(scaling_img, dpi=300)
    plt.close(fig)

    # Chart 2: Amdahl's Law I/O Fix (TSV Load vs Binary .csrbin Load on Large 500K/5M)
    fig, ax = plt.subplots(figsize=(5.4, 3.2), dpi=300)
    labels = ["ASCII TSV Parse\n(Week 11 Baseline)", "Binary .csrbin Cache\n(Parallel Engine)"]
    vals = [2961.87, 57.37]
    bars = ax.bar(labels, vals, color=["#9E3B33", "#2B4C59"], width=0.48)
    ax.set_title("Large Graph (5M Edges) Load Time", fontsize=11, fontweight="bold", color="#1C201E", pad=10)
    ax.set_ylabel("Load Time (ms)")
    ax.set_ylim(0, 3450)
    ax.grid(axis="y", color="#E6E1D6", linewidth=0.7)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 80, f"{v:.1f} ms", ha="center", va="bottom",
                fontsize=9.5, fontweight="bold", color="#1C201E")
    plt.tight_layout()
    io_img = os.path.join(CHART_DIR, "io_comparison.png")
    plt.savefig(io_img, dpi=300)
    plt.close(fig)

    return scaling_img, io_img


def set_bg(slide, color=C_BG):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_notes(slide, text):
    notes = slide.notes_slide
    notes.notes_text_frame.text = text


def add_box(slide, left, top, width, height, fill_color=C_ALABASTER, border_color=C_BORDER, radius=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    return shp


def add_header(slide, kicker, title, slide_num):
    set_bg(slide, C_BG)
    # Kicker
    tb_k = slide.shapes.add_textbox(Inches(0.65), Inches(0.32), Inches(10.5), Inches(0.3))
    tf_k = tb_k.text_frame
    tf_k.margin_left = tf_k.margin_top = tf_k.margin_right = tf_k.margin_bottom = 0
    p_k = tf_k.paragraphs[0]
    p_k.text = kicker.upper()
    p_k.font.name = FONT_MONO
    p_k.font.size = Pt(10)
    p_k.font.bold = True
    p_k.font.color.rgb = C_PETROL

    # Title
    tb_t = slide.shapes.add_textbox(Inches(0.65), Inches(0.58), Inches(11.6), Inches(0.55))
    tf_t = tb_t.text_frame
    tf_t.margin_left = tf_t.margin_top = tf_t.margin_right = tf_t.margin_bottom = 0
    p_t = tf_t.paragraphs[0]
    p_t.text = title
    p_t.font.name = FONT_HEAD
    p_t.font.size = Pt(24)
    p_t.font.bold = False
    p_t.font.color.rgb = C_INK

    # Top hairline
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.18), Inches(12.03), Inches(0.015))
    line.fill.solid()
    line.fill.fore_color.rgb = C_BORDER
    line.line.fill.background()

    # Footer
    tb_f = slide.shapes.add_textbox(Inches(0.65), Inches(7.08), Inches(9.0), Inches(0.28))
    tf_f = tb_f.text_frame
    tf_f.margin_left = tf_f.margin_top = 0
    p_f = tf_f.paragraphs[0]
    p_f.text = "CS-426 Parallel & Distributed Computing (Fall 2026)  ·  Project #12: AD Attack-Path Analyzer"
    p_f.font.name = FONT_BODY
    p_f.font.size = Pt(9.5)
    p_f.font.color.rgb = C_MUTED

    tb_n = slide.shapes.add_textbox(Inches(11.6), Inches(7.08), Inches(1.08), Inches(0.28))
    tf_n = tb_n.text_frame
    tf_n.margin_right = tf_n.margin_top = 0
    p_n = tf_n.paragraphs[0]
    p_n.text = f"{slide_num} / 17"
    p_n.alignment = PP_ALIGN.RIGHT
    p_n.font.name = FONT_MONO
    p_n.font.size = Pt(9.5)
    p_n.font.color.rgb = C_MUTED


def add_bullets(slide, left, top, width, height, items, font_size=14, space_after=8):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        if isinstance(item, tuple):
            lead, body = item
            r1 = p.add_run()
            r1.text = "• " + lead + " "
            r1.font.name = FONT_BODY
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = C_INK
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_BODY
            r2.font.size = Pt(font_size)
            r2.font.color.rgb = C_MUTED
        else:
            p.text = "• " + item
            p.font.name = FONT_BODY
            p.font.size = Pt(font_size)
            p.font.color.rgb = C_INK
    return tb


def add_panel_text(slide, left, top, width, height, label, heading, body_lines, accent=C_PETROL):
    add_box(slide, left, top, width, height, fill_color=C_ALABASTER, border_color=C_BORDER)
    tb = slide.shapes.add_textbox(Inches(left + 0.18), Inches(top + 0.14), Inches(width - 0.36), Inches(height - 0.24))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

    p0 = tf.paragraphs[0]
    p0.text = label.upper()
    p0.font.name = FONT_MONO
    p0.font.size = Pt(9.5)
    p0.font.bold = True
    p0.font.color.rgb = accent
    p0.space_after = Pt(4)

    p1 = tf.add_paragraph()
    p1.text = heading
    p1.font.name = FONT_HEAD
    p1.font.size = Pt(15)
    p1.font.color.rgb = C_INK
    p1.space_after = Pt(6)

    for line in body_lines:
        p = tf.add_paragraph()
        p.text = line
        p.font.name = FONT_BODY
        p.font.size = Pt(12.5)
        p.font.color.rgb = C_MUTED
        p.space_after = Pt(4)


def add_table(slide, left, top, width, height, headers, rows_data, font_size=11):
    n_rows = len(rows_data) + 1
    n_cols = len(headers)
    tbl_shape = slide.shapes.add_table(n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table

    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_ALABASTER
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.name = FONT_MONO
        p.font.size = Pt(font_size - 0.5)
        p.font.bold = True
        p.font.color.rgb = C_INK

    for r_idx, row in enumerate(rows_data, start=1):
        bg = C_WHITE if r_idx % 2 == 1 else C_BG
        for c_idx, val in enumerate(row):
            cell = tbl.cell(r_idx, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.font.name = FONT_BODY if c_idx == 0 else FONT_MONO
            p.font.size = Pt(font_size)
            p.font.color.rgb = C_INK
    return tbl_shape


def add_code_block(slide, left, top, width, height, title, code_text):
    add_box(slide, left, top, width, height, fill_color=C_ALABASTER, border_color=C_BORDER)
    tb = slide.shapes.add_textbox(Inches(left + 0.16), Inches(top + 0.12), Inches(width - 0.32), Inches(height - 0.22))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

    p0 = tf.paragraphs[0]
    p0.text = title.upper()
    p0.font.name = FONT_MONO
    p0.font.size = Pt(9.5)
    p0.font.bold = True
    p0.font.color.rgb = C_PETROL
    p0.space_after = Pt(6)

    for line in code_text.splitlines():
        p = tf.add_paragraph()
        p.text = line
        p.font.name = FONT_MONO
        p.font.size = Pt(10.5)
        p.font.color.rgb = C_INK
        p.space_after = Pt(2)


def build_deck():
    rows = load_scaling_csv()
    scaling_img, io_img = generate_charts(rows)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------------------------------------------------
    # SLIDE 1: TITLE SLIDE
    # ---------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, C_BG)
    add_box(s1, 0.75, 0.85, 11.83, 0.03, fill_color=C_PETROL, border_color=None)

    tb = s1.shapes.add_textbox(Inches(0.75), Inches(1.15), Inches(11.8), Inches(0.35))
    p = tb.text_frame.paragraphs[0]
    p.text = "CS-426  ·  PARALLEL & DISTRIBUTED COMPUTING (LAB), FALL 2026  ·  PROJECT #12"
    p.font.name = FONT_MONO
    p.font.size = Pt(11.5)
    p.font.bold = True
    p.font.color.rgb = C_PETROL

    tb = s1.shapes.add_textbox(Inches(0.75), Inches(1.75), Inches(11.5), Inches(1.65))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Parallel Graph & Active Directory\nAttack-Path Analysis Engine"
    p.font.name = FONT_HEAD
    p.font.size = Pt(40)
    p.font.color.rgb = C_INK

    tb = s1.shapes.add_textbox(Inches(0.75), Inches(3.55), Inches(10.8), Inches(0.65))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "A bare-metal C11 + OpenMP Compressed Sparse Row (CSR) traversal & remediation platform with FastAPI native bindings, SQL telemetry, and a React workbench."
    p.font.name = FONT_BODY
    p.font.size = Pt(16)
    p.font.color.rgb = C_MUTED

    members = [
        ("241529 · TEAM LEAD", "Mariyam Shams", "Level-Sync OpenMP BFS & CSR Spec"),
        ("241513 · MEMBER", "Muhammad Usman", "Multi-Source Batch & Serial Baseline"),
        ("241500 · MEMBER", "Mahaavia Imran", "Benchmarks, Generator & Web Stack"),
    ]
    for i, (role, name, desc) in enumerate(members):
        add_panel_text(s1, 0.75 + i * 4.02, 4.75, 3.8, 1.55, role, name, [desc], accent=C_PETROL)

    add_notes(s1, "Welcome everyone. Today we present our CS-426 Project #12: Parallel Graph and Active Directory Attack-Path Analysis Engine.")

    # ---------------------------------------------------------
    # SLIDE 2: AGENDA (MAPPED TO EVALUATION RUBRIC)
    # ---------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "Presentation Roadmap", "Aligned to the Project Evaluation Rubric", 2)

    rubric_items = [
        ("01 · Introduction (1 Mark)", "Problem statement, AD attack graphs, & existing works", C_PETROL),
        ("02 · Need for Parallelism (1 Mark)", "Theoretical complexity O(K(V+E)) & Amdahl's Law", C_PETROL),
        ("03 · Sequential & Framework (2 Marks)", "CSR layout, .csrbin cache, C11/FastAPI/React stack", C_SPRUCE),
        ("04 · Seq vs. Parallel (2 Marks)", "Exact correctness proof, speedup, & scaling curves", C_SPRUCE),
        ("05 · Parallel Engine (2 Marks)", "OpenMP intra/inter-query kernels & Phase B remediation", C_TERRA),
        ("06 · Limitations (2 Marks)", "Memory bandwidth, top-down BFS, & single-node bounds", C_TERRA),
    ]
    for idx, (head, desc, acc) in enumerate(rubric_items):
        col = idx % 2
        row = idx // 2
        add_panel_text(s2, 0.65 + col * 6.15, 1.55 + row * 1.72, 5.88, 1.48, "Rubric Criterion", head, [desc], accent=acc)

    add_notes(s2, "Our slides follow the exact 6-part grading rubric order so each criterion is clearly addressed.")

    # ---------------------------------------------------------
    # SLIDE 3: 01 INTRODUCTION — PROBLEM & WHAT WE BUILT
    # ---------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "01 · Introduction (1 Mark)", "The Problem & What Our System Does", 3)

    add_bullets(s3, 0.65, 1.55, 6.2, 5.1, [
        ("Enterprise AD Complexity:", "Active Directory networks model Users, Computers, Groups, and Service Accounts as directed graphs with millions of permission edges (MemberOf, GenericAll, WriteDacl, HasSession, AllowedToDelegate)."),
        ("Attack-Path Discovery:", "Attackers chain low-privilege footholds across multiple hops to reach High-Value Targets (HVTs) like Domain Admins."),
        ("Why Existing Tools Struggle:", "Industry tools like BloodHound rely on Neo4j (JVM + Cypher query overhead), making large-scale multi-source audits slow."),
        ("What We Built:", "A C11 + OpenMP CSR compute engine (libattackgraph.so) paired with FastAPI, SQL telemetry, and a React dashboard."),
    ], font_size=14, space_after=12)

    add_panel_text(s3, 7.2, 1.55, 5.48, 1.55, "Core Capability 1", "Shortest Escalation Path",
                   ["Finds minimum-hop path from any compromised user to nearest HVT or specific target."], accent=C_PETROL)
    add_panel_text(s3, 7.2, 3.3, 5.48, 1.55, "Core Capability 2", "Multi-Source Batch Audit",
                   ["Audits K = 2,000 footholds concurrently to quantify domain-wide exposure."], accent=C_SPRUCE)
    add_panel_text(s3, 7.2, 5.05, 5.48, 1.55, "Core Capability 3 (Phase B)", "Choke-Point & What-If Fix",
                   ["Ranks critical edges across K paths and simulates revoking them in-place."], accent=C_TERRA)

    add_notes(s3, "Explain the AD graph model and the three core capabilities our analyzer delivers.")

    # ---------------------------------------------------------
    # SLIDE 4: 01 INTRODUCTION — RELATED WORKS & DATASETS
    # ---------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "01 · Introduction (1 Mark)", "Related Works & Authorized Datasets", 4)

    add_table(s4, 0.65, 1.5, 12.03, 2.75,
              ["Existing Work", "Approach", "How Our Project Improves On It"],
              [
                  ["BloodHound (SpecterOps)", "Neo4j JVM graph DB + Cypher", "Replaces DB traversal with bare-metal C11 + OpenMP CSR"],
                  ["Beamer et al. (SC '12)", "Unlabelled Graph500 parallel BFS", "Preserves AD edge types, reconstructs paths, adds batch audit"],
                  ["MulVAL (ACM CCS '06)", "Sequential Datalog logic rules", "Parallel graph traversal + live SQL scaling telemetry"],
              ], font_size=11.5)

    add_panel_text(s4, 0.65, 4.55, 5.85, 2.1, "Synthetic Scale-Up", "Extended fadwen/TestEnvironment",
                   ["Seeded from real AD CSV schemas (Users, Groups, Devices, Service Accounts).",
                    "Scaled with power-law hub edges: Small (10K/60K), Medium (100K/1M), Large (500K/5M)."], accent=C_PETROL)
    add_panel_text(s4, 6.83, 4.55, 5.85, 2.1, "Real-World Lab Support", "BloodHound JSON / ZIP Importer",
                   ["Web UI imports external SharpHound/HackTheBox JSON & ZIP dumps.",
                    "Verified on HackTheBox DARKCORP.HTB (97 nodes, 743 edges, 20 HVTs)."], accent=C_SPRUCE)

    add_notes(s4, "Position our work against BloodHound, Beamer et al., and MulVAL, and note strict ethical testing on synthetic/lab data.")

    # ---------------------------------------------------------
    # SLIDE 5: 02 NEED FOR PARALLELISM (THEORETICAL)
    # ---------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "02 · Need for Parallelism (1 Mark)", "Theoretical Bottlenecks in Sequential Graph Analysis", 5)

    add_bullets(s5, 0.65, 1.55, 6.3, 5.1, [
        ("Asymptotic Audit Cost:", "Single BFS is O(V + E), but auditing K compromised entry points serially costs O(K(V + E)). At V = 500K, E = 5M, and K = 2,000, sequential execution inspects tens of millions of edges."),
        ("Low Arithmetic Intensity:", "BFS performs almost zero floating-point math per byte fetched—performance is governed by memory latency and cache locality."),
        ("Pointer-Chasing Penalty:", "Our CS-214 prototype used LinkedLists and HashMaps, causing random DRAM jumps and L1/L2/L3 cache misses."),
        ("Amdahl's Law & Serial I/O:", "On Large, parsing 75 MB of ASCII text took 2,961.87 ms out of 3,066.63 ms (96.6% serial), capping total speedup at 1.03x until replaced by .csrbin caching."),
    ], font_size=13.5, space_after=11)

    s5.shapes.add_picture(io_img, Inches(7.15), Inches(1.75), width=Inches(5.5))

    add_notes(s5, "Emphasize O(K(V+E)), low arithmetic intensity, and how Amdahl's Law motivated binary CSR caching before OpenMP could shine.")

    # ---------------------------------------------------------
    # SLIDE 6: 03 SEQUENTIAL & FRAMEWORK — ARCHITECTURE
    # ---------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "03 · Sequential Implementation & Framework (2 Marks)", "Tools, Technology Stack & 4-Layer Architecture", 6)

    layers = [
        ("Layer 1 · Presentation", "React + Vite Dashboard",
         ["Two-page Scandinavian UI: Attack-Path Workbench (/) and Evaluation (/benchmarks).",
          "Custom SVG path visualizer, scaling charts, and BloodHound upload."], C_PETROL),
        ("Layer 2 · Orchestration", "FastAPI + ctypes Native Bridge",
         ["backend/c_bridge.py loads build/libattackgraph.so directly into memory.",
          "Caches CSRGraph structs per dataset with zero subprocess overhead."], C_SPRUCE),
        ("Layer 3 · Persistence", "SQLAlchemy Telemetry (SQLite / PostgreSQL)",
         ["models.py logs every run's elapsed_ms, baseline_ms, speedup, and path JSON.",
          "Supports PostgreSQL via DATABASE_URL or local SQLite out of the box."], C_PETROL),
        ("Layer 4 · Compute Backbone", "Pure C11 + OpenMP (gcc -O3 -march=native)",
         ["src/common/, src/serial/, src/openmp/ compiled into CLI binaries and .so.",
          "Isolated kernel timing via clock_gettime() and omp_get_wtime()."], C_TERRA),
    ]
    for i, (lbl, hd, lines, acc) in enumerate(layers):
        col = i % 2
        row = i // 2
        add_panel_text(s6, 0.65 + col * 6.15, 1.55 + row * 2.55, 5.88, 2.3, lbl, hd, lines, accent=acc)

    add_notes(s6, "Walk through the decoupled 4-layer stack so web I/O never pollutes C kernel timing measurements.")

    # ---------------------------------------------------------
    # SLIDE 7: 03 SEQUENTIAL & FRAMEWORK — CSR & BASELINE
    # ---------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "03 · Sequential Implementation & Framework (2 Marks)", "CSR Memory Layout & Week 11 Sequential Baseline", 7)

    add_code_block(s7, 0.65, 1.55, 5.7, 2.65, "src/common/graph.h — Contiguous CSR Struct",
                   "typedef struct {\n"
                   "    int num_nodes;\n"
                   "    long long num_edges;\n"
                   "    long long *row_ptr;   // [V + 1] offsets\n"
                   "    int *col_idx;         // [E] targets\n"
                   "    uint8_t *edge_type;   // [E] AD rights\n"
                   "    NodeMeta *nodes;      // [V] name, type, is_hvt\n"
                   "} CSRGraph;")

    add_bullets(s7, 0.65, 4.4, 5.7, 2.3, [
        ("seq_bfs_reachability:", "Standard FIFO queue + uint8_t visited[] counting all reachable principals."),
        ("seq_bfs_shortest_hvt:", "Tracks parent[] & parent_edge[] to reconstruct exact attack chain."),
        ("seq_multi_source_hvt:", "Loops over K footholds sequentially with generation-stamped visited_gen[]."),
    ], font_size=12.5, space_after=8)

    add_table(s7, 6.65, 1.55, 6.03, 3.0,
              ["Dataset", "V / E", "TSV Load (ms)", "Reach (ms)", "Batch K=500"],
              [
                  ["Small", "10K / 60K", "24.285", "0.234", "3.559 ms"],
                  ["Medium", "100K / 1M", "474.488", "6.550", "19.580 ms"],
                  ["Large", "500K / 5M", "2,961.871", "55.570", "45.396 ms"],
              ], font_size=11)

    add_panel_text(s7, 6.65, 4.85, 6.03, 1.85, "Week 11 Key Finding", "Why .csrbin Binary Caching Was Added",
                   ["Two-pass TSV parsing consumed 96.6% of Large total runtime.",
                    "graph_load_auto() saves graph.csrbin, dropping Load to ~57 ms."], accent=C_TERRA)

    add_notes(s7, "Explain the CSR data structure and present the exact Week 11 sequential baseline numbers across 3 problem sizes.")

    # ---------------------------------------------------------
    # SLIDE 8: 03 SEQUENTIAL & FRAMEWORK — WEB WORKBENCH
    # ---------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "03 · Sequential Implementation & Framework (2 Marks)", "Interactive Two-Page Workbench & SQL Telemetry", 8)

    add_panel_text(s8, 0.65, 1.55, 5.85, 4.95, "Page 1 · Route /", "Attack-Path Workbench (Security View)",
                   ["• Dataset Switcher & + Import Custom Dataset (BloodHound .json / .zip / .edgelist).",
                    "• Execution Engine selector (locks slider to 1T in Sequential mode).",
                    "• Principal lookup by name/SID + SVG Attack-Path Traversal diagram.",
                    "• Batch Foothold Audit (K) & Choke-Point Remediation simulator.",
                    "• Hoverable '?' tooltips explaining every control for new users."], accent=C_PETROL)

    add_panel_text(s8, 6.83, 1.55, 5.85, 4.95, "Page 2 · Route /benchmarks", "Evaluation View (PDC Proof)",
                   ["• Architecture status cards (CSR, Level-Sync BFS, Multi-Source, Phase B).",
                    "• Live SEQ vs. OMP runner comparing sequential and parallel latency.",
                    "• Empirical Scaling Curves (p = 1..16) loaded from benchmarks/omp_scaling.csv.",
                    "• SQL Telemetry Ledger persisting every run's speedup & efficiency."], accent=C_SPRUCE)

    add_notes(s8, "Briefly explain how the two-page React app separates security workflows from PDC evaluation.")

    # ---------------------------------------------------------
    # SLIDE 9: 04 SEQ VS PARALLEL — CORRECTNESS
    # ---------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "04 · Sequential vs. Parallel Comparison (2 Marks)", "Side-by-Side Correctness Verification", 9)

    add_code_block(s9, 0.65, 1.55, 7.3, 4.95, "CLI Verification Output (data/large · 8 Threads · K = 2,000)",
                   "Dataset : data/large (V=500000, E=4999990, Load=28.699 ms)\n"
                   "Source  : [90] Dan Jump (User)\n"
                   "------------------------------------------------------------\n"
                   "[SEQ] Reachability : 482583 nodes, 4830929 edges (58.988 ms)\n"
                   "[SEQ] Shortest HVT : FOUND (3 hops, 1.303 ms)\n"
                   "[SEQ] Batch K=2000 : 1999/2000 paths, avg 3.00 hops (157.722 ms)\n"
                   "[OMP] Reachability : 482583 nodes, 4830929 edges (11.372 ms)\n"
                   "[OMP] Shortest HVT : FOUND (3 hops, 0.238 ms)\n"
                   "[OMP] Batch K=2000 : 1999/2000 paths, avg 3.00 hops (54.976 ms)\n"
                   "------------------------------------------------------------\n"
                   "Verification       : PASS (exact match)\n"
                   "Reachability Speed : 5.19x (Eff: 64.8%)\n"
                   "Batch K=2000 Speed : 2.87x (Eff: 35.9%)")

    add_panel_text(s9, 8.25, 1.55, 4.43, 2.35, "Correctness Invariants", "Exact Deterministic Match",
                   ["Reachable count (482,583) and edges inspected (4,830,929) match 100%.",
                    "Shortest-path hop count (3 hops) and batch paths_found (1,999/2,000) match."], accent=C_SPRUCE)

    add_panel_text(s9, 8.25, 4.15, 4.43, 2.35, "Automated Guard", "Continuous Check",
                   ["scripts/run_omp_scaling.py runs --mode both before every sweep.",
                    "Aborts immediately if any parallel kernel diverges from sequential."], accent=C_PETROL)

    add_notes(s9, "Highlight the exact side-by-side output proving correctness before discussing speedup numbers.")

    # ---------------------------------------------------------
    # SLIDE 10: 04 SEQ VS PARALLEL — SPEEDUP TABLES
    # ---------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "04 · Sequential vs. Parallel Comparison (2 Marks)", "Quantitative Speedup & Efficiency (benchmarks/omp_scaling.csv)", 10)

    tbl_rows = []
    for ds in ["small", "medium", "large"]:
        sub = sorted([r for r in rows if r["dataset"] == ds], key=lambda x: x["threads"])
        for r in sub:
            tbl_rows.append([
                f"{ds.capitalize()} ({r['V']//1000}K)",
                str(r["threads"]),
                f"{r['seq_batch_ms']:.2f}",
                f"{r['omp_batch_ms']:.2f}",
                f"{r['batch_speedup']:.2f}x",
                f"{r['batch_efficiency_pct']:.1f}%",
                f"{r['reach_speedup']:.2f}x",
            ])

    add_table(s10, 0.65, 1.45, 12.03, 5.35,
              ["Dataset", "Threads", "Seq Batch (ms)", "OMP Batch (ms)", "Batch Speedup", "Batch Eff (%)", "Reach Speedup"],
              tbl_rows, font_size=9.5)

    add_notes(s10, "Present the exact CSV numbers across Small, Medium, and Large for p=1..16 threads.")

    # ---------------------------------------------------------
    # SLIDE 11: 04 SEQ VS PARALLEL — SCALING CURVES & HARDWARE
    # ---------------------------------------------------------
    s11 = prs.slides.add_slide(blank)
    add_header(s11, "04 · Sequential vs. Parallel Comparison (2 Marks)", "Scaling Curves & Observed vs. Ideal Behaviour", 11)

    s11.shapes.add_picture(scaling_img, Inches(0.65), Inches(1.42), width=Inches(12.0))

    add_panel_text(s11, 0.65, 5.25, 3.85, 1.6, "Small (10K Nodes)", "Synchronization Bound",
                   ["0.74 ms sequential Reachability is smaller than OpenMP barrier cost; Batch K=2000 amortizes it."], accent=C_SPRUCE)
    add_panel_text(s11, 4.74, 5.25, 3.85, 1.6, "Medium (100K Nodes)", "L3 Cache Fit",
                   ["Working set fits in L2/L3 cache, achieving clean near-linear Batch scaling up to physical core count."], accent=C_PETROL)
    add_panel_text(s11, 8.83, 5.25, 3.85, 1.6, "Large (500K / 5M)", "Memory Bandwidth & SMT",
                   ["Peak speedup occurs at physical cores; higher SMT threads contend on shared caches & DRAM bus."], accent=C_TERRA)

    add_notes(s11, "Explain why observed speedup diverges from ideal linear: barrier overhead on tiny graphs and DRAM bandwidth saturation at high thread counts.")

    # ---------------------------------------------------------
    # SLIDE 12: 05 PARALLEL ENGINE — INTRA-QUERY LEVEL-SYNC BFS
    # ---------------------------------------------------------
    s12 = prs.slides.add_slide(blank)
    add_header(s12, "05 · Parallel Engine Explanation (2 Marks)", "OpenMP Strategy 1: Intra-Query Level-Synchronous BFS", 12)

    add_bullets(s12, 0.65, 1.55, 6.2, 5.1, [
        ("Frontier Decomposition:", "At each BFS depth, curr_frontier is split across OpenMP threads using #pragma omp for schedule(dynamic, 64) to balance skewed AD hub degrees."),
        ("Lock-Free Atomic CAS:", "Before claiming neighbor v, threads check __atomic_load_n(&visited[v]) == 0 and race via __atomic_compare_exchange_n—only one thread wins."),
        ("Thread-Local Frontier Buffers:", "Winners append v to private lbufs[tid] (zero queue lock). After the level, prefix sums compute offsets for parallel memcpy into next_frontier."),
        ("Small-Frontier Fast-Path:", "When curr_size < 64, the level runs sequentially to avoid thread-team wake-up overhead."),
    ], font_size=13.5, space_after=10)

    add_code_block(s12, 7.1, 1.55, 5.58, 4.85, "src/openmp/bfs_omp.c — Lock-Free Discovery",
                   "if (__atomic_load_n(&visited[v], __ATOMIC_RELAXED) == 0) {\n"
                   "  uint8_t expected = 0;\n"
                   "  if (__atomic_compare_exchange_n(&visited[v],\n"
                   "      &expected, 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {\n"
                   "    parent[v] = u;\n"
                   "    parent_edge[v] = g->edge_type[e];\n"
                   "    lbuf[lsize++] = v;  // Thread-private buffer\n"
                   "  }\n"
                   "}")

    add_notes(s12, "Explain atomic CAS, thread-local buffers + prefix sums, and dynamic(64) scheduling for AD hub skew.")

    # ---------------------------------------------------------
    # SLIDE 13: 05 PARALLEL ENGINE — INTER-QUERY BATCH SOLVER
    # ---------------------------------------------------------
    s13 = prs.slides.add_slide(blank)
    add_header(s13, "05 · Parallel Engine Explanation (2 Marks)", "OpenMP Strategy 2: Inter-Query Multi-Source Batch", 13)

    add_bullets(s13, 0.65, 1.55, 6.1, 5.1, [
        ("Work Division:", "omp_multi_source_hvt distributes K independent starting footholds across worker threads via #pragma omp for schedule(dynamic, 4)."),
        ("Why Dynamic(4):", "Some accounts reach an HVT in 2 hops while others traverse deep subgraphs; dynamic chunking prevents straggler threads."),
        ("Zero-Lock CSR Reads:", "All threads read row_ptr, col_idx, and edge_type concurrently with zero locks or atomics."),
        ("Generation-Stamped Visited:", "Each thread allocates uint32_t *visited_gen once and increments gen per query—avoiding O(V) memset overhead."),
    ], font_size=13.5, space_after=10)

    add_code_block(s13, 7.0, 1.55, 5.68, 4.85, "src/openmp/bfs_omp.c — Batch Reduction",
                   "#pragma omp parallel num_threads(nthreads) \\\n"
                   "  reduction(+:paths_found,total_nodes_visited, \\\n"
                   "            total_edges_inspected,sum_hops)\n"
                   "{\n"
                   "  uint32_t *visited_gen = calloc(n, sizeof(uint32_t));\n"
                   "  uint32_t gen = 0;\n"
                   "  #pragma omp for schedule(dynamic, 4)\n"
                   "  for (int q = 0; q < num_sources; q++) {\n"
                   "    gen++; // O(1) reset per query\n"
                   "    ...\n"
                   "  }\n"
                   "}")

    add_notes(s13, "Highlight inter-query parallelism, reduction(+), schedule(dynamic, 4), and the visited_gen O(1) reset.")

    # ---------------------------------------------------------
    # SLIDE 14: 05 PARALLEL ENGINE — PHASE B CHOKE-POINT & REMEDIATION
    # ---------------------------------------------------------
    s14 = prs.slides.add_slide(blank)
    add_header(s14, "05 · Parallel Engine Explanation (2 Marks)", "Phase B Innovation: Choke-Point Ranking & Zero-Copy Remediation", 14)

    add_panel_text(s14, 0.65, 1.55, 5.85, 4.95, "Step 1 · Parallel Edge Criticality", "omp_chokepoint_audit()",
                   ["• Runs K parallel shortest-path queries and records the exact edges on every discovered path into thread-local OmpEdgeHit buffers.",
                    "• Merges hits, sorts by edge_idx, and ranks the top-K AD permission edges by path_hits and coverage_pct.",
                    "• Pinpoints single choke-point permissions (e.g. WriteDacl / HasSession) responsible for the most compromises."], accent=C_PETROL)

    add_panel_text(s14, 6.83, 1.55, 5.85, 4.95, "Step 2 · Zero-Copy CSR Bitmask", "omp_remediate_simulate()",
                   ["• Allocates a compact uint8_t *blocked_mask bitset (1 bit per edge, ~625 KB for 5M edges) without copying or rebuilding CSR arrays.",
                    "• Re-runs K foothold audits in parallel skipping masked edges in O(1).",
                    "• Reports Paths Collapsed, Collapse Rate %, and Avg Depth Shift in milliseconds."], accent=C_TERRA)

    add_notes(s14, "Explain how Phase B turns parallel graph traversal into actionable blue-team defense using a zero-copy bitmask.")

    # ---------------------------------------------------------
    # SLIDE 15: 06 LIMITATIONS — ALGORITHMIC & HARDWARE
    # ---------------------------------------------------------
    s15 = prs.slides.add_slide(blank)
    add_header(s15, "06 · Limitations in Implementation (2 Marks)", "Algorithmic & Hardware Shortcomings", 15)

    add_panel_text(s15, 0.65, 1.55, 3.85, 4.9, "Limitation 1 · Hardware", "DRAM Bandwidth & SMT",
                   ["BFS has very low arithmetic intensity.",
                    "On 500K+ node graphs, scaling beyond physical cores into SMT threads saturates the memory bus and causes L2/L3 cache thrashing."], accent=C_TERRA)

    add_panel_text(s15, 4.74, 1.55, 3.85, 4.9, "Limitation 2 · Algorithm", "Top-Down BFS Only",
                   ["Intra-query BFS uses top-down expansion at every level.",
                    "We have not yet implemented Beamer's bottom-up switch for dense frontiers around massive AD hub groups."], accent=C_PETROL)

    add_panel_text(s15, 8.83, 1.55, 3.85, 4.9, "Limitation 3 · Security Model", "Unweighted Hop Metric",
                   ["All edges currently have equal cost (1 hop).",
                    "Real attacks differ in noise/risk (e.g., silent MemberOf vs. logged ForceChangePassword); weighted parallel Dijkstra/Delta-Stepping is future work."], accent=C_MUTED)

    add_notes(s15, "Give an honest engineering assessment of hardware bandwidth limits, top-down BFS, and unweighted edges.")

    # ---------------------------------------------------------
    # SLIDE 16: 06 LIMITATIONS — SYSTEMS & DISTRIBUTED
    # ---------------------------------------------------------
    s16 = prs.slides.add_slide(blank)
    add_header(s16, "06 · Limitations in Implementation (2 Marks)", "Systems, Concurrency & Distributed Limitations", 16)

    add_panel_text(s16, 0.65, 1.55, 3.85, 4.9, "Limitation 4 · Distributed", "Single-Node Memory Bound",
                   ["OpenMP is restricted to shared memory on a single machine.",
                    "The 1D vertex-partitioned MPI prototype in src/mpi/ remains a planned scaffold, capping max graph size to single-host RAM."], accent=C_TERRA)

    add_panel_text(s16, 4.74, 1.55, 3.85, 4.9, "Limitation 5 · I/O", "Serial Cold-Start Parsing",
                   ["While .csrbin loads in milliseconds, the very first ingestion of raw TSV or BloodHound JSON files is sequential.",
                    "Multi-gigabyte enterprise dumps still incur an initial single-threaded parse."], accent=C_PETROL)

    add_panel_text(s16, 8.83, 1.55, 3.85, 4.9, "Limitation 6 · Freshness", "Static Graph Snapshots",
                   ["CSR arrays are immutable once built.",
                    "Live AD permission changes require re-importing and regenerating graph.csrbin rather than incremental edge updates."], accent=C_MUTED)

    add_notes(s16, "Discuss single-node OpenMP vs. planned MPI, cold-start serial parsing, and immutable CSR snapshots.")

    # ---------------------------------------------------------
    # SLIDE 17: TEAM WORK DIVISION & Q&A
    # ---------------------------------------------------------
    s17 = prs.slides.add_slide(blank)
    add_header(s17, "Closing · Team Contributions & Q&A", "Independent Work Division & Summary", 17)

    add_table(s17, 0.65, 1.55, 12.03, 2.95,
              ["Team Member", "Roll No.", "Core Parallel Responsibility", "Supporting Engineering"],
              [
                  ["Mariyam Shams (Lead)", "241529", "Level-synchronous OpenMP BFS, atomic CAS, Phase B choke-point & remediation", "CSR header spec, Git governance & docs"],
                  ["Muhammad Usman", "241513", "Inter-query multi-source batch OpenMP solver & generation-stamped buffers", "Sequential CSR baseline & correctness checks"],
                  ["Mahaavia Imran", "241500", "Scaling benchmark harness, C-to-FastAPI ctypes bridge & SQL telemetry", "TestEnvironment AD generator & React UI"],
              ], font_size=11)

    add_panel_text(s17, 0.65, 4.85, 12.03, 1.75, "Thank You · Questions", "Summary of Deliverables",
                   ["Complete C11 + OpenMP CSR engine (libattackgraph.so), verified side-by-side correctness, empirical scaling across 1–16 threads, Phase B zero-copy remediation, and live FastAPI + SQL + React workbench."], accent=C_PETROL)

    add_notes(s17, "Summarize each team member's contributions and invite questions from the professor.")

    prs.save(OUT_PPTX)
    print(f"Saved presentation to {OUT_PPTX}")


if __name__ == "__main__":
    build_deck()
