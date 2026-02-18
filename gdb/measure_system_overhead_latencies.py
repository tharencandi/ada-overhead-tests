"""
End-to-end latency measurements via GDB breakpoints using DWT CYCCNT.

- Sporadic_Switch test: from the `Set_True` call in `regular_producer.adb`
	to the point immediately after `Suspend_Until_True(SO)` returns in
	`on_call_producer.adb`.

- Interrupt_Handling test: inside `simple_isr.adb` protected handler
	`Signal` — from the first executable statement to `end Signal;`.

It enables DWT, arms entry/exit breakpoints on source file:line locations,
collects N samples per span, and writes results to
`measurements/latencies_<date>.csv`.
"""

import gdb
import csv
import os
from datetime import datetime

# DWT registers (Cortex-M)
DWT_CTRL   = 0xE0001000
DWT_CYCCNT = 0xE0001004
DWT_LAR    = 0xE0001FB0  # Lock Access Register (unlock with 0xC5ACCE55 if present)
DEM_CR     = 0xE000EDFC

_tag = os.environ.get("GHOST_TAG", "").strip()
_suffix = f"_{_tag}" if _tag else ""
OUTPUT_FILE = f"measurements/latencies_{datetime.now().strftime('%d_%m_%y')}{_suffix}.csv"

DEFAULT_MAIN_CLOCK_HZ = 180_000_000
DEFAULT_PERIOD_MS = 1

# Application source paths (adjust if your layout differs)
REGULAR_PRODUCER_FILE = "src/regular_producer.adb"
SPORADIC_FILE         = "src/on_call_producer.adb"
ISR_FILE              = "src/simple_isr.adb"

TESTS = [
	"Delay_Until_Jitter",
	"Sys_Tick_Handler",
]

measurements = {key: [] for key in TESTS}
MAX_SAMPLES_PER_FUNCTION = 20
MAX_CONTINUES_PER_FUNCTION = 200


def write32(addr, value):
	for cmd in (
		f"set {{unsigned int}}{addr:#x} = {value:#x}",
		f"set *(unsigned int*){addr:#x} = {value:#x}",
		f"monitor mww {addr:#x} {value:#x}",
	):
		try:
			gdb.execute(cmd, to_string=True)
			return
		except gdb.error:
			continue
	raise gdb.error(f"Failed to write 0x{value:08x} to 0x{addr:08x}")


def read32(addr):
	try:
		out = gdb.execute(f"x/wx {addr:#x}", to_string=True)
		parts = out.strip().split()
		for tok in reversed(parts):
			if tok.startswith("0x"):
				return int(tok, 16) & 0xFFFFFFFF
	except Exception:
		pass
	try:
		return int(gdb.parse_and_eval(f"*(unsigned int*){addr:#x}")) & 0xFFFFFFFF
	except Exception:
		pass
	try:
		out = gdb.execute(f"monitor mdw {addr:#x}", to_string=True)
		toks = [t for t in out.replace("\r", " ").replace("\n", " ").split(" ") if t]
		for t in reversed(toks):
			if t.startswith("0x"):
				return int(t, 16) & 0xFFFFFFFF
	except Exception:
		pass
	raise gdb.error(f"Failed to read32 at {addr:#x}")


def read_cyccnt():
	try:
		return read32(DWT_CYCCNT)
	except Exception:
		return 0


def reset_cyccnt():
	write32(DWT_CYCCNT, 0)


def enable_dwt_cycle_counter():
	print("Enabling DWT cycle counter...")
	try:
		gdb.execute("monitor cortex_m dwt enable", to_string=True)
	except Exception:
		pass
	try:
		write32(DWT_LAR, 0xC5ACCE55)
	except Exception:
		pass
	dem = 0
	try:
		dem = read32(DEM_CR)
	except Exception:
		pass
	dem |= 0x01000000
	write32(DEM_CR, dem)
	dwt = 0
	try:
		dwt = read32(DWT_CTRL)
	except Exception:
		pass
	dwt |= 0x1
	write32(DWT_CTRL, dwt)
	write32(DWT_CYCCNT, 0)
	try:
		dem_r = read32(DEM_CR)
		dwt_r = read32(DWT_CTRL)
		cyc0  = read32(DWT_CYCCNT)
		print(f"DEMCR=0x{dem_r:08x} DWT_CTRL=0x{dwt_r:08x} CYCCNT@enable={cyc0}")
	except Exception:
		pass
	print("✓ DWT cycle counter enabled")


def expected_period_cycles() -> int:
	period_ms = int(os.environ.get("PERIOD_MS", DEFAULT_PERIOD_MS))
	main_hz = int(os.environ.get("MAIN_CLOCK_HZ", DEFAULT_MAIN_CLOCK_HZ))
	return int(main_hz * period_ms / 1000)


class ExitBreakpoint(gdb.Breakpoint):
	def __init__(self, addr, name, entry_cycle):
		super().__init__(f"*{addr:#x}", internal=True, temporary=True)
		self.silent = True
		self.name = name
		self.entry_cycle = entry_cycle

	def stop(self):
		exit_cycle = read_cyccnt()
		elapsed = (exit_cycle - self.entry_cycle) & 0xFFFFFFFF
		measurements[self.name].append(elapsed)
		if len(measurements[self.name]) == 1:
			print(f"  {self.name}: entry={self.entry_cycle} exit={exit_cycle} elapsed={elapsed}")
		complete = len(measurements[self.name]) >= MAX_SAMPLES_PER_FUNCTION
		if complete:
			print(f"✓ {self.name}: Complete")
		return True


class EntryBreakpoint(gdb.Breakpoint):
	def __init__(self, addr, name, exit_addr):
		super().__init__(f"*{addr:#x}", temporary=True)
		self.silent = True
		self.name = name
		self.exit_addr = exit_addr

	def stop(self):
		if len(measurements[self.name]) >= MAX_SAMPLES_PER_FUNCTION:
			return False
		entry_cycle = read_cyccnt()
		ExitBreakpoint(self.exit_addr, self.name, entry_cycle)
		return False


def find_line_number(filepath: str, needle: str) -> int:
	"""Return 1-based line number of the first line containing needle."""
	try:
		with open(filepath, 'r') as f:
			for i, line in enumerate(f, 1):
				if needle in line:
					return i
	except Exception as e:
		print(f"✗ Unable to read {filepath}: {e}")
	return -1


def measure_sys_tick_handler():
	print("\n-- Measuring Sys_Tick_Handler (O(1) scheduler check) --")
	try:
		gdb.execute("delete breakpoints", to_string=True)
	except gdb.error:
		pass

	print(f"Collecting {MAX_SAMPLES_PER_FUNCTION} sys_tick_handler duration samples...")
	attempts = 0
	while len(measurements["Sys_Tick_Handler"]) < MAX_SAMPLES_PER_FUNCTION and attempts < MAX_CONTINUES_PER_FUNCTION:
		try:
			gdb.execute("rbreak __gnat_sys_tick_trap|Sys_Tick_Handler|sys_tick", to_string=True)
		except gdb.error:
			print("✗ Could not set breakpoint on sys tick handler. Try 'info functions sys_tick'.")
			return

		try:
			gdb.execute("continue")
		except gdb.error as e:
			print(f"Execution error: {e}")
			break

		reset_cyccnt()
		try:
			gdb.execute("finish")
		except gdb.error as e:
			print(f"Execution error: {e}")
			break

		elapsed = read_cyccnt()
		measurements["Sys_Tick_Handler"].append(elapsed)
		
		if len(measurements["Sys_Tick_Handler"]) == 1:
			print(f"  First sample: {elapsed} cycles")
		if len(measurements["Sys_Tick_Handler"]) % 10 == 0:
			print(f"  {len(measurements['Sys_Tick_Handler'])}/{MAX_SAMPLES_PER_FUNCTION} samples collected")
		
		attempts += 1

	if len(measurements["Sys_Tick_Handler"]) < MAX_SAMPLES_PER_FUNCTION:
		print(f"! Incomplete Sys_Tick_Handler: {len(measurements['Sys_Tick_Handler'])}/{MAX_SAMPLES_PER_FUNCTION} samples (attempts={attempts})")
	else:
		print(f"✓ Sys_Tick_Handler: Complete ({len(measurements['Sys_Tick_Handler'])} samples)")


def measure_delay_until_jitter():
	print("\n-- Measuring Delay_Until_Jitter (DWT timing) --")
	# Find delay until line and line after it
	delay_ln = find_line_number(REGULAR_PRODUCER_FILE, "delay until Next_Time")
	if delay_ln <= 0:
		print(f"✗ Could not locate 'delay until Next_Time' line")
		return

	try:
		gdb.execute("delete breakpoints", to_string=True)
	except gdb.error:
		pass

	print(f"Collecting {MAX_SAMPLES_PER_FUNCTION} release jitter samples...")
	attempts = 0
	while len(measurements["Delay_Until_Jitter"]) < MAX_SAMPLES_PER_FUNCTION and attempts < MAX_CONTINUES_PER_FUNCTION:
		# Break AT delay until (task suspends)
		b1 = gdb.Breakpoint(f"{REGULAR_PRODUCER_FILE}:{delay_ln}", temporary=True)
		b1.silent = True
		try:
			gdb.execute("continue")
		except gdb.error as e:
			print(f"Execution error: {e}")
			break

		# Reset cycle counter
		reset_cyccnt()

		# Break AFTER delay until returns (task resumes)
		b2 = gdb.Breakpoint(f"{REGULAR_PRODUCER_FILE}:{delay_ln + 1}", temporary=True)
		b2.silent = True
		try:
			gdb.execute("continue")
		except gdb.error as e:
			print(f"Execution error: {e}")
			break

		# Read elapsed cycles = jitter
		jitter = read_cyccnt()
		measurements["Delay_Until_Jitter"].append(jitter)
		
		if len(measurements["Delay_Until_Jitter"]) == 1:
			print(f"  First sample: {jitter} cycles")
		if len(measurements["Delay_Until_Jitter"]) % 10 == 0:
			print(f"  {len(measurements['Delay_Until_Jitter'])}/{MAX_SAMPLES_PER_FUNCTION} samples collected")

		attempts += 1

	if len(measurements["Delay_Until_Jitter"]) < MAX_SAMPLES_PER_FUNCTION:
		print(f"! Incomplete Delay_Until_Jitter: {len(measurements['Delay_Until_Jitter'])}/{MAX_SAMPLES_PER_FUNCTION} samples (attempts={attempts})")
	else:
		print(f"✓ Delay_Until_Jitter: Complete ({len(measurements['Delay_Until_Jitter'])} samples)")


def save_measurements():
	print(f"\nSaving measurements to {OUTPUT_FILE}...")
	try:
		with open(OUTPUT_FILE, 'w', newline='') as f:
			w = csv.writer(f)
			w.writerow(['Function', 'Sample_Number', 'Cycles'])
			for func, lst in measurements.items():
				for i, cyc in enumerate(lst):
					w.writerow([func, i, cyc])
			# Derived latencies (worst-case)
			irq = measurements.get("interrupt_handler", [])
			irq_ov = measurements.get("interrupt_overhead", [])
			trig = measurements.get("context_switch_trigger", [])
			pend = measurements.get("pend_sv_handler", [])
			derived_rows = []
			if irq and irq_ov:
				isolated_irq_worst = max(irq) - max(irq_ov)
				derived_rows.append(['derived', 'Isolated_ISR_worst', isolated_irq_worst])
			if trig and pend:
				worst_ctx_by_trig = max(trig) + max(pend)
				derived_rows.append(['derived', 'Worst_Context_Switch_by_trigger_worst', worst_ctx_by_trig])
			if derived_rows:
				w.writerow([])
				w.writerow(['Derived', 'Metric', 'Value'])
				for row in derived_rows:
					w.writerow(row)
		print(f"✓ Saved {sum(len(m) for m in measurements.values())} rows")
	except Exception as e:
		print(f"✗ Error saving measurements: {e}")


def main():
	print("="*60)
	print("Ada End-to-End Latency Measurement")
	print("="*60)

	try:
		gdb.execute("set pagination off", to_string=True)
		gdb.execute("set confirm off", to_string=True)
	except gdb.error:
		pass

	print("\nLoading executable symbols...")
	gdb.execute("file obj/ada_overhead_tests")
	print("✓ Symbols loaded")

	print("\nConnecting to OpenOCD (localhost:3333)...")
	gdb.execute("target extended-remote localhost:3333")
	print("✓ Connected")

	print("\nLoading program...")
	gdb.execute("load")
	print("✓ Loaded")

	enable_dwt_cycle_counter()

	print(f"\n=== Collecting {MAX_SAMPLES_PER_FUNCTION} latency samples per test ===")
	# Run both modes; only one will be active depending on your build-time mode,
	# but measuring both is harmless as long as the code paths execute.
	measure_delay_until_jitter()
	measure_sys_tick_handler()

	save_measurements()
	print("\n=== Measurement Complete ===")


if __name__ == "__main__":
	main()
