"""
GDB helper to discover runtime symbols and save them for measurement.
Finds Context_Switch, Pend_SV_Handler, Interrupt handler, SysTick handler.
Writes a JSON mapping to gdb/resolved_symbols.json
"""

import gdb
import json
import os

OUTPUT_JSON = "gdb/resolved_symbols.json"

def gdb_try(cmd: str) -> str | None:
    try:
        return gdb.execute(cmd, to_string=True)
    except gdb.error:
        return None

def symbol_exists(sym: str) -> bool:
    return gdb_try(f"info address {sym}") is not None

def search_symbols(term: str) -> list[str]:
    out = gdb_try(f"info functions {term}")
    if not out:
        return []
    results = []
    for line in out.split("\n"):
        line = line.strip()
        if not line or "0x" not in line:
            continue
        parts = line.split()
        cand = parts[-1]
        results.append(cand)
    return results

def pick_best(cands: list[str], prefer_tokens: list[str]) -> str | None:
    if not cands:
        return None
    # Score candidates by presence of prefer_tokens, prefer fully qualified symbols
    def score(sym: str) -> tuple:
        low = sym.lower()
        token_hits = sum(1 for t in prefer_tokens if t in low)
        fq_bonus = 1 if "." in sym else 0
        gnat_bonus = 1 if "__gnat" in low else 0
        return (token_hits, fq_bonus, gnat_bonus, -len(sym))
    return sorted(cands, key=score, reverse=True)[0]

def resolve_runtime_symbols():
    print("\n=== Resolving Runtime Symbols ===\n")
    resolved = {}

    # Turn off pagination to avoid prompts
    gdb_try("set pagination off")
    gdb_try("set confirm off")

    # Context_Switch (not exported as __gnat_*; prefer fully-qualified)
    ctx_candidates = [
        "system.bb.cpu_primitives.context_switch",
        "system__bb__cpu_primitives__context_switch",
        "context_switch",
    ]
    ctx_found = None
    for sym in ctx_candidates:
        if symbol_exists(sym):
            ctx_found = sym
            break
    if not ctx_found:
        cands = search_symbols("context_switch")
        ctx_found = pick_best(cands, ["context_switch", "system.bb.cpu_primitives"]) 
    if ctx_found and symbol_exists(ctx_found):
        resolved["context_switch"] = ctx_found

    # Trigger_Context_Switch (Ravenscar request path)
    trig_candidates = [
        "system__bb__cpu_primitives__trigger_context_switch",
        "system.bb.cpu_primitives.trigger_context_switch",
        "trigger_context_switch",
        "context_switch_trigger",
    ]
    trig_found = None
    for sym in trig_candidates:
        if symbol_exists(sym):
            trig_found = sym
            break
    if not trig_found:
        cands = search_symbols("trigger_context_switch") + search_symbols("context_switch_trigger")
        cands = sorted(set(cands))
        trig_found = pick_best(cands, ["trigger", "context", "switch", "system.bb.cpu_primitives"])
    if trig_found and symbol_exists(trig_found):
        resolved["context_switch_trigger"] = trig_found

    # Pend_SV_Handler (prefer exported trap name)
    if symbol_exists("__gnat_pend_sv_trap"):
        resolved["pend_sv_handler"] = "__gnat_pend_sv_trap"
    else:
        pend_terms = ["__gnat_pend_sv_trap", "pend_sv_handler", "pend_sv", "context_switch_trigger", "pendsv"]
        cands = []
        for term in pend_terms:
            cands += search_symbols(term)
        cands = sorted(set(cands))
        best = pick_best(cands, ["pend", "sv", "handler", "context_switch_trigger", "system.bcpcst", "__gnat"])
        if best and symbol_exists(best):
            resolved["pend_sv_handler"] = best

    # Interrupt handler (board support or cpu primitives)
    if symbol_exists("__gnat_irq_trap"):
        resolved["interrupt_handler"] = "__gnat_irq_trap"
    else:
        irq_terms = [
            "__gnat_irq_trap",
            "interrupt_request_handler",
            "board_support.interrupt_handler",
            "interrupt_handler",
            "irq_trap",
        ]
        cands = []
        for term in irq_terms:
            cands += search_symbols(term)
        cands = sorted(set(cands))
        best = pick_best(cands, ["interrupt", "handler", "request", "board_support", "__gnat"])
        if best and symbol_exists(best):
            resolved["interrupt_handler"] = best

    # SysTick handler
    if symbol_exists("__gnat_sys_tick_trap"):
        resolved["sys_tick_handler"] = "__gnat_sys_tick_trap"
    else:
        tick_terms = [
            "__gnat_sys_tick_trap",
            "sys_tick_handler",
            "timer_interrupt_handler",
            "sys_tick",
            "systick",
        ]
        cands = []
        for term in tick_terms:
            cands += search_symbols(term)
        cands = sorted(set(cands))
        best = pick_best(cands, ["sys", "tick", "handler", "timer", "__gnat"])
        if best and symbol_exists(best):
            resolved["sys_tick_handler"] = best

    # Print results
    if not resolved:
        print("No symbols resolved. Check build symbols or strip flags.")
    else:
        for k, v in resolved.items():
            addr_info = gdb_try(f"info address {v}") or ""
            print(f"✓ {k}: {v}")
            if addr_info:
                print(f"  {addr_info.strip()}")

    # Save JSON for measurement script
    try:
        os.makedirs(os.path.dirname(OUTPUT_JSON), exist_ok=True)
        with open(OUTPUT_JSON, "w") as f:
            json.dump(resolved, f, indent=2)
        print(f"\nSymbols written to {OUTPUT_JSON}")
    except Exception as e:
        print(f"Failed to write {OUTPUT_JSON}: {e}")

    # Also list a few relevant source entries for reference
    print("\nRelevant source snippets:")
    srcs = gdb_try("info sources") or ""
    lines = [l for l in srcs.split("\n") if l.strip()]
    interesting = [l for l in lines if any(t in l.lower() for t in ["s-bbcppr", "s-bcpcst", "board_support", "gnarl"])]
    for l in interesting[:20]:
        print(f"  {l}")


print("Preparing to resolve symbols...\n")
# Load the file first, then connect (avoids initial remote warning)
print("Loading executable...")
gdb.execute("file obj/ada_real_time_evaluation")
print("Loaded!\n")

print("Connecting to OpenOCD on localhost:3333...")
gdb.execute("target extended-remote localhost:3333")
print("Connected!\n")

resolve_runtime_symbols()

print("\n=== Check Complete ===")
print("To exit GDB, type: quit")
