# GDB-Based Jitter Measurement (No Semihosting Overhead)

## Overview

This directory contains tools for measuring Ada `delay_until` jitter without semihosting I/O overhead. The traditional approach using `GNAT.IO.Put` introduces ~90k cycles of overhead per measurement, which significantly distorts the actual timing behavior. This GDB-based approach eliminates that overhead by using breakpoints to extract measurements.

## How It Works

1. **Modified Ada Code** ([regular_producer.adb](../src/regular_producer.adb)):
   - Stores jitter values in a global variable `Current_Jitter` instead of printing
   - Increments `Sample_Counter` for each measurement
   - Calls `Breakpoint_Here()` procedure after storing the value
   - Exits after collecting `Max_Samples` (default: 200)
   - **No semihosting I/O** during periodic execution

2. **GDB Script** ([measure_jitter.py](measure_jitter.py)):
   - Connects to OpenOCD (remote debugging)
   - Loads the binary onto the target
   - Sets a breakpoint on `Breakpoint_Here`
   - On each breakpoint hit:
     - Reads `Current_Jitter` and `Sample_Counter` from target memory
     - Writes "sample,jitter_cycles" to output CSV file
     - Continues execution
   - Stops after `Max_Samples` measurements

3. **Collection Script** ([collect_jitter_gdb.sh](../collect_jitter_gdb.sh)):
   - Builds the Ada project
   - Runs the GDB measurement script
   - Saves results to CSV file

## Prerequisites

1. **OpenOCD running**: Must be connected to your STM32 board
   ```bash
   openocd -f openocd.cfg
   ```

2. **Ada project built**: With the modified `regular_producer.adb`
   ```bash
   alr build
   ```

## Usage

### Quick Start

```bash
# From the ada_overhead_tests directory
./collect_jitter_gdb.sh
```

This will:
- Build the project
- Run the measurement
- Save results to `measurements/jitter_gdb_YYYYMMDD_HHMMSS.csv`

### Custom Output File

```bash
./collect_jitter_gdb.sh measurements/my_test.csv
```

### Manual GDB Script Execution

```bash
cd gdb
gdb-multiarch --batch -x measure_jitter.py [output_file]
```

## Testing Symbol Resolution

Before running measurements, verify that the exported Ada symbols are visible to GDB:

```bash
cd gdb
gdb-multiarch --batch -x test_symbols.py
```

Expected output:
```
✓ Symbol 'current_jitter' found at address: 0x...
✓ Symbol 'sample_counter' found at address: 0x...
✓ Symbol 'breakpoint_here' found (function)
SUCCESS: All required symbols found!
```

## Output Format

The measurement script produces a CSV file with two columns:

```csv
sample,cycles
1,-156
2,342
3,-89
...
```

- **sample**: Sequential sample number (1 to Max_Samples)
- **cycles**: Signed jitter in CPU cycles (negative = early, positive = late)

This format is compatible with the existing `analyze_results.py` script.

## Key Benefits

1. **Eliminates semihosting overhead**: ~90k cycles per measurement removed
2. **More accurate measurements**: Pure `delay_until` timing without I/O interference
3. **Comparable to RTIC**: Can now fairly compare Ada vs Rust real-time performance
4. **Same measurement collection**: Compatible with existing analysis scripts

## Implementation Details

### Exported Symbols

The Ada code exports three symbols visible to GDB:

```ada
Current_Jitter : Integer := 0
  with Export, Convention => C, External_Name => "current_jitter";

Sample_Counter : Unsigned_32 := 0
  with Export, Convention => C, External_Name => "sample_counter";

procedure Breakpoint_Here
  with Export, Convention => C, External_Name => "breakpoint_here";
```

### Breakpoint Overhead

The `Breakpoint_Here` procedure has minimal overhead:
- Function call/return: ~10-20 cycles
- GDB breakpoint handling: Happens asynchronously, doesn't affect target timing
- The breakpoint interrupts execution but the measured jitter value was already stored

This is orders of magnitude less than the ~90k cycles of semihosting I/O.

### Memory Safety

The GDB script reads memory directly from the target:
- Uses symbol addresses from the binary
- Reads 4-byte integer values
- No risk of corrupting target state (read-only operations)

## Troubleshooting

### "Symbol not found" errors

If `test_symbols.py` reports missing symbols:
1. Verify `regular_producer.adb` has the `Export` declarations
2. Rebuild the project: `alr build`
3. Check that the binary is at `obj/ada_overhead_tests`

### OpenOCD connection issues

```
Failed to connect to OpenOCD
```

Solution:
1. Start OpenOCD in a separate terminal: `openocd -f openocd.cfg`
2. Verify it's running: `pgrep openocd`
3. Check that port 3333 is available

### Breakpoint not hit

If the script hangs without collecting samples:
1. Verify the binary is running on the target
2. Check that `Regular_Producer` task is starting
3. Monitor OpenOCD output for errors

## Files

- **measure_jitter.py**: Main GDB measurement script
- **test_symbols.py**: Verify symbol visibility
- **measure_system_overhead_latencies.py**: Legacy system overhead measurement (different purpose)
- **check_symbols.py**: General symbol inspection tool
- **resolved_symbols.json**: Cached symbol resolution data

## Comparison with Original Approach

| Aspect | Semihosting (Old) | GDB Breakpoints (New) |
|--------|------------------|----------------------|
| Overhead per sample | ~90,000 cycles | ~10-20 cycles |
| I/O interference | Significant | None |
| Target execution | Blocked during I/O | Minimal interruption |
| Output visibility | Real-time | Post-collection |
| Accuracy | Poor | Excellent |

## Next Steps

1. Run comparative measurements:
   - With GDB approach (this)
   - With RTIC Rust implementation
   - Analyze differences in pure `delay_until` overhead

2. Extend to other measurements:
   - Task switching overhead
   - Interrupt latency
   - Protected object access times

3. Automate batch experiments:
   - Multiple runs with different configurations
   - Statistical analysis of results
